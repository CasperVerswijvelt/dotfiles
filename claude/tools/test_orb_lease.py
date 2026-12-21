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
# fake orb: machine states in $FAKE_ORB_DIR/m_<name> (running|stopped), engine in $FAKE_ORB_DIR/engine
# (up|down), calls (verb and args) logged to $FAKE_ORB_DIR/calls. A bare `orb stop` fails loudly.
D="$FAKE_ORB_DIR"
echo "$*" >> "$D/calls"
[ "$1" = stop ] && [ -z "$2" ] && { echo "BARE STOP" >&2; echo bare >> "$D/bare_stop"; exit 99; }
[ -e "$D/fail_$1" ] && { [ -e "$D/up_despite_fail" ] && echo running > "$D/m_$2"; echo "boom" >&2; exit 1; }
engine=$(cat "$D/engine")
case "$1" in
  status) [ "$engine" = up ] && echo Running || echo Stopped ;;
  list)
    [ "$engine" = up ] || { echo "OrbStack is not running" >&2; exit 1; }
    printf '['; sep=''
    for f in "$D"/m_*; do
      [ -e "$f" ] || continue
      printf '%s{"name":"%s","state":"%s"}' "$sep" "${f##*/m_}" "$(cat "$f")"; sep=,
    done
    printf ']\n' ;;
  start)
    echo up > "$D/engine"
    [ -e "$D/m_$2" ] || { echo "machine not found" >&2; exit 1; }
    echo running > "$D/m_$2" ;;
  stop)
    [ -e "$D/m_$2" ] || { echo "machine not found" >&2; exit 1; }
    echo stopped > "$D/m_$2" ;;
esac
"""


class OrbLeaseTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = self.tmp.name
        self.fake = os.path.join(root, "fake")
        self.lease_root = os.path.join(root, "lease")
        self.state_dir = os.path.join(self.lease_root, "orb", "flt")
        os.makedirs(self.fake)
        path = os.path.join(self.fake, "orb")
        with open(path, "w") as f:
            f.write(FAKE_ORB)
        os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR)
        self.env = dict(os.environ, PATH=self.fake + os.pathsep + os.environ["PATH"],
                        FAKE_ORB_DIR=self.fake, LEASE_DIR=self.lease_root,
                        ORB_LEASE_DIR=os.path.join(root, "old"))
        self.env.pop("LEASE_ORB_MACHINE", None)
        with open(os.path.join(self.fake, "engine"), "w") as f:
            f.write("up\n")
        self.orb_state("stopped")

    def tearDown(self):
        self.tmp.cleanup()

    def orb_state(self, value=None, machine="flt"):
        p = os.path.join(self.fake, f"m_{machine}")
        if value is None:
            with open(p) as f:
                return f.read().strip()
        with open(p, "w") as f:
            f.write(value + "\n")

    def engine(self):
        with open(os.path.join(self.fake, "engine")) as f:
            return f.read().strip()

    def calls(self, verb, machine=None):
        """Number of orb calls with this verb (and, when given, on this machine)."""
        try:
            with open(os.path.join(self.fake, "calls")) as f:
                lines = [x.split() for x in f.read().splitlines()]
        except OSError:
            return 0
        return sum(1 for x in lines if x[:1] == [verb] and (machine is None or x[1:2] == [machine]))

    def run_tool(self, *args, env=None):
        return subprocess.run([TOOL, *args], env=dict(self.env, **(env or {})),
                              capture_output=True, text=True, timeout=30)

    def test_two_holders_stop_only_after_last_release(self):
        self.assertEqual(self.run_tool("acquire", "a").returncode, 0)
        self.assertEqual(self.run_tool("acquire", "b").returncode, 0)
        self.assertEqual(self.calls("start"), 1)
        self.run_tool("release", "a")
        self.assertEqual(self.calls("stop"), 0)
        self.assertEqual(self.orb_state(), "running")
        self.run_tool("release", "b")
        self.assertEqual(self.calls("stop"), 1)
        self.assertEqual(self.orb_state(), "stopped")
        self.assertIn("started by lease: no", self.run_tool("status").stdout)

    def test_adopts_running_orbstack_and_stops_after_last(self):
        self.orb_state("running")
        r = self.run_tool("acquire", "a")
        self.assertEqual((r.returncode, r.stdout), (0, ""))
        self.run_tool("acquire", "b")
        self.assertIn("started by lease: yes", self.run_tool("status").stdout)
        self.run_tool("release", "a")
        self.assertEqual(self.calls("stop"), 0)
        self.run_tool("release", "b")
        self.assertEqual(self.calls("start"), 0)
        self.assertEqual(self.calls("stop"), 1)
        self.assertEqual(self.orb_state(), "stopped")

    def test_starting_counts_as_up(self):
        self.orb_state("starting")
        self.run_tool("acquire", "a")
        self.run_tool("release", "a")
        self.assertEqual(self.calls("start"), 0)
        self.assertEqual(self.calls("stop"), 1)

    def test_unreadable_status_exits_1_and_stops_nothing(self):
        self.orb_state("garbled")
        r = self.run_tool("acquire", "a")
        self.assertEqual(r.returncode, 1)
        self.assertIn("cannot read the state of OrbStack machine flt", r.stderr)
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
        self.assertEqual(self.orb_state(), "stopped")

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
        self.assertEqual(self.orb_state(), "stopped")

    def test_failed_stop_keeps_started_and_next_command_retries(self):
        self.run_tool("acquire", "a")
        flag = os.path.join(self.fake, "fail_stop")
        open(flag, "w").close()
        self.assertEqual(self.run_tool("release", "a").returncode, 1)
        self.assertIn("started by lease: yes", self.run_tool("status").stdout)
        os.unlink(flag)
        self.assertEqual(self.run_tool("status").returncode, 0)
        self.assertEqual(self.orb_state(), "stopped")
        self.assertIn("started by lease: no", self.run_tool("status").stdout)

    def test_failed_start_still_claims_so_stop_follows(self):
        open(os.path.join(self.fake, "fail_start"), "w").close()
        open(os.path.join(self.fake, "up_despite_fail"), "w").close()  # it comes up, the call still fails
        self.assertEqual(self.run_tool("acquire", "a").returncode, 1)
        self.assertEqual(self.orb_state(), "running")
        self.assertEqual(self.run_tool("status").returncode, 0)
        self.assertEqual(self.orb_state(), "stopped")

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
        self.assertEqual(self.orb_state(), "running")
        long.terminate()
        long.wait(timeout=20)
        self.assertEqual(self.calls("stop"), 1)
        self.assertEqual(self.orb_state(), "stopped")

    def test_run_passes_exit_code_and_releases(self):
        self.assertEqual(self.start_run("sh", "-c", "exit 7").wait(timeout=20), 7)
        self.assertEqual(self.orb_state(), "stopped")
        self.assertIn("no holders", self.run_tool("status").stdout)

    def test_run_sigterm_forwards_and_releases(self):
        p = self.start_run("sleep", "30")
        self.wait_holders()
        p.send_signal(signal.SIGTERM)
        self.assertEqual(p.wait(timeout=20), 128 + signal.SIGTERM)
        self.assertEqual(self.orb_state(), "stopped")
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
        self.assertEqual(self.orb_state(), "stopped")
        self.assertIn("no holders", self.run_tool("status").stdout)

    def test_pid_holder_dropped_after_pid_max_age(self):
        self.run_tool("acquire", "long", "--pid", str(os.getpid()))
        time.sleep(0.2)
        r = self.run_tool("status", env={"ORB_LEASE_PID_MAX_AGE": "0.05"})
        self.assertIn("no holders", r.stdout)
        self.assertEqual(self.orb_state(), "stopped")

    def test_live_pid_holder_not_dropped_by_age(self):
        self.run_tool("acquire", "long", "--pid", str(os.getpid()))
        time.sleep(0.2)
        r = self.run_tool("status", env={"ORB_LEASE_MAX_AGE": "0.05"})
        self.assertIn("long,", r.stdout)
        self.assertEqual(self.calls("stop"), 0)

    def test_orb_machine_flag_and_env_default(self):
        for name in ("flt", "dev", "envm"):
            self.orb_state("stopped", name)
        self.run_tool("acquire", "a")
        self.assertEqual((self.calls("start", "flt"), self.calls("start")), (1, 1))
        self.run_tool("acquire", "b", "--machine", "dev")
        self.assertEqual(self.orb_state(machine="dev"), "running")
        self.assertTrue(os.path.isfile(os.path.join(self.lease_root, "orb", "dev", "lease.json")))
        self.run_tool("acquire", "c", env={"LEASE_ORB_MACHINE": "envm"})
        self.assertEqual(self.orb_state(machine="envm"), "running")
        self.assertTrue(os.path.isfile(os.path.join(self.lease_root, "orb", "envm", "lease.json")))
        # The flag wins over the env: "dev" is released although the env names envm.
        self.run_tool("release", "b", "--machine", "dev", env={"LEASE_ORB_MACHINE": "envm"})
        self.assertEqual((self.orb_state(machine="dev"), self.orb_state(machine="envm")), ("stopped", "running"))

    def test_orb_stops_only_its_machine(self):
        self.orb_state("running", "other")
        self.run_tool("acquire", "a")
        self.run_tool("release", "a")
        self.assertEqual(self.orb_state(), "stopped")
        self.assertEqual(self.orb_state(machine="other"), "running")
        self.assertEqual(self.engine(), "up")
        self.assertEqual((self.calls("stop", "flt"), self.calls("stop")), (1, 1))
        # The running machine is leased on its own, flt's lease did not touch it.
        self.run_tool("acquire", "x", "--machine", "other")
        self.run_tool("release", "x", "--machine", "other")
        self.assertEqual(self.orb_state(machine="other"), "stopped")
        self.assertEqual((self.calls("stop", "flt"), self.calls("stop", "other")), (1, 1))
        self.assertEqual(self.engine(), "up")
        self.assertFalse(os.path.exists(os.path.join(self.fake, "bare_stop")))

    def test_orb_unknown_machine_exits_2(self):
        r = self.run_tool("acquire", "a", "--machine", "nope")
        self.assertEqual(r.returncode, 2)
        self.assertIn("nope", r.stderr)
        self.assertEqual((self.calls("start"), self.calls("stop")), (0, 0))

    def test_orb_engine_down_start_brings_it_up_and_stop_leaves_it(self):
        with open(os.path.join(self.fake, "engine"), "w") as f:
            f.write("down\n")
        self.assertEqual(self.run_tool("acquire", "a").returncode, 0)
        self.assertEqual((self.engine(), self.orb_state()), ("up", "running"))
        self.run_tool("release", "a")
        self.assertEqual((self.engine(), self.orb_state()), ("up", "stopped"))

    def test_orb_engine_down_typo_keeps_no_claim(self):
        with open(os.path.join(self.fake, "engine"), "w") as f:
            f.write("down\n")
        r = self.run_tool("acquire", "a", "--machine", "flx")
        self.assertEqual(r.returncode, 2)
        self.assertEqual(self.engine(), "up")  # the failed start brought the engine up
        r = self.run_tool("status", "--machine", "flx")
        self.assertEqual((r.returncode, self.calls("stop")), (0, 0))
        self.assertIn("started by lease: no", r.stdout)
        self.assertEqual(self.run_tool("release", "a", "--machine", "flx").returncode, 0)
        self.assertEqual(self.calls("stop"), 0)

    def test_usage(self):
        self.assertEqual(self.run_tool().returncode, 2)
        self.assertEqual(self.run_tool("acquire").returncode, 2)


if __name__ == "__main__":
    unittest.main()
