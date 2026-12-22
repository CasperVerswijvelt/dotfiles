#!/usr/bin/env python3
import json, os, tempfile, unittest
import retro

HERE = os.path.dirname(os.path.abspath(__file__))
SID = "11111111-aaaa-bbbb-cccc-000000000000"


class T(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = retro.summarise(*(lambda a, n: (a, n))(*retro.build([SID], os.path.join(HERE, "fixtures/proj"), [], 300, "retro")), 300)
        cls.by = {a["role"]: a for a in cls.r["agents"]}

    def test_tree(self):
        self.assertEqual(sorted(self.by), ["main", "my-implementer"])
        self.assertTrue(self.by["my-implementer"]["parent"].startswith("main:"))

    def test_tokens_deduped_and_cost(self):
        k = self.by["main"]["tokens"]
        self.assertEqual((k["input"], k["output"], k["cache_read"], k["cache_creation"]), (14, 35, 1000, 50))
        want = (14 * 4 + 35 * 20 + 1000 * 0.2 + 50 * 4 * 1.25) / 1e6
        self.assertAlmostEqual(self.by["main"]["cost_usd"], want, places=6)

    def test_gate_time_commits_and_hook_failure(self):
        s = self.by["my-implementer"]
        self.assertEqual(s["time"]["gate"], 180)  # check 120 + failed commit 30 + commit 30
        self.assertEqual(s["commits"], {"cmds": 2, "failed": 1, "hook_failures": 1})
        self.assertEqual(s["gate"]["just check"], 1)
        self.assertEqual(s["gate"]["retries"], 1)

    def test_main_gap_notification_and_human_turns(self):
        m = self.by["main"]
        self.assertEqual({(g["secs"], g["category"]) for g in m["gaps"]}, {(595, "wait_human"), (592, "wait_notification")})
        self.assertEqual(m["notifications"], 1)
        self.assertEqual([h["secs_to_reply"] for h in m["human_turns"]], [10, 4])
        self.assertEqual(m["human_turns"][0]["reply_words"], 2)
        self.assertEqual(self.r["main_thread"]["notification_turns_relayed"], 1)
        self.assertEqual(m["spawned"]["my-implementer"], 1)

    def test_land_forms_and_notification_replies(self):
        import re
        for c in ("just land", "just --justfile /a/b/justfile --working-directory /a/b land",
                  "just --justfile=/a/justfile land"):
            self.assertEqual(retro.bash_class(c), "land", c)
        self.assertEqual(retro.bash_class("just check-all"), "gate")
        self.assertIsNone(re.search(retro.LAND_RX, "just check"))
        self.assertEqual(self.r["main_thread"]["notification_replies"], 1)

    def test_per_task(self):
        pt = retro.per_task(self.r, "/nonexistent", tasks=2)
        self.assertEqual(pt["tasks"], 2)
        self.assertAlmostEqual(pt["cost_usd"], round(self.r["totals"]["cost"] / 2, 2))
        self.assertEqual(pt["gate_minutes"], round(180 / 60 / 2, 1))
        self.assertEqual(pt["review_rounds"], 1.0)
        self.assertIn("per landed task", retro.render(dict(self.r, per_task=pt)))

    def test_landed_tasks_from_git(self):
        import subprocess
        d = tempfile.mkdtemp()
        g = lambda *a: subprocess.run(["git", "-C", d, "-c", "user.name=t", "-c", "user.email=t@t", *a], check=True, capture_output=True)
        g("init", "-b", "main")
        for m in ("M1 Task 1: a", "M1 Task 1 review fixes: b", "M1 Task 2: c", "docs"):
            g("commit", "--allow-empty", "-m", m)
        self.assertEqual(retro.landed_tasks(d, 100000000, 4102444800), (2, 1))

    def test_render(self):
        self.assertIn("TOTAL", retro.render(self.r))


def _gap_after_asst(next_row):
    """analyse() a tiny subagent transcript: prompt, assistant text, 1h gap, next_row, assistant."""
    def asst(ts, i):
        return {"type": "assistant", "timestamp": ts, "message": {"id": i, "model": "claude-sonnet-5-5", "content": [{"type": "text", "text": "x"}], "usage": {}}}
    rows = [{"type": "user", "timestamp": "2026-10-18T10:00:00.000Z", "message": {"content": "go"}, "isSidechain": True},
            asst("2026-10-18T10:00:05.000Z", "m1")]
    if next_row:
        rows.append(next_row)
    rows.append(asst("2026-10-18T11:00:05.000Z", "m2"))
    with tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False) as f:
        f.write("\n".join(json.dumps(r) for r in rows))
    try:
        return retro.analyse(f.name, "aX", "my-implementer", 300)
    finally:
        os.unlink(f.name)


class Resume(unittest.TestCase):
    def test_coordinator_resume_gap_is_wait(self):
        resume = {"type": "user", "timestamp": "2026-10-18T11:00:00.000Z", "origin": {"kind": "coordinator"}, "isMeta": True, "isSidechain": True,
                  "message": {"content": "The coordinator sent a message while you were working:\ngo on"}}
        a = _gap_after_asst(resume)
        self.assertEqual(a["gaps"][0]["category"], "wait_resume")
        self.assertLess(a["time"]["generation"], 20)

    def test_plain_generation_gap_stays_generation(self):
        a = _gap_after_asst(None)
        self.assertEqual(a["gaps"][0]["category"], "generation")
        self.assertGreater(a["time"]["generation"], 3000)


class Dedupe(unittest.TestCase):
    def test_same_session_in_two_project_dirs_counts_once(self):
        d = tempfile.mkdtemp()
        src = os.path.join(HERE, "fixtures/proj", SID + ".jsonl")
        paths = []
        for name, extra in (("a", ""), ("b", "\n")):  # b is the bigger copy
            os.makedirs(os.path.join(d, name))
            p = os.path.join(d, name, SID + ".jsonl")
            open(p, "w").write(open(src).read() + extra)
            paths.append(p)
        ids, dropped = retro.dedupe(paths)
        self.assertEqual((ids, dropped), ([(SID, os.path.join(d, "b"))], 1))

    def test_gate_forms(self):
        for c in ("just gate", "just check", "/Users/x/dotfiles/claude/tools/heavy-slot flutter test"):
            self.assertEqual(retro.bash_class(c), "gate", c)
        self.assertEqual(retro.bash_class("echo hi"), "other")


if __name__ == "__main__":
    unittest.main()
