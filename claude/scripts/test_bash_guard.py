import json
import os
import subprocess
import sys
import unittest

HOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bash-guard.py")
HOME = os.path.expanduser("~")
UID = os.getuid()
CLAUDE_TMP = f"/private/tmp/claude-{UID}"
PROJECT = f"{HOME}/Developer/my-project"
WT = f"{PROJECT}/.claude/worktrees/agent-1"
TMP = f"{CLAUDE_TMP}/-Users-x-proj/sess-1/scratchpad"

TRIGGER = (
    f"cd {PROJECT}/.claude/worktrees/agent-ae19f4ab3c3cc622f; "
    f"S={CLAUDE_TMP}/x; rm app/shots/*; TAG=before $S/shoot.sh"
)

# Shortened from real commands: the rm lines are in a heredoc that writes a script.
STUB = """S={TMP}
cat > $S/stubtest.sh <<'EOF'
export STUB_SUMS="$t/sums"
case_() {{ echo "== $1"; shift; rm -f "$STUB_SUMS"; env "$@"; }}
touch "$r/dirty"; case_ "dirty"; rm -f "$r/dirty"
EOF
bash $S/stubtest.sh $S"""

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
    (f"rm -rf {WT}/x; ls", "deny"),
    (f"rm -rf {WT}/x > /dev/null", "deny"),
    (f"rm -rf {HOME}/Developer/*/.claude/worktrees/a/x", "deny"),
    (f"rm -rf {HOME}/Developer/p/.claude/worktrees/*/x", "deny"),
    (f"rm -rf {HOME}/Developer/p", None),
    (f"rm -rf {TMP}/x", "allow"),
    (f"rm -rf /tmp/claude-{UID}/-Users-x-proj/sess-1/x", "allow"),
    (f"rm -rf {CLAUDE_TMP}", None),
    (f"rm -rf {CLAUDE_TMP}/*/x", "deny"),
    (f"rm -rf {CLAUDE_TMP}/p/x", None),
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
    (f"rm -rf {CLAUDE_TMP}/./x/y", None),
    (f"rm -rf /private/tmp/claude-{UID + 1}/p/s/x", None),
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
    (f"rm -rf {WT}/x > /dev/null", "deny"),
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
    # safe rm mixed with anything else: deny, so the retry as its own command is allowed
    (f"rm -rf {WT}/target; df -h ~", "deny"),
    (f"W={WT}; rm {WT}/a.rs; git -C $W diff --stat", "deny"),
    (f"rm -f {TMP}/fail.log; ~/tool run 2>&1 | grep -v x", "deny"),
    (f"rm -f {WT}/a 2>/dev/null", "deny"),
    (f"(rm -f {WT}/a)", "deny"),
    (f"echo $(rm {WT}/a)", "deny"),
    (f"rm {WT}/a\\ b", "deny"),
    (f"rm {WT}/a \\\n  {WT}/b", "allow"),
    (f"rm -f {WT}/a  # don't keep it", "allow"),
    (f"rm /opt/x; ls", None),
    (f"sudo rm {WT}/a", None),
    # comments, substitutions and here-strings must not hide or invent an rm
    ("# it's stale\nrm -f \"$X\"\n# that's all", "deny"),
    ("ls # don't\nf() { rm -f \"$STUB_SUMS\"; }", "deny"),
    ("echo ok # rm $X", None),
    ("echo ${#a} $# a#b; rm $X", "deny"),
    ('echo "$(echo "it\'s")"; rm $X; echo \'', "deny"),
    ("grep x <<< word\nrm $X", "deny"),
    ("cat <<\\EOF\nx\nEOF\nrm $X", "deny"),
    ("cat <<EOF\n  EOF\nrm $X\nEOF", None),
    ("echo $((1<<2))\nrm $X", "deny"),
    ("(( n = 1 << 2 ))\nrm $X", "deny"),
    ("x=$(rm $X)", "deny"),
    ('echo "`rm $X`"', "deny"),
    ("echo $'it\\'s'; rm $X", "deny"),
    ("f() { rm -f \"$r/dirty\"; }", "deny"),
    ("if rm $X; then :; fi", "deny"),
    ("A=1 rm $X", "deny"),
    ("\\rm $X", "deny"),
    ("S=$(cd /x && pwd)", None),
    # rm only mentioned
    (STUB.format(TMP=TMP), None),
    ("git commit -m \"$(cat <<'EOF'\nDon't stop on rm \"$X\".\n\nrm -rf $Y (\nEOF\n)\"", None),
    ('git commit -m "guard: deny rm $X; rm ~"', None),
    ("echo 'a; rm $X'", None),
    # unparseable
    ("rm 'x", "deny"),
    ("ls\nrm -f $X 'oops", "deny"),
    ('echo "$(ls"; rmdir /a', "deny"),
    ("git rm 'x", None),
    ("echo 'rm", None),
    ('git commit -m "rm it', None),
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
        d = f"{CLAUDE_TMP}/lnk-test-guard"
        os.makedirs(CLAUDE_TMP, exist_ok=True)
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
        for s in ("not json", "", "{}", json.dumps({"tool_name": "Bash", "tool_input": {"command": "ls 'x"}}),
                  json.dumps({"tool_name": "Bash", "tool_input": {}})):
            self.assertIsNone(run(s), s)


if __name__ == "__main__":
    unittest.main()
