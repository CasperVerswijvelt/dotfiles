import json
import os
import subprocess
import sys
import unittest

HOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bash-guard.py")
WT = "/Users/casperverswijvelt/Developer/grand-theft-basalte/.claude/worktrees/agent-1"
TMP = "/private/tmp/claude-501/-Users-x-proj/sess-1/scratchpad"

TRIGGER = (
    "cd /Users/casperverswijvelt/Developer/grand-theft-basalte/.claude/worktrees/agent-ae19f4ab3c3cc622f; "
    "S=/private/tmp/claude-501/x; rm game/shots/*; TAG=before $S/shoot.sh"
)

# (command, expected) where expected is "deny", "allow" or None (pass through)
CASES = [
    (TRIGGER, "deny"),
    ("cd /x && make", "deny"),
    ("cd /x; ls", "deny"),
    ("cd /x || ls", "deny"),
    ("cd /x | cat", "deny"),
    ("cd /x\nls", "deny"),
    ("pushd /x && ls", "deny"),
    ("cd /x", None),
    ("make && cd /x", None),
    (f"rm -rf {WT}/game/shots/*.png", "allow"),
    (f"rm -f '{WT}/a b/c'", "allow"),
    (f"rm {WT}/a {WT}/b", "allow"),
    (f"rm -rf {WT}/a && rm {WT}/b", "allow"),
    (f"rm -rf {WT}", None),
    (f"rm -rf {WT}/", None),
    (f"rm -rf {WT}/.git", None),
    (f"rm -rf {WT}/n/[.]git", None),
    (f"rm -rf {WT}/n/[.]g*", None),
    (f"rm -rf {WT}/n/[.]*", None),
    (f"rm -rf {WT}/n/.GIT", None),
    (f"rm -rf {WT}/n/x/.Git", None),
    (f"rm -rf {WT}/../x", None),
    (f"rm -rf {WT}/x $HOME", None),
    (f"rm -rf {WT}/$X", None),
    (f"rm -rf {WT}/$(pwd)", None),
    (f"rm -rf {WT}/x; ls", None),
    (f"rm -rf {WT}/x > /dev/null", None),
    ("rm -rf /Users/casperverswijvelt/Developer/*/.claude/worktrees/a/x", None),
    ("rm -rf /Users/casperverswijvelt/Developer/p/.claude/worktrees/*/x", None),
    ("rm -rf /Users/casperverswijvelt/Developer/p", None),
    (f"rm -rf {TMP}/x", "allow"),
    ("rm -rf /tmp/claude-501/-Users-x-proj/sess-1/x", "allow"),
    ("rm -rf /private/tmp/claude-501", None),
    ("rm -rf /private/tmp/claude-501/*/x", None),
    ("rm -rf /private/tmp/claude-501/p/x", None),
    ("rm -rf /private/tmp/other/a/b", None),
    ("rm -rf /", None),
    ("rm -rf ~/x", None),
    ("rm -rf $S/x", None),
    ("rm ../x", None),
    ("rm game/x", None),
    ("rm --no-preserve-root -rf " + WT + "/x", None),
    (f"rm -rf {WT}/n//", None),
    (f"rm -rf {WT}/n/.", None),
    (f"rm -rf {WT}/n/./", None),
    (f"rm -rf {WT}/./n", None),
    (f"rm -rf {WT}/n/", None),
    ("rm -rf /private/tmp/claude-501/./x/y", None),
    (f"rm -rf {WT}/n/.g*", None),
    (f"rm -rf {WT}/n/.[!.]*", None),
    (f"rm -rf {WT}/n/.*", None),
    ("git status", None),
    ("ls " + WT, None),
]


def run(stdin):
    p = subprocess.run([sys.executable, HOOK], input=stdin, capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout) if p.stdout.strip() else None


class BashGuardTest(unittest.TestCase):
    def test_table(self):
        for cmd, want in CASES:
            out = run(json.dumps({"tool_name": "Bash", "tool_input": {"command": cmd}}))
            got = out["hookSpecificOutput"]["permissionDecision"] if out else None
            self.assertEqual(got, want, cmd)
            if out:
                self.assertTrue(out["hookSpecificOutput"]["permissionDecisionReason"])

    def test_symlink_escape_passes(self):
        d = "/private/tmp/claude-501/lnk-test-guard"
        os.makedirs("/private/tmp/claude-501", exist_ok=True)
        if os.path.lexists(d):
            os.remove(d)
        os.symlink("/Users", d)
        try:
            cmd = f"rm -rf {d}/a/b"
            self.assertIsNone(run(json.dumps({"tool_name": "Bash", "tool_input": {"command": cmd}})))
        finally:
            os.remove(d)

    def test_deny_reason(self):
        out = run(json.dumps({"tool_name": "Bash", "tool_input": {"command": "cd /x && make"}}))
        self.assertIn("without cd", out["hookSpecificOutput"]["permissionDecisionReason"])

    def test_other_tool_passes(self):
        self.assertIsNone(run(json.dumps({"tool_name": "Read", "tool_input": {"command": "cd /x && ls"}})))

    def test_malformed_passes(self):
        for s in ("not json", "", "{}", json.dumps({"tool_name": "Bash", "tool_input": {"command": "rm 'x"}}),
                  json.dumps({"tool_name": "Bash", "tool_input": {}})):
            self.assertIsNone(run(s), s)


if __name__ == "__main__":
    unittest.main()
