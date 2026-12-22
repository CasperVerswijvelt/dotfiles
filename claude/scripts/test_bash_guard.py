import json
import os
import subprocess
import sys
import unittest

HOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bash-guard.py")
HOME = os.path.expanduser("~")
PROJECT = f"{HOME}/Developer/my-project"
WT = f"{PROJECT}/.claude/worktrees/agent-1"
TMP = "/private/tmp/claude-501/-Users-x-proj/sess-1/scratchpad"

TRIGGER = (
    f"cd {PROJECT}/.claude/worktrees/agent-ae19f4ab3c3cc622f; "
    "S=/private/tmp/claude-501/x; rm app/shots/*; TAG=before $S/shoot.sh"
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
    (f"rm -rf {WT}/app/shots/*.png", "allow"),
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
    (f"rm -rf {WT}/x $HOME", "deny"),
    (f"rm -rf {WT}/$X", "deny"),
    (f"rm -rf {WT}/$(pwd)", "deny"),
    (f"rm -rf {WT}/x; ls", None),
    (f"rm -rf {WT}/x > /dev/null", None),
    (f"rm -rf {HOME}/Developer/*/.claude/worktrees/a/x", "deny"),
    (f"rm -rf {HOME}/Developer/p/.claude/worktrees/*/x", "deny"),
    (f"rm -rf {HOME}/Developer/p", None),
    (f"rm -rf {TMP}/x", "allow"),
    ("rm -rf /tmp/claude-501/-Users-x-proj/sess-1/x", "allow"),
    ("rm -rf /private/tmp/claude-501", None),
    ("rm -rf /private/tmp/claude-501/*/x", "deny"),
    ("rm -rf /private/tmp/claude-501/p/x", None),
    ("rm -rf /private/tmp/other/a/b", None),
    ("rm -rf /", None),
    ("rm -rf ~/x", "deny"),
    ("rm -rf $S/x", "deny"),
    ("rm ../x", "deny"),
    ("rm app/x", "deny"),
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
    # deny kinds: a variables and expansions, b relative or glob in a folder, c cwd or parent, d mounts
    ("rm -rf \"$D/$1\"", "deny"),
    ("rm -f `pwd`/x", "deny"),
    ("rm -rf \"${TMPDIR}x\"", "deny"),
    ("ls && rm -f $M/check/*.png", "deny"),
    ("rm -f '$X'", "deny"),  # single-quoted $ is literal: relative, so kind b
    (f"rm -f '{WT}/a$b'", "allow"),
    ("rm shots/*", "deny"),
    ("rm /a/*/b", "deny"),
    ("rmdir /a/b", None),
    ("rm /mnt/disk/x", "deny"),
    ("rm -rf /Volumes/Backup/x", "deny"),
    ("rm /media/usb/x", "deny"),
    ("git rm foo", None),
    ("echo rm $X", None),
    ("git rm $X && echo rm ~", None),
    (f"rm -rf {WT}/x > /dev/null", None),
    ("cat <<'EOF'\nimport os\nrm -rf $X\nEOF", None),
    ("python3 - <<EOF\nos.system('rm -rf $HOME')\nEOF\nrm -rf $Y", "deny"),
    (f"for f in {WT}/a {WT}/b; do rm \"$f\"; done", "deny"),
    (f"for f in a b; do rm {WT}/$f; done", "deny"),
    ("if true; then rm -rf $X; fi", "deny"),
    ("(rm -rf $X)", "deny"),
    ("{ rm -rf $X; }", "deny"),
    ("sudo rm -rf $X", "deny"),
    ("/bin/rm -rf $X", "deny"),
    ("nohup rm -rf $X", "deny"),
    ("env FOO=1 rm $X", "deny"),
    ("command rm $X", "deny"),
    ("time rm $X", "deny"),
    ("xargs rm $X", None),
    ("find . -exec rm $X", None),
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

    def test_other_users_home_passes(self):
        other = os.path.join(os.path.dirname(HOME), "another-user")
        cmd = f"rm -rf {other}/Developer/my-project/.claude/worktrees/agent-1/x"
        self.assertIsNone(run(json.dumps({"tool_name": "Bash", "tool_input": {"command": cmd}})))

    def test_cwd_and_parent(self):
        def go(cmd, cwd):
            out = run(json.dumps({"tool_name": "Bash", "cwd": cwd, "tool_input": {"command": cmd}}))
            return out["hookSpecificOutput"] if out else None
        for cmd in (f"rm {WT}/.restored && rmdir {WT}", f"rmdir {WT}/", f"rm -rf {WT}/..", "rm -rf .", "rmdir /"):
            out = go(cmd, WT)
            self.assertEqual(out["permissionDecision"], "deny", cmd)
            self.assertIn("working directory", out["permissionDecisionReason"], cmd)
        out = go(f"rm -rf {WT}/x", WT)
        self.assertEqual(out["permissionDecision"], "allow")
        out = go(f"rm -rf '{WT}/*'", WT + "/sub")  # quoted literal *: not the cwd
        self.assertNotIn("working directory", (out or {}).get("permissionDecisionReason", ""))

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
