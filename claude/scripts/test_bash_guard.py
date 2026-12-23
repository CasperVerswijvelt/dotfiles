import importlib.util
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
    ("rm -rf /", "deny"),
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
    ("xargs rm $X", "deny"),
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
    # inner scripts of a local shell
    ("bash -c 'rm -rf $X/*'", "deny"),
    ('bash -c "rm -rf $X"', "deny"),
    ("sh -c 'rm -rf $X'", "deny"),
    ("zsh -lc 'rm -rf $X'", "deny"),
    ("dash -euc 'rm -rf $X'", "deny"),
    ("bash -o pipefail -c 'rm -rf $X'", "deny"),
    ("/bin/bash -c 'rm -rf $X'", "deny"),
    ('bash -c "rm -rf \\"\\$X\\""', "deny"),
    ('bash -c "rm -rf $(pwd)/x"', "deny"),
    ("if true; then sudo bash -c 'rm $X'; fi", "deny"),
    ('eval "rm -rf $X"', "deny"),
    ('trap "rm -rf $X" EXIT', "deny"),
    ("trap 'rm -rf $X' EXIT", "deny"),
    ("bash -c 'rm -rf build'", "deny"),
    ("bash -c 'bash -c \"rm $X\"'", "deny"),
    ("eval eval eval eval eval rm /a/b", "deny"),
    ("""bash -c 'rm "$X'""", "deny"),
    ("bash -c 'ls'", None),
    ("bash -c 'rm -rf /opt/a/b'", None),
    ("bash build.sh -c 'rm $X'", None),
    ("trap - EXIT", None),
    # command position
    ("f(){ rm -rf $X; }", "deny"),
    ("f () { rm -rf $X; }", "deny"),
    ("case a in a) rm -rf $X;; esac", "deny"),
    ("case a in\n  a)\n    rm -rf $X\n    ;;\n  *) rm $Y ;;\nesac", "deny"),
    ("diff <(rm $X) a", "deny"),
    ("diff <(ls a) <(ls b)", None),
    # wrappers
    ("timeout 5 rm -rf $X", "deny"),
    ("timeout -k 5 -s KILL 10 rm -rf $X", "deny"),
    ("nice rm -rf $X", "deny"),
    ("nice -n 5 rm -rf $X", "deny"),
    ("timeout 5 bash -c 'rm $X'", "deny"),
    ("find /a | xargs rm -rf", "deny"),
    ("find /a -print0 | xargs -0 -n 1 rm -f", "deny"),
    ("ls | xargs -I {} rm {}", "deny"),
    ("find /a | xargs grep rm", None),
    ("find /a -exec rm {} +", None),
    ("timeout 5 ls", None),
    # critical paths
    ("rm -rf /*", "deny"),
    ("rm -rf /etc", "deny"),
    ("rm -rf /etc/", "deny"),
    ("rm -rf //etc", "deny"),
    ("rm -rf /tmp/*", "deny"),
    ("rm -rf /Users/*", "deny"),
    ("rm -rf /Users", "deny"),
    (f"rm -rf {HOME}", "deny"),
    (f"rm -rf {HOME}/*", "deny"),
    ("rm /tmp/foo", None),
    ("rm /opt/foo", None),
    ("rm -rf '/tmp/*'", None),
    (f"rm -rf {HOME}/some-dir", None),
    # other machines and plain mentions
    ("git rm -q a", None),
    ("docker run --rm x", None),
    ("docker rm -f x", None),
    ("docker exec c sh -c 'rm -rf /lab/run'", None),
    ("orb -m flt bash -c 'rm -rf arch'", None),
    ("grep 'rm -rf $X' f", None),
    ("cat > /tmp/a/b <<'EOF'\nbash -c 'rm -rf $X'\nEOF", None),
    ("git commit -m 'guard: bash -c rm -rf $X now denied'", None),
    # perl time limit prefix and sudo options
    ("perl -e 'alarm 20; exec @ARGV' rm -rf $X", "deny"),
    ("perl -e 'alarm 20; exec @ARGV' -- rm -rf $X", "deny"),
    ("/usr/bin/perl -e 'alarm 20; exec @ARGV' bash -c 'rm -rf $X'", "deny"),
    ("perl -e 'alarm 20; exec @ARGV' docker exec c sh -c 'rm -rf /lab/run'", None),
    ("perl -e 'alarm 20; exec @ARGV' orb -m flt bash -c 'rm -rf arch'", None),
    ("perl -e 'alarm 20; exec @ARGV' ssh h 'rm -rf $X'", None),
    ("perl -e 'print 1' rm $X", None),
    ("perl script.pl -e 'exec @ARGV' rm $X", None),
    ("sudo -u bob rm $X", "deny"),
    ("sudo -n rm $X", "deny"),
    ("sudo -nu bob -- rm $X", "deny"),
    ("sudo --user bob bash -c 'rm $X'", "deny"),
    ("sudo -u rm ls $X", None),
    # a bare - is an operand
    ("trap - EXIT; rm -rf $X", "deny"),
    ("trap 'echo x' EXIT\nmake\ntrap - EXIT\nrm -rf \"$T\"", "deny"),
    ("bash -c 'trap - EXIT; rm $X'", "deny"),
    ("nice - x; rm $X", "deny"),
    # macOS: /tmp, /etc and /var live under /private
    ("rm -rf /private/tmp/*", "deny"),
    ("rm -rf /private/etc", "deny"),
    ("rm -rf /private/var", "deny"),
    ("rm -rf /private/var/*", "deny"),
    ("rm /private/tmp/foo", None),
    ("rm -rf '/private/tmp/*'", None),
    (f"rm -rf {TMP}/*", "allow"),
    # shell options with a value, and $'...' whitespace escapes
    ("bash --rcfile f -c 'rm $X'", "deny"),
    ("bash --init-file f -c 'rm $X'", "deny"),
    ("bash -c $'\\trm $X'", "deny"),
    ("bash -c $'rm\\t$X'", "deny"),
    # live zsh expansion flags prompt even without an rm
    ('for d in ${(f)D}; do grep x "$d"; done', "deny"),
    ("tool --apply ${(f)L} 2>&1 | tail", "deny"),
    ('A=(); for h in ${(f)H}; do A+=("$h"); done', "deny"),
    ("ns=(${(k)ref})", "deny"),
    ('echo "$(print ${(f)D})"', "deny"),
    ("x=$(print ${(f)D})", "deny"),
    ("echo ${x:-${(f)y}}", "deny"),
    ("cat <<'EOF'\nx\nEOF\necho ${(f)D}", "deny"),
    ("cat > a.dart <<'EOF'\nprint('${(await x).y}');\nEOF", None),
    ("echo '${(f)D}'", None),
    ("python3 -c 'print(\"${(a)}\")'", None),
    ("ls  # ${(f)D}", None),
    ("echo $(( ${(c)#x} + 1 ))", "deny"),
    ("(( n = ${(c)#x} ))", "deny"),
    ("echo \\${\\(f\\)D}", None),
    ("echo $'${(f)D}'", None),
    ("zsh -c 'print ${(f)D}'", None),
    ('echo ${x} ${x:-y} ${#a[@]} "${a[@]}" $(ls) ${${x}#y}; a=(b c); echo ${a[1]}', None),
]

# The broad rules' section in the hook: drop this table and its test together with it.
BROAD_CASES = [
    # ${( in double quotes and in heredocs the shell expands
    ('echo "${(f)D}"', "deny"),
    ('echo "${x:-"${(f)D}"}"', "deny"),
    ('echo "\\${(f)D} $${(w)}"', None),
    ("echo \"$(echo '${(f)D}')\"", None),
    ("cat <<EOF\n${(f)x}\nEOF", "deny"),
    ("python3 - <<-EOF\n\tprint('${(F)out}')\n\tEOF", "deny"),
    ("x=$(cat <<EOF\n${(f)x}\nEOF\n)", "deny"),
    ("cat <<\\EOF\n${(f)x}\nEOF", None),
    ('cat <<"EOF"\n${(f)x}\nEOF', None),
    ("cat <<EOF\n\\${(f)x} $${(w)}\nEOF", None),
    ('echo "$(( ${(c)#x} + 1 ))"', "deny"),
    ('cat <<E"O"F\n${(f)x}\nEOF', None),
    ('cat <<E"O"F\nx\nEOF\necho ${(f)D}', "deny"),
    # a container rm next to a live sh -c script prompts
    ("docker rm -f c; docker exec d sh -c 'ls >/x'", "deny"),
    ("D=/usr/local/bin/docker; $D rm -fv c >/dev/null; $D exec d sh -c 'echo $? > /x'", "deny"),
    ("/usr/local/bin/docker compose -f a.yml rm -sf; docker exec d bash -lc ls", "deny"),
    ("docker exec d sh -c 'docker rm -f x'", "deny"),
    ("cat > l.sh <<'EOF'\ndocker network rm n\nEOF\n$D exec d sh -c ls", "deny"),
    ("docker rm -f c", None),
    ("docker run --rm x sh -c ls", None),
    ("docker rm -f c; docker exec d sh /x.sh", None),
    ("cat > x.sh <<'EOF'\ndocker rm -f x\nEOF\ndocker cp x.sh d:/x.sh && docker exec d sh /x.sh", None),
    ("git rm a; docker exec d sh -c ls", None),
    ("git commit -m 'docker rm and sh -c'", None),
]

spec = importlib.util.spec_from_file_location("bash_guard", HOOK)
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)

NESTED = "eval $(" * 150
# (command, expected): inputs that once ran past the hook's time limit
SLOW = [
    (NESTED + "ls" + ")" * 150, None),
    (NESTED + "rm $X" + ")" * 150, "deny"),
    ("bash -c '" + "(" * 100_000 + ' "', None),
    ("<(" * 50_000, None),
    ("$((" * 50_000, None),
    ("do-" * 30_000 + " 'x", None),
    # over the inner script budget: the unparsed rule
    ("bash -c '" + ":;" * 60_000 + "rm $X'", "deny"),
    ("bash -c '" + ":;" * 60_000 + "ls'", None),
    ("docker rm c; x " + "sh -o " * 20_000, None),
]


def run(stdin, timeout=None):


    p = subprocess.run([sys.executable, HOOK], input=stdin, capture_output=True, text=True, timeout=timeout)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout) if p.stdout.strip() else None


class BashGuardTest(unittest.TestCase):
    def test_table(self):
        self.check(CASES)

    def test_broad_rules(self):
        self.check(BROAD_CASES)

    def check(self, cases):
        for cmd, want in cases:
            data = {"tool_name": "Bash", "tool_input": {"command": cmd}}
            direct = guard.decide(data)  # main() swallows exceptions, which would look like a pass
            self.assertEqual(direct and direct[0], want, cmd)
            out = run(json.dumps(data))
            got = out["hookSpecificOutput"]["permissionDecision"] if out else None
            self.assertEqual(got, want, cmd)
            if out:
                self.assertTrue(out["hookSpecificOutput"]["permissionDecisionReason"])

    def test_work_is_bounded(self):
        for cmd, want in SLOW:
            with self.subTest(cmd=cmd[:30], size=len(cmd)):
                out = run(json.dumps({"tool_name": "Bash", "tool_input": {"command": cmd}}), timeout=5)
                self.assertEqual(out and out["hookSpecificOutput"]["permissionDecision"], want)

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

    def test_glob_under_cwd_and_parents(self):
        cwd = f"{HOME}/dotfiles/sub"
        for cmd, want in ((f"rm {cwd}/*", "deny"), (f"rm {HOME}/dotfiles/*.bak", "deny"),
                          (f"bash -c 'rm -rf {cwd}'", "deny"), (f"rm {cwd}/build/*", None)):
            out = run(json.dumps({"tool_name": "Bash", "cwd": cwd, "tool_input": {"command": cmd}}))
            got = out["hookSpecificOutput"]["permissionDecision"] if out else None
            self.assertEqual(got, want, cmd)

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
