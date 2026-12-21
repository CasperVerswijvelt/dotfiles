import fcntl
import os
import signal
import stat
import subprocess
import sys
import tempfile
import time
import unittest

TOOL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "orb-lease")  # the shim

FAKE_ORB = """#!/bin/sh
[ -e "$FAKE_ORB_DIR/fail_$1" ] && { [ -e "$FAKE_ORB_DIR/up_despite_fail" ] && echo Running > "$FAKE_ORB_DIR/state"; echo "boom" >&2; exit 1; }
# fake orb: state in $FAKE_ORB_DIR/state, calls logged to $FAKE_ORB_DIR/calls
echo "$1" >> "$FAKE_ORB_DIR/calls"
case "$1" in
  status) cat "$FAKE_ORB_DIR/state" ;;
  start) echo Running > "$FAKE_ORB_DIR/state" ;;
  stop) echo Stopped > "$FAKE_ORB_DIR/state" ;;
esac
"""


class OrbLeaseTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = self.tmp.name
        self.fake = os.path.join(root, "fake")
        self.state_dir = os.path.join(root, "lease", "orb")
        os.makedirs(self.fake)
        path = os.path.join(self.fake, "orb")
        with open(path, "w") as f:
            f.write(FAKE_ORB)
        os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR)
        self.env = dict(os.environ, PATH=self.fake + os.pathsep + os.environ["PATH"],
                        FAKE_ORB_DIR=self.fake, LEASE_DIR=os.path.dirname(self.state_dir),
                        ORB_LEASE_DIR=os.path.join(root, "old"))
        self.orb_state("Stopped")

    def tearDown(self):
        self.tmp.cleanup()

    def orb_state(self, value=None):
        p = os.path.join(self.fake, "state")
        if value is None:
            with open(p) as f:
                return f.read().strip()
        with open(p, "w") as f:
            f.write(value + "\n")

    def calls(self, verb):
        try:
            with open(os.path.join(self.fake, "calls")) as f:
                return f.read().split().count(verb)
        except OSError:
            return 0

    def run_tool(self, *args, env=None):
        return subprocess.run([TOOL, *args], env=dict(self.env, **(env or {})),
                              capture_output=True, text=True, timeout=30)

    def test_two_holders_stop_only_after_last_release(self):
        self.assertEqual(self.run_tool("acquire", "a").returncode, 0)
        self.assertEqual(self.run_tool("acquire", "b").returncode, 0)
        self.assertEqual(self.calls("start"), 1)
        self.run_tool("release", "a")
        self.assertEqual(self.calls("stop"), 0)
        self.assertEqual(self.orb_state(), "Running")
        self.run_tool("release", "b")
        self.assertEqual(self.calls("stop"), 1)
        self.assertEqual(self.orb_state(), "Stopped")
        self.assertIn("started by lease: no", self.run_tool("status").stdout)

    def test_adopts_running_orbstack_and_stops_after_last(self):
        self.orb_state("Running")
        r = self.run_tool("acquire", "a")
        self.assertEqual((r.returncode, r.stdout), (0, ""))
        self.run_tool("acquire", "b")
        self.assertIn("started by lease: yes", self.run_tool("status").stdout)
        self.run_tool("release", "a")
        self.assertEqual(self.calls("stop"), 0)
        self.run_tool("release", "b")
        self.assertEqual(self.calls("start"), 0)
        self.assertEqual(self.calls("stop"), 1)
        self.assertEqual(self.orb_state(), "Stopped")

    def test_starting_counts_as_up(self):
        self.orb_state("Starting")
        self.run_tool("acquire", "a")
        self.run_tool("release", "a")
        self.assertEqual(self.calls("start"), 0)
        self.assertEqual(self.calls("stop"), 1)

    def test_unreadable_status_exits_1_and_stops_nothing(self):
        self.orb_state("garbled")
        r = self.run_tool("acquire", "a")
        self.assertEqual(r.returncode, 1)
        self.assertIn("cannot read OrbStack status", r.stderr)
        self.assertEqual((self.calls("start"), self.calls("stop")), (0, 0))

    def test_stale_pid_holder_dropped_and_stop_follows(self):
        dead = subprocess.Popen([sys.executable, "-c", "pass"])
        dead.wait()
        self.run_tool("acquire", "ghost", "--pid", str(dead.pid))
        self.assertEqual(self.calls("start"), 1)
        r = self.run_tool("status")
        self.assertEqual(r.returncode, 0)
        self.assertIn("no holders", r.stdout)
        self.assertEqual(self.calls("stop"), 1)
        self.assertEqual(self.orb_state(), "Stopped")

    def test_live_pid_holder_kept(self):
        self.run_tool("acquire", "me", "--pid", str(os.getpid()))
        self.assertIn("me,", self.run_tool("status").stdout)
        self.assertEqual(self.calls("stop"), 0)

    def test_heartbeat_resets_age_and_does_not_restart(self):
        self.run_tool("acquire", "a")
        self.run_tool("acquire", "a")
        self.assertEqual(self.calls("start"), 1)
        # A fresh heartbeat survives a 60 s limit and is dropped by a negative one.
        r = self.run_tool("status", env={"ORB_LEASE_MAX_AGE": "60"})
        self.assertIn("a, ", r.stdout)
        old = self.run_tool("status", env={"ORB_LEASE_MAX_AGE": "-1"})
        self.assertIn("no holders", old.stdout)
        self.assertEqual(self.orb_state(), "Stopped")

    def test_failed_stop_keeps_started_and_next_command_retries(self):
        self.run_tool("acquire", "a")
        flag = os.path.join(self.fake, "fail_stop")
        open(flag, "w").close()
        self.assertEqual(self.run_tool("release", "a").returncode, 1)
        self.assertIn("started by lease: yes", self.run_tool("status").stdout)
        os.unlink(flag)
        self.assertEqual(self.run_tool("status").returncode, 0)
        self.assertEqual(self.orb_state(), "Stopped")
        self.assertIn("started by lease: no", self.run_tool("status").stdout)

    def test_failed_start_still_claims_so_stop_follows(self):
        open(os.path.join(self.fake, "fail_start"), "w").close()
        open(os.path.join(self.fake, "up_despite_fail"), "w").close()  # it comes up, the call still fails
        self.assertEqual(self.run_tool("acquire", "a").returncode, 1)
        self.assertEqual(self.orb_state(), "Running")
        self.assertEqual(self.run_tool("status").returncode, 0)
        self.assertEqual(self.orb_state(), "Stopped")

    def test_failed_start_never_up_does_not_claim(self):
        flag = os.path.join(self.fake, "fail_start")
        open(flag, "w").close()
        self.assertEqual(self.run_tool("acquire", "a").returncode, 1)
        os.unlink(flag)
        self.assertIn("started by lease: no", self.run_tool("status").stdout)
        self.assertEqual(self.calls("stop"), 0)

    def test_busy_lock_exits_75(self):
        os.makedirs(self.state_dir)
        with open(os.path.join(self.state_dir, "state.lock"), "a+") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            self.assertEqual(self.run_tool("status", env={"ORB_LEASE_WAIT": "0.3"}).returncode, 75)

    def start_run(self, *cmd, name="job"):
        return subprocess.Popen([TOOL, "run", name, "--", *cmd], env=self.env,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def wait_holders(self):
        for _ in range(100):
            if "no holders" not in self.run_tool("status").stdout:
                return
            time.sleep(0.05)
        self.fail("holder did not appear")

    def test_run_same_name_first_finishing_keeps_orbstack_up(self):
        long = self.start_run("sleep", "3")
        self.wait_holders()
        self.assertEqual(self.start_run("true").wait(timeout=20), 0)
        self.assertEqual(self.calls("stop"), 0)
        self.assertEqual(self.orb_state(), "Running")
        long.terminate()
        long.wait(timeout=20)
        self.assertEqual(self.calls("stop"), 1)
        self.assertEqual(self.orb_state(), "Stopped")

    def test_run_passes_exit_code_and_releases(self):
        self.assertEqual(self.start_run("sh", "-c", "exit 7").wait(timeout=20), 7)
        self.assertEqual(self.orb_state(), "Stopped")
        self.assertIn("no holders", self.run_tool("status").stdout)

    def test_run_sigterm_forwards_and_releases(self):
        p = self.start_run("sleep", "30")
        self.wait_holders()
        p.send_signal(signal.SIGTERM)
        self.assertEqual(p.wait(timeout=20), 128 + signal.SIGTERM)
        self.assertEqual(self.orb_state(), "Stopped")
        self.assertIn("no holders", self.run_tool("status").stdout)

    def test_run_busy_exits_75_without_running_cmd(self):
        marker = os.path.join(self.fake, "ran")
        os.makedirs(self.state_dir)
        with open(os.path.join(self.state_dir, "state.lock"), "a+") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            r = self.run_tool("run", "job", "--", "touch", marker, env={"ORB_LEASE_WAIT": "0.3"})
        self.assertEqual(r.returncode, 75)
        self.assertFalse(os.path.exists(marker))

    def test_run_sigint_reaches_child_once_and_releases(self):
        count = os.path.join(self.fake, "count")
        ready = os.path.join(self.fake, "ready")
        script = (
            "import signal, time\n"
            "n = []\n"
            "signal.signal(signal.SIGINT, lambda *a: n.append(1))\n"
            f"open({ready!r}, 'w').close()\n"
            "end = None\n"
            "while end is None or time.time() < end:\n"
            "    time.sleep(0.05)\n"
            "    if n and end is None:\n"
            "        end = time.time() + 1\n"
            f"open({count!r}, 'w').write(str(len(n)))\n")
        p = subprocess.Popen([TOOL, "run", "job", "--", sys.executable, "-c", script],
                             env=self.env, start_new_session=True)
        for _ in range(200):
            if os.path.exists(ready):
                break
            time.sleep(0.05)
        self.assertTrue(os.path.exists(ready))
        os.killpg(p.pid, signal.SIGINT)  # what a terminal Ctrl-C does
        self.assertEqual(p.wait(timeout=20), 0)
        with open(count) as f:
            self.assertEqual(f.read(), "1")
        self.assertEqual(self.orb_state(), "Stopped")
        self.assertIn("no holders", self.run_tool("status").stdout)

    def test_pid_holder_dropped_after_pid_max_age(self):
        self.run_tool("acquire", "long", "--pid", str(os.getpid()))
        time.sleep(0.2)
        r = self.run_tool("status", env={"ORB_LEASE_PID_MAX_AGE": "0.05"})
        self.assertIn("no holders", r.stdout)
        self.assertEqual(self.orb_state(), "Stopped")

    def test_live_pid_holder_not_dropped_by_age(self):
        self.run_tool("acquire", "long", "--pid", str(os.getpid()))
        time.sleep(0.2)
        r = self.run_tool("status", env={"ORB_LEASE_MAX_AGE": "0.05"})
        self.assertIn("long,", r.stdout)
        self.assertEqual(self.calls("stop"), 0)

    def test_usage(self):
        self.assertEqual(self.run_tool().returncode, 2)
        self.assertEqual(self.run_tool("acquire").returncode, 2)


if __name__ == "__main__":
    unittest.main()
