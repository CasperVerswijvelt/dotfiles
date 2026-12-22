import importlib.machinery
import importlib.util
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest

TOOL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "heavy-slot")

# A holder's child: it creates $HELD_MARKER once it runs, so it has its slot. The marker path is in
# the env to keep the logged cmd the same for every holder.
HOLD = ("sh", "-c", 'touch "$HELD_MARKER"; exec sleep "$0"')


def load_tool(name):
    loader = importlib.machinery.SourceFileLoader(name, TOOL)
    spec = importlib.util.spec_from_loader(name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


class HeavySlotTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.env = {k: v for k, v in os.environ.items() if k not in ("HEAVY_SLOT_HELD", "CLAUDECODE", "HEAVY_FAST_SLOTS", "HEAVY_FAST_MAX_S")}
        self.env.update(HEAVY_SLOT_DIR=self.dir.name, HEAVY_SLOTS="2", HEAVY_SLOT_POLL="0.2")
        self.procs = []

    def tearDown(self):
        for p in self.procs:
            if p.poll() is None:
                p.kill()
            p.wait()
        self.dir.cleanup()

    def start(self, *cmd, **env):
        p = subprocess.Popen([sys.executable, TOOL, *cmd], env={**self.env, **env},
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.procs.append(p)
        return p

    def hold(self, secs="30"):
        """Start a holder and return once its child runs."""
        marker = os.path.join(self.dir.name, f"held-{len(self.procs)}")
        p = self.start(*HOLD, secs, HELD_MARKER=marker)
        deadline = time.monotonic() + 20
        while not os.path.exists(marker):
            if p.poll() is not None:
                self.fail(f"holder exited {p.returncode} before its child started: {p.stderr.read()}")
            if time.monotonic() > deadline:
                self.fail("holder's child did not start within 20 s")
            time.sleep(0.05)
        return p

    def run_tool(self, *cmd, **env):
        return subprocess.run([sys.executable, TOOL, *cmd], env={**self.env, **env},
                              capture_output=True, text=True, timeout=20)

    def test_third_waits_then_starts(self):
        a = self.hold("3")
        self.hold()
        c = self.start("echo", "ran", HEAVY_SLOT_WAIT="10")
        out, err = c.communicate(timeout=15)
        self.assertEqual(c.returncode, 0)
        self.assertIn("ran", out)
        self.assertEqual(err.count("waiting for a test slot"), 1)
        a.wait()

    def test_gives_up_with_75(self):
        self.hold()
        self.hold()
        r = self.run_tool("echo", "x", HEAVY_SLOT_WAIT="1")
        self.assertEqual(r.returncode, 75)
        self.assertIn("machine busy, run again", r.stderr)
        self.assertNotIn("x", r.stdout)

    def test_killed_holder_frees_slot(self):
        a = self.hold()
        self.hold()
        a.send_signal(signal.SIGKILL)
        a.wait()
        # the orphaned child still runs but holds no lock fd
        r = self.run_tool("echo", "ok", HEAVY_SLOT_WAIT="5")
        self.assertEqual(r.returncode, 0)
        self.assertIn("ok", r.stdout)

    def test_nested_runs_directly(self):
        self.hold()
        self.hold()
        r = self.run_tool("echo", "nested", HEAVY_SLOT_HELD="1", HEAVY_SLOT_WAIT="1")
        self.assertEqual(r.returncode, 0)
        self.assertIn("nested", r.stdout)

    def test_child_gets_held_env(self):
        r = self.run_tool("sh", "-c", "echo $HEAVY_SLOT_HELD")
        self.assertEqual(r.stdout.strip(), "1")

    def test_exit_code_passes_through(self):
        self.assertEqual(self.run_tool("sh", "-c", "exit 3").returncode, 3)

    def test_child_killed_by_signal_gives_128_plus_n(self):
        self.assertEqual(self.run_tool("sh", "-c", "kill -9 $$").returncode, 137)

    def test_sigterm_forwarded_to_child(self):
        p = self.start("sleep", "30")
        time.sleep(0.5)
        p.send_signal(signal.SIGTERM)
        p.communicate(timeout=10)
        self.assertEqual(p.returncode, 143)

    def test_signal_while_waiting_never_starts_child(self):
        self.hold()
        self.hold()
        marker = os.path.join(self.dir.name, "started")
        c = self.start("touch", marker, HEAVY_SLOT_WAIT="20")
        time.sleep(0.7)
        c.send_signal(signal.SIGTERM)
        c.communicate(timeout=10)
        self.assertEqual(c.returncode, 143)
        self.assertFalse(os.path.exists(marker))

    def test_waiters_get_slots_in_ticket_order(self):
        log = os.path.join(self.dir.name, "log")
        self.hold("1.5")
        ws = []
        for name in ("w1", "w2", "w3"):
            ws.append(self.start("sh", "-c", f"echo {name} >> {log}; sleep 0.2",
                                 HEAVY_SLOTS="1", HEAVY_SLOT_WAIT="20", HEAVY_SLOT_MIN_FREE_PCT="0"))
            time.sleep(0.4)
        for w in ws:
            w.communicate(timeout=20)
        with open(log) as f:
            self.assertEqual(f.read().split(), ["w1", "w2", "w3"])

    def test_dead_waiter_ticket_is_skipped(self):
        dead = subprocess.Popen(["true"])
        dead.wait()
        q = os.path.join(self.dir.name, "queue")
        os.makedirs(q)
        with open(os.path.join(self.dir.name, "counter"), "w") as f:
            f.write("5")
        open(os.path.join(q, f"{3:010d}.{dead.pid}"), "w").close()
        r = self.run_tool("echo", "ok", HEAVY_SLOT_WAIT="5")
        self.assertEqual(r.returncode, 0)
        self.assertIn("ok", r.stdout)
        self.assertEqual(os.listdir(q), [])

    def test_live_earlier_ticket_blocks_until_timeout(self):
        q = os.path.join(self.dir.name, "queue")
        os.makedirs(q)
        with open(os.path.join(self.dir.name, "counter"), "w") as f:
            f.write("5")
        open(os.path.join(q, f"{3:010d}.{os.getppid()}"), "w").close()
        r = self.run_tool("echo", "x", HEAVY_SLOT_WAIT="1")
        self.assertEqual(r.returncode, 75)

    def rows(self):
        with open(os.path.join(self.dir.name, "runs.tsv")) as f:
            return [line.rstrip("\n").split("\t") for line in f]

    def test_run_logs_header_and_row(self):
        self.run_tool("sh", "-c", "exit 3")
        header, row = self.rows()
        self.assertEqual(header[:5], ["start", "wait_s", "run_s", "exit", "slots"])
        self.assertEqual(len(row), len(header))
        self.assertEqual(row[3], "3")
        float(row[2])

    def test_second_run_appends_without_second_header(self):
        self.run_tool("true")
        self.run_tool("true")
        rows = self.rows()
        self.assertEqual([r[0] for r in rows].count("start"), 1)
        self.assertEqual(len(rows), 3)

    def test_unwritable_log_dir_keeps_exit_code(self):
        os.mkdir(os.path.join(self.dir.name, "runs.tsv"))
        self.assertEqual(self.run_tool("sh", "-c", "exit 3").returncode, 3)

    def test_non_utf8_arg_keeps_exit_code_and_logs_row(self):
        r = subprocess.run([sys.executable, TOOL, "sh", "-c", "exit 0", b"a\xffb"], env=self.env,
                           capture_output=True, timeout=20)
        self.assertEqual(r.returncode, 0)
        self.assertEqual(len(self.rows()), 2)

    def history(self, cmd, *runs):
        """Append one runs.tsv row per (run_s, exit) pair."""
        with open(os.path.join(self.dir.name, "runs.tsv"), "a") as f:
            for run_s, rc in runs:
                f.write("\t".join(["2026-01-01T00:00:00+00:00", "0.0", run_s, rc, "2", "host", "repo", cmd]) + "\n")

    def short(self, cmd):
        self.history(cmd, ("1.0", "0"), ("2.0", "0"), ("3.0", "0"))

    def hold_normal(self):
        self.hold()
        self.hold()

    def test_short_command_runs_while_normal_slots_are_held(self):
        self.short("echo quick")
        self.hold_normal()
        r = self.run_tool("echo", "quick", HEAVY_SLOT_WAIT="2")
        self.assertEqual(r.returncode, 0)
        self.assertIn("quick", r.stdout)
        self.assertEqual(self.run_tool("echo", "unknown", HEAVY_SLOT_WAIT="0.5").returncode, 75)

    def test_slow_or_only_failed_history_is_not_short(self):
        self.short("echo slow")
        self.history("echo slow", ("61.0", "0"))
        self.history("echo failed", ("1.0", "1"), ("1.0", "1"), ("1.0", "1"))
        self.hold_normal()
        for name in ("slow", "failed"):
            with self.subTest(name):
                self.assertEqual(self.run_tool("echo", name, HEAVY_SLOT_WAIT="0.5").returncode, 75)

    def test_history_from_another_worktree_counts(self):
        self.short("echo /r/.claude/worktrees/old-one/x")
        self.hold_normal()
        r = self.run_tool("echo", "/r/.claude/worktrees/new-one/x", HEAVY_SLOT_WAIT="2")
        self.assertEqual(r.returncode, 0)

    def test_command_of_200_characters_is_never_short(self):
        arg = "x" * 195
        self.short("echo " + arg)
        self.hold_normal()
        self.assertEqual(self.run_tool("echo", arg, HEAVY_SLOT_WAIT="0.5").returncode, 75)

    def test_short_takes_normal_slot_only_when_normal_queue_is_empty(self):
        self.short(" ".join((*HOLD, "30")))
        self.short("echo quick")
        self.hold()  # short, so it holds the only fast slot
        q = os.path.join(self.dir.name, "queue")
        os.makedirs(q, exist_ok=True)
        waiter = os.path.join(q, f"{0:010d}.{os.getpid()}")
        open(waiter, "w").close()
        self.assertEqual(self.run_tool("echo", "quick", HEAVY_SLOT_WAIT="0.5").returncode, 75)
        os.unlink(waiter)
        self.assertEqual(self.run_tool("echo", "quick", HEAVY_SLOT_WAIT="2").returncode, 0)

    def test_zero_fast_slots_disables_the_lane(self):
        self.short("echo quick")
        self.hold_normal()
        r = self.run_tool("echo", "quick", HEAVY_SLOT_WAIT="0.5", HEAVY_FAST_SLOTS="0")
        self.assertEqual(r.returncode, 75)


class DetachedTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.work = tempfile.TemporaryDirectory()
        self.env = {k: v for k, v in os.environ.items() if k != "HEAVY_SLOT_HELD"}
        self.env.update(CLAUDECODE="1", HEAVY_SLOT_DIR=self.dir.name, HEAVY_SLOTS="2",
                        HEAVY_SLOT_POLL="0.2", HEAVY_SLOT_ATTACH="2")

    def tearDown(self):
        for d in self.jobs():
            pid = self.read(d, "pid")
            if pid and not os.path.exists(os.path.join(d, "exit")):
                try:
                    os.killpg(int(pid), signal.SIGKILL)
                except OSError:
                    pass
        self.dir.cleanup()
        self.work.cleanup()

    def tool(self, *cmd, **env):
        t = time.monotonic()
        r = subprocess.run([sys.executable, TOOL, *cmd], env={**self.env, **env}, cwd=self.work.name,
                           capture_output=True, text=True, timeout=30)
        r.elapsed = time.monotonic() - t
        return r

    def jobs(self):
        root = os.path.join(self.dir.name, "jobs")
        return [os.path.join(root, n) for n in os.listdir(root)] if os.path.isdir(root) else []

    def read(self, d, name):
        try:
            with open(os.path.join(d, name)) as f:
                return f.read().strip()
        except OSError:
            return ""

    def git(self, *args):
        subprocess.run(["git", *args], cwd=self.work.name, check=True, capture_output=True,
                       env={**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
                            "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"})

    def test_short_run_returns_exit_code_and_output(self):
        r = self.tool("sh", "-c", "echo out; echo err >&2; exit 3")
        self.assertEqual(r.returncode, 3)
        self.assertIn("out", r.stdout)
        self.assertIn("err", r.stdout)
        self.assertEqual(self.jobs(), [])

    def test_foreground_without_claudecode(self):
        env = {k: v for k, v in self.env.items() if k != "CLAUDECODE"}
        r = subprocess.run([sys.executable, TOOL, "echo", "fg"], env=env, cwd=self.work.name,
                           capture_output=True, text=True, timeout=20)
        self.assertEqual(r.returncode, 0)
        self.assertIn("fg", r.stdout)
        self.assertFalse(os.path.exists(os.path.join(self.dir.name, "jobs")))

    def test_long_run_gives_75_then_rerun_attaches_with_new_output_only(self):
        cmd = ("sh", "-c", "echo first; sleep 3; echo second")
        r1 = self.tool(*cmd, HEAVY_SLOT_ATTACH="1")
        self.assertEqual(r1.returncode, 75)
        self.assertIn("first", r1.stdout)
        self.assertIn("run the same command again", r1.stderr)
        r2 = self.tool(*cmd, HEAVY_SLOT_ATTACH="10")
        self.assertEqual(r2.returncode, 0)
        self.assertIn("second", r2.stdout)
        self.assertNotIn("first", r2.stdout)
        self.assertEqual(self.jobs(), [])

    def test_attach_deadline_not_overshot(self):
        r = self.tool("sleep", "10", HEAVY_SLOT_ATTACH="1.3")
        self.assertEqual(r.returncode, 75)
        self.assertLess(r.elapsed, 1.3 + 1.5)

    def test_code_change_cancels_old_job_and_starts_new(self):
        self.git("init", "-q")
        with open(os.path.join(self.work.name, "f"), "w") as f:
            f.write("1")
        self.git("add", "f")
        self.git("commit", "-q", "-m", "one")
        cmd = ("sh", "-c", "sleep 20")
        self.assertEqual(self.tool(*cmd, HEAVY_SLOT_ATTACH="1").returncode, 75)
        (old,) = self.jobs()
        old_pid = int(self.read(old, "pid"))
        with open(os.path.join(self.work.name, "f"), "w") as f:
            f.write("2")
        r = self.tool(*cmd, HEAVY_SLOT_ATTACH="1")
        self.assertEqual(r.returncode, 75)
        self.assertIn("code changed since the running job started (f), restarting", r.stderr)
        (new,) = self.jobs()
        self.assertNotEqual(old, new)
        time.sleep(0.5)
        self.assertFalse(self.pid_running(old_pid))

    def pid_running(self, pid):
        try:
            os.kill(pid, 0)
        except OSError:
            return False
        out = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True).stdout
        return bool(out.strip()) and not out.strip().startswith("Z")

    def test_dead_job_is_restarted(self):
        cmd = ("sh", "-c", "sleep 20")
        self.assertEqual(self.tool(*cmd, HEAVY_SLOT_ATTACH="1").returncode, 75)
        (d,) = self.jobs()
        os.killpg(int(self.read(d, "pid")), signal.SIGKILL)
        time.sleep(0.5)
        r = self.tool(*cmd, HEAVY_SLOT_ATTACH="1")
        self.assertEqual(r.returncode, 75)
        self.assertIn("previous job died", r.stderr)
        (d2,) = self.jobs()
        self.assertTrue(self.pid_running(int(self.read(d2, "pid"))))

    def test_cancel_kills_job_and_removes_dir(self):
        cmd = ("sh", "-c", "sleep 20")
        self.assertEqual(self.tool(*cmd, HEAVY_SLOT_ATTACH="1").returncode, 75)
        (d,) = self.jobs()
        pid = int(self.read(d, "pid"))
        self.assertEqual(self.tool("--cancel", *cmd).returncode, 0)
        self.assertEqual(self.jobs(), [])
        time.sleep(0.5)
        self.assertFalse(self.pid_running(pid))
        self.assertEqual(self.tool("--cancel", *cmd).returncode, 1)

    def test_job_queue_timeout_writes_75_machine_busy(self):
        holders = [subprocess.Popen([sys.executable, TOOL, "sleep", "10"],
                                    env={k: v for k, v in self.env.items() if k != "CLAUDECODE"},
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) for _ in range(2)]
        self.addCleanup(lambda: [(h.kill(), h.wait()) for h in holders])
        time.sleep(0.5)
        r = self.tool("echo", "x", HEAVY_SLOT_JOB_WAIT="0.5", HEAVY_SLOT_ATTACH="5")
        self.assertEqual(r.returncode, 75)
        self.assertIn("machine busy", r.stdout)

    def init_repo(self):
        self.git("init", "-q")
        with open(os.path.join(self.work.name, "f"), "w") as f:
            f.write("1")
        self.git("add", "f")
        self.git("commit", "-q", "-m", "one")

    def runs(self):
        with open(os.path.join(self.dir.name, "runs.tsv")) as f:
            return len(f.readlines()) - 1

    def test_job_writing_untracked_file_is_attached_not_cancelled(self):
        self.init_repo()
        cmd = ("sh", "-c", "echo a > new.txt; sleep 3; echo done")
        self.assertEqual(self.tool(*cmd, HEAVY_SLOT_ATTACH="1").returncode, 75)
        r = self.tool(*cmd, HEAVY_SLOT_ATTACH="10")
        self.assertEqual(r.returncode, 0)
        self.assertIn("done", r.stdout)
        self.assertNotIn("code changed", r.stderr)
        self.assertEqual(self.runs(), 1)

    def test_git_failure_attaches_to_live_job(self):
        self.init_repo()
        cmd = ("sh", "-c", "sleep 20")
        self.assertEqual(self.tool(*cmd, HEAVY_SLOT_ATTACH="1").returncode, 75)
        (old,) = self.jobs()
        bin_dir = os.path.join(self.work.name, "..", "fakebin-" + os.path.basename(self.work.name))
        os.makedirs(bin_dir)
        self.addCleanup(shutil.rmtree, bin_dir, True)
        real = shutil.which("git")
        with open(os.path.join(bin_dir, "git"), "w") as f:
            f.write(f'#!/bin/sh\ncase "$1" in diff) exit 1;; esac\nexec {real} "$@"\n')
        os.chmod(os.path.join(bin_dir, "git"), 0o755)
        with open(os.path.join(self.work.name, "f"), "w") as f:
            f.write("changed")
        r = self.tool(*cmd, HEAVY_SLOT_ATTACH="1", PATH=bin_dir + os.pathsep + os.environ["PATH"])
        self.assertEqual(r.returncode, 75)
        self.assertEqual(self.jobs(), [old])
        self.assertNotIn("code changed", r.stderr)

    def test_concurrent_starters_make_one_job(self):
        cmd = [sys.executable, TOOL, "sh", "-c", "sleep 1; echo hi"]
        ps = [subprocess.Popen(cmd, env={**self.env, "HEAVY_SLOT_ATTACH": "15"}, cwd=self.work.name,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) for _ in range(2)]
        res = [(p.communicate(timeout=30), p.returncode) for p in ps]
        codes = sorted(rc for _, rc in res)
        self.assertEqual(codes[0], 0)
        self.assertIn(codes[1], (0, 1))
        self.assertEqual(self.runs(), 1)

    def test_attach_to_removed_job_reports_instead_of_crashing(self):
        r = subprocess.run([sys.executable, "-c",
                            "import importlib.machinery as m, importlib.util as u, sys;"
                            f"l = m.SourceFileLoader('hs', {TOOL!r}); mod = u.module_from_spec(u.spec_from_loader('hs', l));"
                            "l.exec_module(mod);"
                            "sys.exit(mod.safe_attach(sys.argv[1]))", os.path.join(self.dir.name, "gone")],
                           env=self.env, capture_output=True, text=True, timeout=20)
        self.assertEqual(r.returncode, 1)
        self.assertIn("another caller took its result", r.stderr)

    def test_old_finished_job_dir_is_removed(self):
        d = os.path.join(self.dir.name, "jobs", "stale")
        os.makedirs(d)
        done = os.path.join(d, "exit")
        with open(done, "w") as f:
            f.write("0")
        old = time.time() - 25 * 3600
        os.utime(done, (old, old))
        self.tool("true")
        self.assertFalse(os.path.exists(d))


class MemoryCheckTest(unittest.TestCase):
    def test_low_memory_holds_waiter_until_ok(self):
        with tempfile.TemporaryDirectory() as d:
            os.environ["HEAVY_SLOT_DIR"] = d
            mod = load_tool("heavy_slot_mod")
            level = {"pct": 3}
            mod.free_pct = lambda: level["pct"]
            mod.MIN_FREE_PCT = 10
            got = []
            t = threading.Thread(target=lambda: got.append(mod.acquire(10, 0.05)))
            t.start()
            time.sleep(0.5)
            self.assertEqual(got, [])
            level["pct"] = 50
            t.join(5)
            self.assertEqual(len(got), 1)
            self.assertIsNotNone(got[0])
            os.close(got[0])

    def test_failed_probe_counts_as_ok(self):
        with tempfile.TemporaryDirectory() as d:
            os.environ["HEAVY_SLOT_DIR"] = d
            mod = load_tool("heavy_slot_mod2")
            mod.free_pct = lambda: None
            self.assertTrue(mod.memory_ok())


class ProvenShortTest(unittest.TestCase):
    def setUp(self):
        self.mod = load_tool("heavy_slot_unit")
        self.mod.FAST_MAX_S = 60.0

    def rows(self, cmd, *secs):
        return ["\t".join(["2026-01-01T00:00:00+00:00", "0.0", s, "0", "2", "host", "repo", cmd]) for s in secs]

    def test_needs_3_successes(self):
        self.assertFalse(self.mod.proven_short("c", self.rows("c", "1.0", "1.0")))
        self.assertTrue(self.mod.proven_short("c", self.rows("c", "1.0", "1.0", "1.0")))

    def test_only_the_last_5_successes_count(self):
        self.assertFalse(self.mod.proven_short("c", self.rows("c", "61.0", *["1.0"] * 4)))
        self.assertTrue(self.mod.proven_short("c", self.rows("c", "61.0", *["1.0"] * 5)))

    def test_cmd_of_200_characters_is_not_short_even_with_matching_rows(self):
        # A long worktree name: the cmd reaches the limit while the rows it matches stay below it.
        stem = "c .claude/worktrees/"
        rows = self.rows(stem + "a", "1.0", "1.0", "1.0")
        self.assertTrue(self.mod.proven_short(stem.ljust(199, "n"), rows))
        self.assertFalse(self.mod.proven_short(stem.ljust(200, "n"), rows))

    def test_dead_pid_ticket_is_not_waiting(self):
        dead = subprocess.Popen(["true"])
        dead.wait()
        with tempfile.TemporaryDirectory() as d:
            self.mod.LOCK_DIR = d
            q = os.path.join(d, "queue")
            os.makedirs(q)
            open(os.path.join(q, f"{1:010d}.{dead.pid}"), "w").close()
            self.assertFalse(self.mod.normal_waiting())
            open(os.path.join(q, f"{2:010d}.{os.getpid()}"), "w").close()
            self.assertTrue(self.mod.normal_waiting())


class DefaultSlotsTest(unittest.TestCase):
    def load(self, values, env=None):
        sys.path.insert(0, os.path.dirname(TOOL))
        import resources
        self.addCleanup(sys.path.remove, os.path.dirname(TOOL))
        real = resources.sysctl
        self.addCleanup(setattr, resources, "sysctl", real)
        resources.sysctl = lambda name: values.get(name)
        old = os.environ.pop("HEAVY_SLOTS", None)
        if env:
            os.environ["HEAVY_SLOTS"] = env
        self.addCleanup(os.environ.pop, "HEAVY_SLOTS", None)
        if old is not None:
            self.addCleanup(os.environ.__setitem__, "HEAVY_SLOTS", old)
        fast = os.environ.pop("HEAVY_FAST_SLOTS", None)
        if fast is not None:
            self.addCleanup(os.environ.__setitem__, "HEAVY_FAST_SLOTS", fast)
        self.mod = load_tool("heavy_slot_default")
        return self.mod.SLOTS

    def test_24gb_4_perf_cores_gives_2(self):
        self.assertEqual(self.load({"hw.memsize": 24 * 2**30, "hw.nperflevels": 2, "hw.perflevel0.name": "Performance",
                                    "hw.perflevel0.physicalcpu": 4, "hw.perflevel1.name": "Efficiency",
                                    "hw.perflevel1.physicalcpu": 4}), 2)

    def test_48gb_m5_pro_super_and_performance_levels_give_4(self):
        self.assertEqual(self.load({
            "hw.memsize": 48 * 2**30, "hw.nperflevels": 3,
            "hw.perflevel0.name": "Super", "hw.perflevel0.physicalcpu": 6,
            "hw.perflevel1.name": "Performance", "hw.perflevel1.physicalcpu": 6,
            "hw.perflevel2.name": "Efficiency", "hw.perflevel2.physicalcpu": 4}), 4)

    def test_48gb_18_perf_cores_gives_6_and_2_fast(self):
        self.assertEqual(self.load({
            "hw.memsize": 48 * 2**30, "hw.nperflevels": 2,
            "hw.perflevel0.name": "Super", "hw.perflevel0.physicalcpu": 6,
            "hw.perflevel1.name": "Performance", "hw.perflevel1.physicalcpu": 12}), 6)
        self.assertEqual(self.mod.FAST_SLOTS, 2)

    def test_perf_cores_skips_efficiency_level(self):
        import resources
        self.load({"hw.nperflevels": 2, "hw.perflevel0.name": "Performance", "hw.perflevel0.physicalcpu": 6,
                   "hw.perflevel1.name": "Efficiency", "hw.perflevel1.physicalcpu": 4})
        self.assertEqual(resources.perf_cores(), 6)

    def test_sysctl_failure_gives_2(self):
        self.assertEqual(self.load({}), 2)

    def test_env_override_wins(self):
        self.assertEqual(self.load({"hw.memsize": 48 * 2**30, "hw.physicalcpu": 12}, env="7"), 7)


if __name__ == "__main__":
    unittest.main()
