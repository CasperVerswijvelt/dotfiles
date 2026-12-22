import ast
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import unittest.mock

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.join(HERE, "lease")
SHIM = os.path.join(HERE, "emulator-lease")


def isolate(test, root):
    """Put fake ps, adb and emulator first on PATH for this test and its subprocesses; return their dir.
    Without them a release can SIGTERM a real emulator on the same console port."""
    fake = os.path.join(root, "fake")
    os.makedirs(fake)
    for name, text in (("ps", FAKE_PS), ("adb", FAKE_ADB), ("emulator", FAKE_EMULATOR)):
        path = os.path.join(fake, name)
        with open(path, "w") as f:
            f.write(text)
        os.chmod(path, 0o755)
    env = unittest.mock.patch.dict(os.environ, PATH=fake + os.pathsep + os.environ["PATH"], FAKE_DIR=fake)
    env.start()
    test.addCleanup(env.stop)
    # A fake that cannot be executed is skipped by the PATH lookup, which then finds the real ps.
    # Not an assert: python -O drops those, and the test would go on against the real processes.
    probe = subprocess.run(["ps", "-Ao", "pid=,pgid=,command="], capture_output=True)
    if (probe.returncode, probe.stdout) != (0, b""):
        raise RuntimeError("the real ps is reachable")
    return fake


class AndroidLeaseTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        isolate(self, self.dir.name)
        loader = importlib.machinery.SourceFileLoader("lease_mod", TOOL)
        spec = importlib.util.spec_from_loader("lease_mod", loader)
        self.m = importlib.util.module_from_spec(spec)
        loader.exec_module(self.m)
        emulator_procs_real = self.m.emulator_procs
        self.real_terminate = self.m.terminate
        self.adir = os.path.join(self.dir.name, "android")
        self.pdir = os.path.join(self.dir.name, "phone")
        os.makedirs(self.adir)
        self.m.ANDROID.dir = self.adir
        self.m.ANDROID.phone_dir = self.pdir
        self.m.ANDROID.old_dir = os.path.join(self.dir.name, "old")
        self.m.IOS.dir = os.path.join(self.dir.name, "ios")  # its real leases would count in the budget
        self.m.WAIT = 0.3
        self.m.POLL = 0.05
        self.m.BOOT_TIMEOUT = 2
        self.m.MAX_AGE = 3600
        self.m.MAX = 1
        self.serials = set()  # fake emulators that are up
        self.boots = []
        self.ports = []
        self.adb_calls = []
        self.m.adb = self.fake_adb
        self.real_start = self.m.start_emulator
        self.m.start_emulator = self.fake_start
        self.stopped = []
        self.m.stop_emulator = self.fake_stop
        self.m.proc_exited = lambda pid: False
        self.booting = set()  # listed by adb devices but not booted yet
        self.terminated = []
        self.m.emulator_procs = self.fake_procs
        self.m.terminate = lambda pid, pgid: self.terminated.append((pid, pgid))
        self.real_procs = emulator_procs_real
        self.m.STOP_WAIT = 0.3
        os.environ.pop("EMULATOR_AVD", None)

    def tearDown(self):
        self.dir.cleanup()

    @property
    def up(self):
        return "emulator-5554" in self.serials

    @up.setter
    def up(self, value):
        (self.serials.add if value else self.serials.discard)("emulator-5554")

    def fake_adb(self, *args, timeout=30):
        self.adb_calls.append(args)
        if args == ("devices",):
            return "List of devices attached\n" + "".join(f"{s}\tdevice\n" for s in sorted(self.serials))
        up = len(args) > 1 and args[1] in self.serials and args[1] not in self.booting
        if args[-1:] == ("sys.boot_completed",):
            return "1\n" if up else ""
        if args[2:] == ("get-state",):
            return "device\n" if up else ""
        if args[2:] == ("emu", "kill"):
            self.serials.discard(args[1])
        return ""

    def fake_procs(self, port):
        return [(4242, 4242)] if f"emulator-{port}" in self.serials else []

    def fake_stop(self, pid, serial=None):
        self.stopped.append(pid)
        if serial:
            self.fake_adb("-s", serial, "emu", "kill")

    def fake_start(self, avd, port):
        self.boots.append(avd)
        self.ports.append(port)
        self.serials.add(f"emulator-{port}")
        return 4242

    def run_main(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = self.m.main(["android", *argv])
        return rc, out.getvalue(), err.getvalue()

    def lease(self, slot=0):
        with open(os.path.join(self.adir, f"lease-{slot}.json")) as f:
            return json.load(f)

    def put_lease(self, owner, pid, age=0, slot=0, name=None):
        with open(os.path.join(self.adir, name or f"lease-{slot}.json"), "w") as f:
            json.dump({"owner": owner, "pid": pid, "emulator_pid": 1,
                       "serial": f"emulator-{5554 + 2 * slot}", "time": time.time() - age}, f)

    def dead_pid(self):
        p = subprocess.Popen(["true"])
        p.wait()
        return p.pid

    def test_acquire_boots_and_prints_serial(self):
        rc, out, _ = self.run_main("acquire", "a", "--avd", "pix", "--pid", str(os.getpid()))
        self.assertEqual((rc, out), (0, "emulator-5554\n"))
        self.assertEqual(self.boots, ["pix"])
        lease = self.lease()
        self.assertEqual((lease["owner"], lease["pid"], lease["emulator_pid"]), ("a", os.getpid(), 4242))

    def test_same_owner_gets_same_serial_without_reboot(self):
        self.run_main("acquire", "a", "--avd", "pix", "--pid", str(os.getpid()))
        rc, out, _ = self.run_main("acquire", "a", "--avd", "pix", "--pid", str(os.getpid()))
        self.assertEqual((rc, out), (0, "emulator-5554\n"))
        self.assertEqual(self.boots, ["pix"])

    def test_no_avd_is_exit_2(self):
        rc, out, _ = self.run_main("acquire", "a")
        self.assertEqual((rc, out), (2, ""))

    def test_second_owner_times_out_with_75(self):
        self.run_main("acquire", "a", "--avd", "pix", "--pid", str(os.getpid()))
        rc, out, err = self.run_main("acquire", "b", "--avd", "pix", "--pid", str(os.getpid()))
        self.assertEqual((rc, out), (75, ""))
        self.assertIn("emulator busy, run again", err)
        self.assertEqual(self.lease()["owner"], "a")

    def test_dead_owner_lease_is_reclaimed_and_emulator_reused(self):
        self.up = True
        self.put_lease("a", self.dead_pid())
        rc, out, _ = self.run_main("acquire", "b", "--avd", "pix", "--pid", str(os.getpid()))
        self.assertEqual((rc, out), (0, "emulator-5554\n"))
        self.assertEqual(self.boots, [])
        self.assertEqual(self.lease()["owner"], "b")

    def test_dead_owner_with_dead_emulator_reboots(self):
        self.put_lease("a", self.dead_pid())
        rc, _, _ = self.run_main("acquire", "b", "--avd", "pix", "--pid", str(os.getpid()))
        self.assertEqual(rc, 0)
        self.assertEqual(self.boots, ["pix"])

    def test_no_pid_lease_stays_held_after_acquirer_is_gone(self):
        self.run_main("acquire", "a", "--avd", "pix")
        self.assertIsNone(self.lease()["pid"])
        rc, out, _ = self.run_main("acquire", "b", "--avd", "pix")
        self.assertEqual((rc, out), (75, ""))
        self.assertEqual(self.lease()["owner"], "a")

    def test_holder_reacquire_refreshes_age(self):
        self.m.MAX_AGE = 10
        self.run_main("acquire", "a", "--avd", "pix")
        self.put_lease("a", None, age=8)
        rc, out, _ = self.run_main("acquire", "a", "--avd", "pix")
        self.assertEqual((rc, out), (0, "emulator-5554\n"))
        self.assertLess(time.time() - self.lease()["time"], 2)
        self.put_lease("a", None, age=8)
        self.m.MAX_AGE = 10
        self.run_main("acquire", "a", "--avd", "pix")
        rc, _, _ = self.run_main("acquire", "b", "--avd", "pix")
        self.assertEqual(rc, 75)

    def test_max_age_lease_is_reclaimed(self):
        self.up = True
        self.m.MAX_AGE = 10
        self.put_lease("a", None, age=100)
        rc, _, _ = self.run_main("acquire", "b", "--avd", "pix", "--pid", str(os.getpid()))
        self.assertEqual(rc, 0)
        self.assertEqual(self.lease()["owner"], "b")
        # A holder with a live pid is kept past MAX_AGE, up to PID_MAX_AGE.
        self.put_lease("a", os.getpid(), age=100)
        self.assertEqual(self.run_main("acquire", "c", "--avd", "pix")[0], 75)
        self.m.PID_MAX_AGE = 50
        self.assertEqual(self.run_main("acquire", "c", "--avd", "pix")[0], 0)

    def test_release_by_holder_kills_and_frees(self):
        self.run_main("acquire", "a", "--avd", "pix", "--pid", str(os.getpid()))
        rc, _, _ = self.run_main("release", "a")
        self.assertEqual(rc, 0)
        self.assertIn(("-s", "emulator-5554", "emu", "kill"), self.adb_calls)
        self.assertFalse(self.up)
        self.assertFalse(self.lease_file_exists())

    def test_release_by_non_holder_is_noop(self):
        self.run_main("acquire", "a", "--avd", "pix", "--pid", str(os.getpid()))
        self.adb_calls.clear()
        rc, _, err = self.run_main("release", "b")
        self.assertEqual(rc, 0)
        self.assertIn("holds no lease", err)
        self.assertEqual(self.adb_calls, [])
        self.assertEqual(self.lease()["owner"], "a")

    PS = (" 100   100 /sdk/emulator/qemu/darwin-aarch64/qemu-system-aarch64 -avd pix -port 5554 -read-only\n"
          " 101   100 /sdk/emulator/emulator -avd pix -port 5554\n"
          " 102   102 /sdk/emulator/emulator -avd pix -port 55540\n"
          " 103   103 /sdk/emulator/emulator -avd pix -port 5556\n"
          " 104   104 sh -c cd x && emulator -port 5554\n"
          " 105   105 vim emulator -port 5554\n")

    def use_ps(self, text):
        self.m.emulator_procs = self.real_procs
        self.m.ps_output = lambda: text

    def test_emulator_procs_match_is_anchored(self):
        self.use_ps(self.PS)
        self.assertEqual(self.m.emulator_procs(5554), [(100, 100), (101, 100)])
        self.assertEqual(self.m.emulator_procs(5556), [(103, 103)])
        self.assertEqual(self.m.emulator_procs(55540), [(102, 102)])

    def test_release_with_adb_blind_and_qemu_alive_keeps_lease_and_fails(self):
        self.run_main("acquire", "a", "--avd", "pix")
        self.m.adb = lambda *a, timeout=30: ""  # adb lists nothing
        self.use_ps(self.PS)
        rc, _, err = self.run_main("release", "a")
        self.assertEqual(rc, 1)
        self.assertIn("lease of a kept", err)
        self.assertTrue(self.lease_file_exists())
        self.assertIn((100, 100), self.terminated)

    def test_release_with_ps_failure_keeps_lease(self):
        self.run_main("acquire", "a", "--avd", "pix")
        self.use_ps(None)
        rc, _, _ = self.run_main("release", "a")
        self.assertEqual(rc, 1)
        self.assertTrue(self.lease_file_exists())

    def test_release_does_not_signal_reused_stored_pid(self):
        self.run_main("acquire", "a", "--avd", "pix")
        self.put_lease("a", None)  # stored emulator_pid 1 is alive but not an emulator
        self.use_ps(" 1   1 /sbin/launchd\n")
        rc, _, _ = self.run_main("release", "a")
        self.assertEqual(rc, 0)
        self.assertEqual(self.terminated, [])
        self.assertFalse(self.lease_file_exists())

    def test_release_without_adb_kills_matched_group_and_frees(self):
        self.run_main("acquire", "a", "--avd", "pix")
        self.m.adb = lambda *a, timeout=30: ""
        self.m.terminate = self.real_terminate
        state = {"up": True}
        self.m.emulator_procs = self.real_procs
        self.m.ps_output = lambda: self.PS if state["up"] else ""
        with unittest.mock.patch.object(os, "killpg", side_effect=lambda g, s: state.update(up=False)) as kg, \
                unittest.mock.patch.object(os, "kill") as k:
            rc, _, _ = self.run_main("release", "a")
        self.assertEqual(rc, 0)
        self.assertIn(unittest.mock.call(100, signal.SIGTERM), kg.call_args_list)
        self.assertFalse(self.lease_file_exists())

    def test_find_bin_falls_back_to_sdk_dirs(self):
        sdk = os.path.join(self.adir, "sdk")
        os.makedirs(os.path.join(sdk, "emulator"))
        path = os.path.join(sdk, "emulator", "emulator")
        with open(path, "w") as f:
            f.write("#!/bin/sh\n")
        os.chmod(path, 0o755)
        env = {"PATH": self.dir.name, "ANDROID_HOME": sdk}
        with unittest.mock.patch.dict(os.environ, env):
            self.assertEqual(self.m.find_bin("emulator"), path)

    def test_acquire_without_emulator_binary_fails_cleanly(self):
        self.m.start_emulator = self.real_start
        self.m.find_bin = lambda name: None
        rc, out, err = self.run_main("acquire", "a", "--avd", "pix")
        self.assertEqual((rc, out), (1, ""))
        self.assertIn("emulator binary not found", err)
        self.assertFalse(self.lease_file_exists())

    def test_status(self):
        self.assertEqual(self.run_main("status")[1], "free\n")
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(self.m.main(["status"]), 2)
        self.put_lease("a", os.getpid(), age=5)
        out = self.run_main("status")[1]
        self.assertRegex(out, r"^a, emulator-5554, \d+s\n$")

    def lease_file_exists(self, slot=0):
        return os.path.exists(os.path.join(self.adir, f"lease-{slot}.json"))

    def test_boot_timeout_kills_started_emulator_and_leaves_no_lease(self):
        self.m.BOOT_TIMEOUT = 0.3
        self.m.WAIT = 30
        self.m.start_emulator = lambda avd, port: 4242  # never comes up
        t0 = time.monotonic()
        rc, out, _ = self.run_main("acquire", "a", "--avd", "pix")
        self.assertEqual((rc, out), (1, ""))
        self.assertLess(time.monotonic() - t0, 2)
        self.assertEqual(self.stopped, [4242])
        self.assertFalse(self.lease_file_exists())

    def test_boot_wait_is_capped_by_acquire_budget(self):
        self.m.BOOT_TIMEOUT = 30
        self.m.WAIT = 0.3
        self.m.start_emulator = lambda avd, port: 4242
        t0 = time.monotonic()
        rc, out, _ = self.run_main("acquire", "a", "--avd", "pix")
        self.assertEqual((rc, out), (75, ""))
        self.assertLess(time.monotonic() - t0, 3)
        self.assertEqual(self.stopped, [])
        self.assertFalse(self.lease_file_exists())

    def test_boot_early_exit_stops_waiting_and_kills(self):
        self.m.BOOT_TIMEOUT = 30
        self.m.start_emulator = lambda avd, port: 4242
        self.m.proc_exited = lambda pid: True
        t0 = time.monotonic()
        rc, out, _ = self.run_main("acquire", "a", "--avd", "pix")
        self.assertEqual((rc, out), (1, ""))
        self.assertLess(time.monotonic() - t0, 2)
        self.assertEqual(self.stopped, [4242])
        self.assertFalse(self.lease_file_exists())

    def test_holder_reacquire_with_dead_emulator_reboots(self):
        self.run_main("acquire", "a", "--avd", "pix")
        self.up = False
        rc, out, _ = self.run_main("acquire", "a", "--avd", "pix")
        self.assertEqual((rc, out), (0, "emulator-5554\n"))
        self.assertEqual(self.boots, ["pix", "pix"])
        self.assertEqual(self.lease()["owner"], "a")

    def test_busy_waiters_are_served_in_fifo_order(self):
        self.m.WAIT = 10
        self.run_main("acquire", "a", "--avd", "pix")
        order = []
        real = self.m.try_take

        def spy(res, owner, opts, pid, deadline):
            r = real(res, owner, opts, pid, deadline)
            if r[0] == "ok":
                order.append(owner)
            return r

        self.m.try_take = spy
        qdir = os.path.join(self.pdir, "queue")
        threads = []
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            for i, owner in enumerate(("b", "c")):
                t = threading.Thread(target=self.m.cmd_acquire, args=(self.m.ANDROID, owner, {"avd": "pix"}, None))
                t.start()
                threads.append(t)
                end = time.monotonic() + 5
                while len(os.listdir(qdir)) < i + 1 and time.monotonic() < end:
                    time.sleep(0.01)
            self.m.main(["android", "release", "a"])
            end = time.monotonic() + 5
            while "b" not in order and time.monotonic() < end:
                time.sleep(0.01)
            self.assertEqual(order, ["b"])
            self.m.main(["android", "release", "b"])
            for t in threads:
                t.join(10)
        self.assertEqual(order, ["b", "c"])

    def test_status_with_malformed_lease_does_not_raise(self):
        with open(os.path.join(self.adir, "lease-0.json"), "w") as f:
            json.dump({"owner": "a"}, f)
        self.assertEqual(self.run_main("status")[0], 0)

    def test_second_lease_granted_at_max_2_with_different_serial(self):
        self.m.MAX = 2
        rc_a, out_a, _ = self.run_main("acquire", "a", "--avd", "pix")
        rc_b, out_b, _ = self.run_main("acquire", "b", "--avd", "pix")
        self.assertEqual((rc_a, out_a, rc_b, out_b), (0, "emulator-5554\n", 0, "emulator-5556\n"))
        self.assertEqual(self.ports, [5554, 5556])
        self.assertEqual((self.lease(0)["owner"], self.lease(1)["owner"]), ("a", "b"))

    def test_third_owner_is_busy_at_max_2(self):
        self.m.MAX = 2
        self.run_main("acquire", "a", "--avd", "pix")
        self.run_main("acquire", "b", "--avd", "pix")
        rc, out, _ = self.run_main("acquire", "c", "--avd", "pix")
        self.assertEqual((rc, out), (75, ""))

    def test_second_owner_queues_at_max_1(self):
        self.run_main("acquire", "a", "--avd", "pix")
        rc, out, _ = self.run_main("acquire", "b", "--avd", "pix")
        self.assertEqual((rc, out), (75, ""))
        self.assertFalse(self.lease_file_exists(1))

    def test_release_frees_only_that_slot(self):
        self.m.MAX = 2
        self.run_main("acquire", "a", "--avd", "pix")
        self.run_main("acquire", "b", "--avd", "pix")
        self.run_main("release", "b")
        self.assertEqual(self.serials, {"emulator-5554"})
        self.assertFalse(self.lease_file_exists(1))
        self.assertEqual(self.lease(0)["owner"], "a")
        rc, out, _ = self.run_main("acquire", "c", "--avd", "pix")
        self.assertEqual((rc, out), (0, "emulator-5556\n"))

    def test_owner_reacquire_keeps_its_slot(self):
        self.m.MAX = 2
        self.run_main("acquire", "a", "--avd", "pix")
        self.run_main("acquire", "b", "--avd", "pix")
        rc, out, _ = self.run_main("acquire", "b", "--avd", "pix")
        self.assertEqual((rc, out), (0, "emulator-5556\n"))
        self.assertEqual(self.boots, ["pix", "pix"])

    def test_stale_slot_1_reclaimed_and_emulator_reused(self):
        self.m.MAX = 2
        self.serials = {"emulator-5554", "emulator-5556"}
        self.put_lease("a", os.getpid(), slot=0)
        self.put_lease("x", self.dead_pid(), slot=1)
        rc, out, _ = self.run_main("acquire", "b", "--avd", "pix")
        self.assertEqual((rc, out), (0, "emulator-5556\n"))
        self.assertEqual(self.boots, [])
        self.assertEqual(self.lease(1)["owner"], "b")

    def test_legacy_lease_json_becomes_slot_0(self):
        self.up = True
        self.put_lease("a", None, name="lease.json")
        rc, _, _ = self.run_main("acquire", "b", "--avd", "pix")
        self.assertEqual(rc, 75)
        self.assertEqual(self.lease(0)["owner"], "a")
        self.assertFalse(os.path.exists(os.path.join(self.adir, "lease.json")))

    def test_status_lists_every_slot(self):
        self.m.MAX = 2
        self.put_lease("a", os.getpid(), age=5, slot=1)
        out = self.run_main("status")[1]
        self.assertRegex(out, r"^slot 0: free\nslot 1: a, emulator-5556, \d+s\n$")

    def test_max_default_follows_ram(self):
        import resources
        real = resources.sysctl
        self.addCleanup(setattr, resources, "sysctl", real)
        resources.sysctl = lambda name: {"hw.memsize": 48 * 2**30}.get(name)
        self.assertEqual(resources.default_phone_max(), 2)
        resources.sysctl = lambda name: {"hw.memsize": 24 * 2**30}.get(name)
        self.assertEqual(resources.default_phone_max(), 1)
        resources.sysctl = lambda name: None
        self.assertEqual(resources.default_phone_max(), 1)

    def test_release_frees_every_slot_of_the_owner(self):
        self.m.MAX = 2
        self.serials = {"emulator-5554", "emulator-5556"}
        self.put_lease("a", None, slot=0)
        self.put_lease("a", None, slot=1)
        self.run_main("release", "a")
        self.assertFalse(self.lease_file_exists(0))
        self.assertFalse(self.lease_file_exists(1))
        self.assertEqual(self.serials, set())

    def test_lease_above_lowered_max_is_listed_and_released(self):
        self.put_lease("a", None, slot=1)
        self.assertRegex(self.run_main("status")[1], r"^slot 0: free\nslot 1: a, emulator-5556, \d+s\n$")
        self.run_main("release", "a")
        self.assertFalse(self.lease_file_exists(1))

    def test_budget_shared_across_resources(self):
        class Fake(self.m.Resource):
            name, kind, noun = "fake", self.m.EXCLUSIVE, "fake"
            up = False

            def is_up(self, slot):
                return self.up

            def start(self, slot, opts):
                self.up = True
                return {}

            def stop(self, slot):
                self.up = False
                return True

            def slot_id(self, slot):
                return f"fake-{slot}"

        fake = Fake(os.path.join(self.dir.name, "fake"), self.pdir)
        self.m.RESOURCES["fake"] = fake
        self.assertEqual(self.run_main("acquire", "a", "--avd", "pix")[0], 0)
        out, err = io.StringIO(), io.StringIO()
        t0 = time.monotonic()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = self.m.main(["fake", "acquire", "b"])
        self.assertEqual((rc, out.getvalue()), (75, ""))
        self.assertIn("busy, run again", err.getvalue())
        self.assertLess(time.monotonic() - t0, 2)
        self.assertFalse(fake.up)
        self.assertEqual(os.listdir(os.path.join(self.pdir, "queue")), [])
        self.run_main("release", "a")
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            self.assertEqual(self.m.main(["fake", "acquire", "b"]), 0)
        # The budget counts live leases of both: at MAX 2 one more place is left, then none.
        self.m.MAX = 2
        self.assertEqual(self.run_main("acquire", "c", "--avd", "pix")[0], 0)
        self.assertEqual(self.run_main("acquire", "d", "--avd", "pix")[0], 75)

    def hold_phone_lock(self, seconds):
        with self.m.leaselib.StateLock(self.pdir):
            time.sleep(seconds)

    def test_deadline_covers_lock_queue_and_boot(self):
        self.m.WAIT = 0.8
        self.m.BOOT_TIMEOUT = 30

        def slow_boot(avd, port):
            self.boots.append(avd)
            self.serials.add(f"emulator-{port}")
            self.booting.add(f"emulator-{port}")
            return 4242

        self.m.start_emulator = slow_boot
        holder = threading.Thread(target=self.hold_phone_lock, args=(0.3,))
        holder.start()
        time.sleep(0.05)
        t0 = time.monotonic()
        rc, out, _ = self.run_main("acquire", "a", "--avd", "pix")
        elapsed = time.monotonic() - t0
        holder.join()
        self.assertEqual((rc, out), (75, ""))
        self.assertLess(elapsed, 1.5)
        self.assertGreater(elapsed, 0.7)
        self.assertEqual(self.boots, ["pix"])
        self.assertEqual(self.stopped, [])
        self.assertFalse(self.lease_file_exists())
        # The next acquire adopts the booting device instead of starting another.
        timer = threading.Timer(0.2, self.booting.clear)
        timer.start()
        rc, out, _ = self.run_main("acquire", "a", "--avd", "pix")
        timer.join()
        self.assertEqual((rc, out), (0, "emulator-5554\n"))
        self.assertEqual(self.boots, ["pix"])

    def old_lease(self, name, lease):
        old = self.m.ANDROID.old_dir
        os.makedirs(old, exist_ok=True)
        with open(os.path.join(old, name), "w") as f:
            json.dump(lease, f)

    def test_migrates_old_emulator_lease_dir(self):
        self.m.MAX = 2
        self.serials = {"emulator-5554"}
        now = time.time()
        self.old_lease("lease-0.json", {"owner": "a", "pid": os.getpid(), "serial": "emulator-5554", "time": now})
        self.old_lease("lease-1.json", {"owner": "x", "pid": self.dead_pid(), "time": now})
        old = self.m.ANDROID.old_dir
        for name in ("state.lock", "counter", "emulator.log"):
            open(os.path.join(old, name), "w").close()
        os.makedirs(os.path.join(old, "queue"))
        rc, out, _ = self.run_main("acquire", "b", "--avd", "pix")
        self.assertEqual((rc, out), (0, "emulator-5556\n"))
        self.assertEqual(self.lease(0)["owner"], "a")
        self.assertEqual(self.lease(1)["owner"], "b")
        self.assertFalse(os.path.exists(old))
        self.assertEqual(self.run_main("release", "a")[0], 0)
        self.assertEqual(self.serials, {"emulator-5556"})

    def test_migrates_old_orb_lease_dir(self):
        calls = []

        class Orb(self.m.Resource):
            name, kind, noun = "orbfake", self.m.SHARED, "orb"

            def is_up(self, slot):
                return True

            def start(self, slot, opts):
                calls.append("start")
                return {}

            def stop(self, slot):
                calls.append("stop")
                return True

        old = os.path.join(self.dir.name, "orb-old")
        os.makedirs(old)
        now = time.time()
        with open(os.path.join(old, "lease.json"), "w") as f:
            json.dump({"started": True, "holders": {"a": {"pid": os.getpid(), "time": now},
                                                    "dead": {"pid": self.dead_pid(), "time": now}}}, f)
        open(os.path.join(old, "state.lock"), "w").close()
        res = Orb(os.path.join(self.dir.name, "orb"), None, old)
        self.m.RESOURCES["orbfake"] = res
        self.m.migrate(res)
        self.assertFalse(os.path.exists(old))
        state = self.m.shared_load(res)
        self.assertEqual((state["started"], sorted(state["holders"])), (True, ["a"]))
        # The old holder is honoured: b joining and leaving does not stop it, a leaving does.
        self.assertEqual(self.m.main(["orbfake", "acquire", "b"]), 0)
        self.assertEqual(self.m.main(["orbfake", "release", "b"]), 0)
        self.assertEqual(calls, [])
        self.assertEqual(self.m.main(["orbfake", "release", "a"]), 0)
        self.assertEqual(calls, ["stop"])

    def test_foreign_emulator_on_port_fails_fast_with_message(self):
        self.m.BOOT_TIMEOUT = 30
        self.m.start_emulator = lambda avd, port: 4242  # exits at once: port taken
        self.m.proc_exited = lambda pid: True
        rc, out, err = self.run_main("acquire", "a", "--avd", "pix")
        self.assertEqual((rc, out), (1, ""))
        self.assertIn("console port 5554", err)


    def test_adopts_running_device(self):
        self.up = True
        rc, out, _ = self.run_main("acquire", "a", "--avd", "pix")
        self.assertEqual((rc, out), (0, "emulator-5554\n"))
        self.assertEqual(self.boots, [])
        self.assertEqual(self.run_main("release", "a")[0], 0)
        self.assertFalse(self.up)
        self.assertFalse(self.lease_file_exists())

    def test_run_exclusive_releases_on_exit(self):
        code = "import os, sys; sys.exit(7 if os.environ.get('ANDROID_SERIAL') == 'emulator-5554' else 3)"
        rc, out, err = self.run_main("run", "t", "--avd", "pix", "--", sys.executable, "-c", code)
        self.assertEqual((rc, out), (7, ""))
        self.assertIn("emulator-5554", err)
        self.assertEqual(self.boots, ["pix"])
        self.assertFalse(self.up)
        self.assertFalse(self.lease_file_exists())

    def test_run_busy_does_not_run_the_command(self):
        self.run_main("acquire", "a", "--avd", "pix")
        rc, _, err = self.run_main("run", "t", "--avd", "pix", "--", sys.executable, "-c", "raise SystemExit(9)")
        self.assertEqual(rc, 75)
        self.assertIn("emulator busy, run again", err)
        self.assertEqual(self.lease()["owner"], "a")


    def stand_in(self, port):
        """A harmless process that the real ps shows as an emulator on this port, in its own process group."""
        p = subprocess.Popen(["emulator", "-e", "sleep 60", "--", "-port", str(port)], executable="/usr/bin/perl",
                             start_new_session=True)
        reaper = threading.Thread(target=p.wait)  # a zombie would still look alive to the fake ps
        reaper.start()
        self.addCleanup(reaper.join)
        self.addCleanup(p.kill)
        return p

    def test_release_sees_only_the_fake_process_list(self):
        port = 59998  # no lease slot's port, so no other session's release matches the stand-ins
        self.m.BASE_PORT = port
        self.m.emulator_procs, self.m.terminate = self.real_procs, self.real_terminate
        self.m.STOP_WAIT = 30  # one slow fake ps call under load must not fail the release
        unlisted, listed = self.stand_in(port), self.stand_in(port)
        real = subprocess.run(["/bin/ps", "-o", "command=", "-p", str(unlisted.pid)], capture_output=True, text=True)
        self.assertRegex(real.stdout, rf"^emulator .*-port {port}$")
        with open(os.path.join(os.environ["FAKE_DIR"], "procs"), "w") as f:
            f.write(f"{listed.pid} {listed.pid} emulator -port {port}\n")
        self.assertEqual(self.run_main("acquire", "a", "--avd", "pix")[0], 0)
        self.assertEqual(self.run_main("release", "a")[0], 0)
        self.assertEqual(listed.wait(timeout=5), -signal.SIGTERM)
        self.assertIsNone(unlisted.poll())


class ToolPathTest(unittest.TestCase):
    def test_no_process_or_device_tool_is_called_by_absolute_path(self):
        """A call by absolute path would pass by the fakes on PATH and reach real processes."""
        tool = re.compile(r"(?<![\w.~-])~?/(?:[\w.-]+(?: [\w.-]+)*/)*"
                          r"(?:ps|adb|emulator|xcrun|orb|simctl|pkill|pgrep|killall|lsof)(?![\w./-])")
        for name in ("lease", "leaselib.py", "emulator-lease"):
            with open(os.path.join(HERE, name)) as f:
                tree = ast.parse(f.read())
            found = [n.value for n in ast.walk(tree)
                     if isinstance(n, ast.Constant) and isinstance(n.value, str) and tool.search(n.value)]
            self.assertEqual(found, [], name)


class SharedKindTest(unittest.TestCase):
    """The shared kind through a fake resource: many holders, stop after the last."""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        isolate(self, self.dir.name)
        loader = importlib.machinery.SourceFileLoader("lease_mod_shared", TOOL)
        spec = importlib.util.spec_from_loader("lease_mod_shared", loader)
        self.m = importlib.util.module_from_spec(spec)
        loader.exec_module(self.m)
        test = self
        self.calls = []
        self.running = False

        class Fake(self.m.Resource):
            name, kind, noun = "fake", self.m.SHARED, "fake"

            def is_up(self, slot):
                return test.running

            def start(self, slot, opts):
                test.calls.append("start")
                test.running = True
                return {}

            def stop(self, slot):
                test.calls.append("stop")
                test.running = False
                return True

        self.res = Fake(self.dir.name)
        self.m.RESOURCES["fake"] = self.res

    def tearDown(self):
        self.dir.cleanup()

    def main(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = self.m.main(["fake", *argv])
        return rc, out.getvalue(), err.getvalue()

    def test_shared_kind_stops_after_last_holder(self):
        self.assertEqual(self.main("acquire", "a")[:2], (0, ""))
        self.assertEqual(self.main("acquire", "b")[0], 0)
        self.assertEqual(self.calls, ["start"])
        self.main("release", "a")
        self.assertTrue(self.running)
        self.main("release", "b")
        self.assertEqual(self.calls, ["start", "stop"])

    def test_shared_kind_adopts_running_and_stops_after_last(self):
        self.running = True
        self.main("acquire", "a")
        self.main("release", "a")
        self.assertEqual(self.calls, ["stop"])


FAKE_PS = """#!/bin/sh
# fake ps: only the lines of $FAKE_DIR/procs ("pid pgid command") whose process is alive.
# It takes the arguments lease passes and no others.
[ $# = 2 ] && [ "$1" = -Ao ] && [ "$2" = pid=,pgid=,command= ] || exit 1
[ -f "$FAKE_DIR/procs" ] || exit 0
while read -r pid line; do
  kill -0 "$pid" 2>/dev/null && echo "$pid $line"
done < "$FAKE_DIR/procs"
exit 0
"""

FAKE_ADB = """#!/bin/sh
# fake adb: a device is up while $FAKE_DIR/up-<serial> exists
d="$FAKE_DIR"
if [ "$1" = devices ]; then
  echo "List of devices attached"
  for f in "$d"/up-*; do [ -e "$f" ] && printf '%s\tdevice\n' "${f##*/up-}"; done
  exit 0
fi
s="$2"; shift 2
case "$*" in
  "shell getprop sys.boot_completed") [ -e "$d/up-$s" ] && echo 1 ;;
  get-state) [ -e "$d/up-$s" ] && echo device ;;
  "emu kill") rm -f "$d/up-$s" ;;
esac
exit 0
"""

FAKE_EMULATOR = """#!/bin/sh
# fake emulator: logs argv, marks emulator-<port> up, then idles until the test removes $FAKE_DIR
# (at most 200 sleeps of 0.1 s: about 20 s, longer under load), so no teardown has to signal a recorded pid
echo "$@" >> "$FAKE_DIR/emulator-argv"
while [ $# -gt 0 ]; do [ "$1" = -port ] && port="$2"; shift; done
touch "$FAKE_DIR/up-emulator-$port"
n=0
while [ -d "$FAKE_DIR" ] && [ $n -lt 200 ]; do sleep 0.1; n=$((n+1)); done
"""


class EmulatorShimTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.fake = isolate(self, self.tmp.name)
        self.env = dict(os.environ,
                        LEASE_DIR=os.path.join(self.tmp.name, "state"), EMULATOR_LEASE_DIR=os.path.join(self.tmp.name, "old"),
                        EMULATOR_LEASE_MAX="1",
                        EMULATOR_LEASE_WAIT="5", EMULATOR_LEASE_POLL="0.05", EMULATOR_STOP_WAIT="1")
        self.env.pop("EMULATOR_AVD", None)

    def tearDown(self):
        self.tmp.cleanup()

    def shim(self, *argv, **env):
        return subprocess.run([SHIM, *argv], capture_output=True, text=True, timeout=30,
                              env=dict(self.env, **env))

    def test_emulator_shim_interface(self):
        r = self.shim("acquire", "a", "--avd", "pix")
        self.assertEqual((r.returncode, r.stdout), (0, "emulator-5554\n"))
        with open(os.path.join(self.fake, "emulator-argv")) as f:
            argv = f.read().split()
        self.assertEqual(argv[:2], ["-avd", "pix"])
        self.assertIn("-read-only", argv)
        self.assertEqual(argv[argv.index("-port") + 1], "5554")
        busy = self.shim("acquire", "b", "--avd", "pix", EMULATOR_LEASE_WAIT="0.3")
        self.assertEqual((busy.returncode, busy.stdout), (75, ""))
        self.assertIn("emulator busy, run again", busy.stderr)
        self.assertRegex(self.shim("status").stdout, r"^a, emulator-5554, \d+s\n$")
        self.assertEqual(self.shim("release", "a").returncode, 0)
        self.assertEqual(self.shim("status").stdout, "free\n")
        run = self.shim("run", "t", "--", "sh", "-c", 'echo "$ANDROID_SERIAL"', EMULATOR_AVD="pix")
        self.assertEqual((run.returncode, run.stdout), (0, "emulator-5554\n"))
        self.assertIn("emulator-5554", run.stderr)
        self.assertEqual(self.shim("status").stdout, "free\n")
        self.assertEqual(self.shim("acquire", "a").returncode, 2)


if __name__ == "__main__":
    unittest.main()
