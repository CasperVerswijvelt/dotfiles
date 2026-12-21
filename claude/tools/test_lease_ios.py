import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest

from test_lease import FAKE_ADB, FAKE_EMULATOR

TOOL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "lease")

# Fake xcrun: state in $FAKE_DIR/sims.json, every simctl call logged to $FAKE_DIR/calls.
# erase fails unless the device is Shutdown (as the real one does); files fail_erase and
# stuck_shutdown make erase fail or shutdown do nothing.
FAKE_XCRUN = """#!/usr/bin/env python3
import json, os, sys
d = os.environ["FAKE_DIR"]
args = sys.argv[1:]
with open(os.path.join(d, "calls"), "a") as f:
    f.write(" ".join(args) + "\\n")
path = os.path.join(d, "sims.json")
with open(path) as f:
    sims = json.load(f)
devices = [x for lst in sims["devices"].values() for x in lst]
def find(udid):
    return next(x for x in devices if x["udid"] == udid)
def save():
    with open(path, "w") as f:
        json.dump(sims, f)
verb = args[1]
if verb == "list":
    print(json.dumps(sims))
elif verb == "boot":
    find(args[2])["state"] = "Booted"; save()
elif verb == "bootstatus":
    pass
elif verb == "shutdown":
    if not os.path.exists(os.path.join(d, "stuck_shutdown")):
        find(args[2])["state"] = "Shutdown"; save()
elif verb == "erase":
    if os.path.exists(os.path.join(d, "fail_erase")) or find(args[2])["state"] != "Shutdown":
        print("Unable to erase", file=sys.stderr); sys.exit(1)
elif verb == "create":
    name, dtype, runtime = args[2:5]
    udid = "NEW-%d" % len(devices)
    sims["devices"][runtime].append({"name": name, "udid": udid, "state": "Shutdown", "isAvailable": True,
                                     "deviceTypeIdentifier": dtype})
    save(); print(udid)
"""

RT = "com.apple.CoreSimulator.SimRuntime.iOS-"
PRO = "com.apple.CoreSimulator.SimDeviceType.iPhone-18-Pro"


def sim(name, udid, state="Shutdown", dtype=PRO):
    return {"name": name, "udid": udid, "state": state, "isAvailable": True, "deviceTypeIdentifier": dtype}


class IosLeaseTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = self.tmp.name
        self.fake = os.path.join(root, "fake")
        os.makedirs(self.fake)
        path = os.path.join(self.fake, "xcrun")
        with open(path, "w") as f:
            f.write(FAKE_XCRUN)
        os.chmod(path, 0o755)
        self.env = dict(os.environ, PATH=self.fake + os.pathsep + os.environ["PATH"], FAKE_DIR=self.fake,
                        LEASE_DIR=os.path.join(root, "state"), EMULATOR_LEASE_DIR=os.path.join(root, "old-e"),
                        ORB_LEASE_DIR=os.path.join(root, "old-o"), LEASE_MAX="1", LEASE_WAIT="5",
                        LEASE_POLL="0.05", EMULATOR_STOP_WAIT="1")
        for k in ("LEASE_IOS_DEVICE", "EMULATOR_AVD", "EMULATOR_LEASE_MAX"):
            self.env.pop(k, None)
        self.set_sims({RT + "26-1": [sim("iPhone 18 Pro", "UDID-A")]})

    def tearDown(self):
        try:
            with open(os.path.join(self.fake, "emulator-pid")) as f:
                for pid in f.read().split():
                    try:
                        os.kill(int(pid), signal.SIGKILL)
                    except OSError:
                        pass
        except OSError:
            pass
        self.tmp.cleanup()

    def set_sims(self, devices):
        with open(os.path.join(self.fake, "sims.json"), "w") as f:
            json.dump({"devices": devices}, f)

    def state(self, udid):
        with open(os.path.join(self.fake, "sims.json")) as f:
            for lst in json.load(f)["devices"].values():
                for x in lst:
                    if x["udid"] == udid:
                        return x["state"]

    def calls(self, verb=None):
        try:
            with open(os.path.join(self.fake, "calls")) as f:
                lines = [c.split()[1:] for c in f.read().splitlines()]
        except OSError:
            return []
        return [c for c in lines if verb is None or c[0] == verb]

    def lease(self, *argv, **env):
        return subprocess.run([TOOL, *argv], capture_output=True, text=True, timeout=60,
                              env=dict(self.env, **env))

    def test_ios_boot_and_shutdown(self):
        r = self.lease("ios", "acquire", "a")
        self.assertEqual((r.returncode, r.stdout), (0, "UDID-A\n"))
        self.assertEqual(self.state("UDID-A"), "Booted")
        self.assertRegex(self.lease("ios", "status").stdout, r"^a, UDID-A, \d+s\n$")
        self.assertEqual(self.lease("ios", "release", "a").returncode, 0)
        self.assertEqual(self.state("UDID-A"), "Shutdown")
        self.assertEqual(self.lease("ios", "status").stdout, "free\n")
        run = self.lease("ios", "run", "t", "--", "sh", "-c", 'echo "$LEASE_UDID $SIMULATOR_UDID"')
        self.assertEqual((run.returncode, run.stdout), (0, "UDID-A UDID-A\n"))
        self.assertIn("UDID-A", run.stderr)
        self.assertEqual(self.state("UDID-A"), "Shutdown")

    def test_ios_reclaim_stale_lease_stops_its_device(self):
        self.set_sims({RT + "26-1": [sim("iPhone 18 Pro", "UDID-A"), sim("iPad X", "UDID-P")]})
        self.env["LEASE_MAX_AGE"] = "1"
        self.assertEqual(self.lease("ios", "acquire", "a", "--device", "iPad X").stdout, "UDID-P\n")
        time.sleep(1.5)
        r = self.lease("ios", "acquire", "b")
        self.assertEqual((r.returncode, r.stdout), (0, "UDID-A\n"))
        self.assertEqual(self.state("UDID-P"), "Shutdown")
        self.assertEqual(self.lease("ios", "release", "b").returncode, 0)
        self.assertEqual(self.state("UDID-A"), "Shutdown")

    def test_ios_release_not_shut_down_keeps_lease(self):
        self.lease("ios", "acquire", "a")
        open(os.path.join(self.fake, "stuck_shutdown"), "w").close()
        r = self.lease("ios", "release", "a")
        self.assertEqual(r.returncode, 1)
        self.assertRegex(self.lease("ios", "status").stdout, r"^a, UDID-A")

    def test_ios_name_resolves_exact_newest_runtime(self):
        self.set_sims({
            RT + "26-0": [sim("iPhone 18 Pro", "OLD"), sim("iPhone 18 Pro Max", "OLD-MAX")],
            RT + "26-1": [sim("iPhone 18 Pro Max", "NEW-MAX"), sim("iPhone 18 Pro", "NEW")],
        })
        r = self.lease("ios", "acquire", "a")
        self.assertEqual((r.returncode, r.stdout), (0, "NEW\n"))
        self.assertEqual(self.state("NEW-MAX"), "Shutdown")
        # a UDID is accepted for --device
        self.assertEqual(self.lease("ios", "release", "a").returncode, 0)
        r = self.lease("ios", "acquire", "b", "--device", "OLD-MAX")
        self.assertEqual((r.returncode, r.stdout), (0, "OLD-MAX\n"))

    def test_ios_second_slot_creates_device(self):
        self.set_sims({RT + "26-0": [sim("iPhone 18 Pro", "OLD")],
                       RT + "26-1": [sim("iPhone 18 Pro", "A", dtype="type-new")]})
        self.env["LEASE_MAX"] = "2"
        self.assertEqual(self.lease("ios", "acquire", "a").stdout, "A\n")
        r = self.lease("ios", "acquire", "b")
        self.assertEqual(r.returncode, 0)
        udid = r.stdout.strip()
        self.assertTrue(udid.startswith("NEW-"), r.stdout)
        self.assertEqual(self.calls("create"),
                         [["create", *"iPhone 18 Pro (lease 1)".split(), "type-new", RT + "26-1"]])
        self.assertEqual(self.state(udid), "Booted")
        self.lease("ios", "release", "b")
        self.assertEqual(self.lease("ios", "acquire", "c").stdout.strip(), udid)  # kept and reused
        self.assertEqual(len(self.calls("create")), 1)

    def test_ios_wipe_erases_while_shut_down(self):
        r = self.lease("ios", "acquire", "a", "--wipe")
        self.assertEqual((r.returncode, r.stdout), (0, "UDID-A\n"))
        verbs = [c[0] for c in self.calls() if c[0] in ("erase", "boot", "shutdown")]
        self.assertEqual(verbs, ["erase", "boot"])
        self.lease("ios", "release", "a")
        # a booted device (adopted): shut down, erase, boot
        self.set_sims({RT + "26-1": [sim("iPhone 18 Pro", "UDID-A", "Booted")]})
        open(os.path.join(self.fake, "calls"), "w").close()
        self.assertEqual(self.lease("ios", "acquire", "b", "--wipe").returncode, 0)
        verbs = [c[0] for c in self.calls() if c[0] in ("erase", "boot", "shutdown")]
        self.assertEqual(verbs, ["shutdown", "erase", "boot"])
        self.assertEqual(self.state("UDID-A"), "Booted")

    def test_ios_wipe_failure_exits_1_without_lease(self):
        open(os.path.join(self.fake, "fail_erase"), "w").close()
        r = self.lease("ios", "acquire", "a", "--wipe")
        self.assertEqual((r.returncode, r.stdout), (1, ""))
        self.assertEqual(self.lease("ios", "status").stdout, "free\n")

    def test_ios_wipe_ignored_on_heartbeat(self):
        self.assertEqual(self.lease("ios", "acquire", "a").returncode, 0)
        r = self.lease("ios", "acquire", "a", "--wipe")
        self.assertEqual((r.returncode, r.stdout), (0, "UDID-A\n"))
        self.assertIn("wipe ignored", r.stderr)
        self.assertEqual(self.calls("erase"), [])
        self.assertEqual(self.calls("shutdown"), [])

    def test_ios_other_device_for_same_owner_keeps_held(self):
        self.set_sims({RT + "26-1": [sim("iPhone 18 Pro", "UDID-A"), sim("iPhone SE", "UDID-B")]})
        self.lease("ios", "acquire", "a")
        r = self.lease("ios", "acquire", "a", "--device", "iPhone SE")
        self.assertEqual((r.returncode, r.stdout), (0, "UDID-A\n"))
        self.assertIn("holds", r.stderr)
        self.assertEqual(self.state("UDID-B"), "Shutdown")

    def test_ios_adopts_booted_device(self):
        self.set_sims({RT + "26-1": [sim("iPhone 18 Pro", "UDID-A", "Booted"),
                                     sim("iPhone SE", "OTHER", "Booted")]})
        r = self.lease("ios", "acquire", "a")
        self.assertEqual((r.returncode, r.stdout), (0, "UDID-A\n"))
        self.assertEqual(self.calls("boot"), [])
        self.lease("ios", "release", "a")
        self.assertEqual(self.state("UDID-A"), "Shutdown")
        self.assertEqual(self.state("OTHER"), "Booted")  # never touched

    def test_ios_unknown_device_exits_2(self):
        r = self.lease("ios", "acquire", "a", "--device", "iPhone 99")
        self.assertEqual((r.returncode, r.stdout), (2, ""))
        self.assertIn("iPhone 99", r.stderr)
        r = self.lease("ios", "acquire", "a", LEASE_IOS_DEVICE="iPhone 18")  # not a prefix match
        self.assertEqual(r.returncode, 2)
        self.assertEqual(self.lease("ios", "status").stdout, "free\n")

    def test_ios_env_device_default(self):
        self.set_sims({RT + "26-1": [sim("iPhone 18 Pro", "UDID-A"), sim("iPhone SE", "UDID-B")]})
        self.assertEqual(self.lease("ios", "acquire", "a", LEASE_IOS_DEVICE="iPhone SE").stdout, "UDID-B\n")

    def test_ios_xcrun_missing_exits_1(self):
        bare = os.path.join(self.tmp.name, "bare")  # python3 only, so no xcrun anywhere
        os.makedirs(bare)
        os.symlink(sys.executable, os.path.join(bare, "python3"))
        r = self.lease("ios", "acquire", "a", PATH=bare)
        self.assertEqual(r.returncode, 1)
        self.assertIn("xcrun", r.stderr)

    def test_budget_android_and_ios(self):
        for name, text in (("adb", FAKE_ADB), ("emulator", FAKE_EMULATOR)):
            path = os.path.join(self.fake, name)
            with open(path, "w") as f:
                f.write(text)
            os.chmod(path, 0o755)
        env = dict(LEASE_MAX="1")
        try:
            self.assertEqual(self.lease("android", "acquire", "a", "--avd", "pix", **env).returncode, 0)
            r = self.lease("ios", "acquire", "b", LEASE_WAIT="0.3", **env)
            self.assertEqual((r.returncode, r.stdout), (75, ""))
            self.assertIn("busy, run again", r.stderr)
            self.assertEqual(self.state("UDID-A"), "Shutdown")
        finally:
            self.lease("android", "release", "a", **env)


if __name__ == "__main__":
    unittest.main()
