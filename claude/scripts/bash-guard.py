#!/usr/bin/env python3
"""PreToolUse hook on Bash: deny cd followed by more commands, allow rm on safe absolute paths.

Also denies rm/rmdir targets Claude Code prompts for even in bypass mode (variables, relative
paths, the working directory or a parent, mounted drives, /, its direct children, home, globs right
under these, targets fed by xargs), also inside `bash -c`, eval and trap scripts: a deny returns at
once, a prompt blocks.
A safe rm mixed with other commands is denied too, so that it is retried alone and allowed, and so
is an rm in a command this lexer cannot parse.

Also denies, with or without rm, a live unquoted zsh expansion with flags (`${(f)x}`, also in
arithmetic), which Claude Code prompts for too. The broad rules, in their own section below,
deny more: `${(` in double quotes and unquoted-delimiter heredocs, and a container rm next to a
`sh -c` script.

Everything else passes through (no output) so the normal permission flow applies.
"""
import json
import os
import re
import sys

CD_REASON = "Run it without cd: use absolute paths, one plain command (Shell hygiene)."
GLOB = r"[^/*?\[\]{}]+"
WORKTREE = re.compile(r"^" + re.escape(os.path.expanduser("~")) + r"/Developer/" + GLOB + r"/\.claude/worktrees/" + GLOB + r"/(.+)$")
TMP = re.compile(r"^/(?:private/)?tmp/claude-" + str(os.getuid()) + "/" + GLOB + r"/(.+)$")
DYN_REASON = "rm needs a literal absolute path: no variables, ~ or substitutions (Claude Code prompts for these even in bypass mode)."
REL_REASON = "rm needs an absolute path with a glob only in the last part (Claude Code prompts otherwise)."
CWD_REASON = ("Don't remove your working directory or a parent of it. For a worktree, use "
              "`git -C <main repo> worktree remove <path>` or leave it to the my-worktree-cleanup skill.")
MNT_REASON = "rm on a mounted drive prompts even in bypass mode: ask Casper or use the device's own tools."
OWN_REASON = ("Run rm as its own plain command, with no other commands, redirects, escapes or parentheses "
              "(quote paths with spaces): it is then allowed without a prompt.")
UNPARSED_REASON = "Could not parse this command and it runs rm: run rm as its own plain command."
XARGS_REASON = ("xargs hides rm's targets: list literal absolute paths in a plain rm, or use "
                "`find <dir> ... -delete`.")
CRIT_REASON = ("rm on /, a top level folder, your home, or a glob right under one of these or your working "
               "directory prompts even in bypass mode: name the files or a deeper folder.")
ZSH_REASON = ('Claude Code prompts for zsh expansion flags like ${(f)x} even in bypass mode. Split lines '
              'with `while IFS= read -r x; do [ -n "$x" ] || continue; ...; done <<< "$D"`, run other zsh '
              "code from a file (write it with <<'EOF', then `zsh <file>`), and quote literal text with ' "
              "or <<'EOF'.")
FLAGGED = re.compile(r"\\.|\$\$|(\$\{\()")  # group 1: ${( that is not escaped and not after $$
# rm in command position, for commands the lexer gives up on. Linear: a path cannot run past the next anchor.
RM_WORD = re.compile(r"(?:^|[;&|\n(){`]|\b(?:do|then|else|sudo)\b[ \t])[ \t]*(?:[^\s;&|(){`]*/)?(?:rm|rmdir)(?=[\s;&|)`]|$)")
HEREDOC = re.compile(r"""<<(-?)[ \t]*((?:'[^']*'|"[^"]*"|\\.|[^\s;&|<>()'"\\])+)""")  # the delimiter word
QUOTING = re.compile(r"""'([^']*)'|"([^"]*)"|\\(.)""")
MOUNTS = ("/mnt", "/Volumes", "/media")
FLAGS = re.compile(r"^-[rRfvdI]+$")
SHELLS = ("bash", "sh", "zsh", "dash")
SHELL_C = re.compile(r"-[a-zA-Z]*c[a-zA-Z]*")
# wrapper: (short options taking a value, long ones, operands before the command)
WRAPPERS = {
    "sudo": ("CDghpRrTtUu", ("--chdir", "--chroot", "--close-from", "--command-timeout", "--group", "--host",
                             "--other-user", "--prompt", "--role", "--type", "--user"), 0),
    "timeout": ("ks", ("--kill-after", "--signal"), 1),
    "nice": ("n", ("--adjustment",), 0),
    "xargs": ("adEIJLnPRsS", ("--arg-file", "--delimiter", "--max-args", "--max-procs", "--max-chars"), 0),
}
MAX_DEPTH = 3  # shell scripts nested in shell scripts
MAX_SCRIPT_CHARS = 100_000  # parsed inner scripts, in total: bounds the work of nesting


class Tok(str):
    """A token. dyn: it held an unquoted or double-quoted $, backtick or leading ~.
    raw: the word without its quoting, as a shell would read it when it is a script."""
    dyn = False
    raw = ""


def closing(cmd, i, quote):
    """Index of the next unescaped quote at or after i."""
    while i < len(cmd) and cmd[i] != quote:
        i += 2 if cmd[i] == "\\" else 1
    if i >= len(cmd):
        raise ValueError("unterminated quote")
    return i


def paren_pairs(cmd):
    """Index of the closing paren for each matched opening one, ignoring quotes."""
    pairs, opened = {}, []
    for j, c in enumerate(cmd):
        if c == "(":
            opened.append(j)
        elif c == ")" and opened:
            pairs[opened.pop()] = j
    return pairs


def split(cmd, flagged=None):
    """Split into (segments, ok, inner). A segment is a list of Tok tokens (str with a dyn flag).

    Splits on unquoted ; & | newline. inner holds the segments inside $( ) and backticks. ok is
    False when the command uses redirects, substitutions, variables or anything this lexer does
    not model. Comments and heredoc bodies are skipped. Raises ValueError when it cannot parse.
    flagged, when given, gets (position, quoted) for each `${(` the shell expands. quoted: in
    double quotes or a heredoc body.
    """
    segs, inner = [], []
    ok = True
    pending = []  # (delimiter, strip tabs) of heredocs waiting for the next newline
    n = len(cmd)
    pairs = paren_pairs(cmd)

    def flag(start, end, quoted=False):
        if flagged is not None:
            flagged.extend((m.start(1), quoted) for m in FLAGGED.finditer(cmd, start, end) if m[1])

    def arithmetic_end(i):
        """Index after the (( ... )) whose first paren is at i, or None when it is not arithmetic."""
        j = pairs.get(i)
        return j + 1 if j and cmd[j - 1] == ")" else None

    def quoted(i):
        """Index of the double quote closing the one before i."""
        while i < n and cmd[i] != '"':
            if cmd[i] == "\\" or cmd.startswith("$${", i):
                i += 2
                continue
            flag(i, i + 3, True)
            if cmd.startswith("$((", i) and arithmetic_end(i + 1):
                j = arithmetic_end(i + 1)
                flag(i, j, True)
                i = j
            elif cmd.startswith("$(", i):
                i = lex(i + 2, ")") + 1
            elif cmd[i] == "`":
                i = lex(i + 1, "`") + 1
            else:
                i += 1
        if i >= n:
            raise ValueError("unterminated quote")
        return i

    def heredoc_bodies(i, close):
        for delim, tabs, expands in pending:
            while i < n:
                j = cmd.find("\n", i)
                start, line, i = (i, cmd[i:], n) if j < 0 else (i, cmd[i:j], j + 1)
                bare = line.lstrip("\t") if tabs else line
                if bare == delim:
                    break
                if close == ")" and bare.startswith(delim + ")"):
                    i = start + len(line) - len(bare) + len(delim)
                    break
                if expands:
                    flag(start, start + len(line), True)
        pending.clear()
        return i

    def lex(i, close):
        """Lex from i up to the unquoted close character (None: the end). Returns its index."""
        nonlocal ok
        out = segs if close is None else inner
        toks, cur, raw, has, dyn, depth = [], [], [], False, False, 0

        def end_tok():
            nonlocal cur, raw, has, dyn
            if has:
                t = Tok("".join(cur))
                t.dyn, t.raw = dyn, "".join(raw)
                toks.append(t)
            cur, raw, has, dyn = [], [], False, False

        def end_seg():
            nonlocal toks
            end_tok()
            if toks:
                out.append(toks)
            toks = []

        def opaque(text, source, is_dyn=True):
            nonlocal has, dyn, ok
            cur.append(text)
            raw.append(source)
            has, dyn, ok = True, dyn or is_dyn, False

        while i < n:
            c = cmd[i]
            if c == close and depth == 0:
                end_seg()
                return i
            if c == "#" and not has and (i == 0 or cmd[i - 1] in " \t\n;&|()<>"):
                j = cmd.find("\n", i)
                i = n if j < 0 else j
                continue
            if cmd.startswith("<<<", i):
                opaque("<<<", "<<<", False)
                i += 3
                continue
            if cmd.startswith("<<", i):
                m = HEREDOC.match(cmd, i)
                if m:
                    dash, word = m.groups()
                    delim = QUOTING.sub(lambda q: q[1] or q[2] or q[3] or "", word)
                    pending.append((delim, bool(dash), not QUOTING.search(word)))  # any quoting: no expansion
                    ok = False
                    end_tok()
                    i = m.end()
                    continue
            if cmd.startswith("$((", i) or (cmd.startswith("((", i) and not has and not toks):
                j = arithmetic_end(i + (c == "$"))
                if j:
                    flag(i, j)
                    opaque("(())", cmd[i:j], c == "$")
                    i = j
                    continue
            if cmd.startswith(("$(", "<(", ">("), i) or c == "`":
                j = lex(i + 1, "`") + 1 if c == "`" else lex(i + 2, ")") + 1
                opaque("$()", cmd[i:j])
                i = j
                continue
            if cmd.startswith("$'", i):
                j = closing(cmd, i + 2, "'")
                body = cmd[i + 2:j]
                spaces = {"n": "\n", "t": "\t", "r": "\t", "v": "\t", "f": "\t"}
                opaque(body.replace("*", "\0*"), re.sub(r"\\(.)", lambda m: spaces.get(m[1], m[1]), body))
                i = j + 1
                continue
            if c == "'":
                j = cmd.find("'", i + 1)
                if j < 0:
                    raise ValueError("unterminated quote")
                cur.append(cmd[i + 1:j].replace("*", "\0*"))  # never glob-like when quoted: keep literal marker
                raw.append(cmd[i + 1:j])
                has, i = True, j + 1
                continue
            if c == '"':
                j = quoted(i + 1)
                body = cmd[i + 1:j]
                if "$" in body or "`" in body or "\\" in body:
                    ok = False
                if "$" in body or "`" in body:
                    dyn = True
                cur.append(body.replace("*", "\0*"))
                raw.append(re.sub(r'\\([$`"\\\n])', lambda m: m[1].strip("\n"), body))
                has, i = True, j + 1
                continue
            if c == "\\":
                escaped = cmd[i + 1:i + 2]
                if escaped != "\n":  # else a line continuation: the word goes on
                    opaque(escaped.replace("*", "\0*"), escaped, False)
                i += 2
                continue
            if c in "$<>()":
                ok = False
                depth += {"(": 1, ")": -1}.get(c, 0)
            flag(i, i + 3)
            if c == "$" or (c == "~" and not has):
                dyn = True
            if c in ";&|\n":
                end_seg()
                i += 1
                if c == "\n":
                    i = heredoc_bodies(i, close)
                continue
            if c in " \t":
                end_tok()
                i += 1
                continue
            cur.append(c)
            raw.append(c)
            has = True
            i += 1
        if close:
            raise ValueError("unterminated substitution")
        end_seg()
        return n

    lex(0, None)
    return segs, ok, inner


def _inside(t):
    for rx in (WORKTREE, TMP):
        m = rx.match(t)
        if m:
            rest = m.group(1)
            if rx is TMP and "/" not in rest.strip("/"):
                return False  # need session dir below claude-<uid>/<x>/
            return not any(p.lower().startswith(".git") for p in rest.split("/"))
    return False


def safe_target(t):
    t = t.replace("\0", "")  # quoted glob marker: literal, strip it
    if not t.startswith("/") or ".." in t or "{" in t or "[" in t:
        return False
    segs = t.split("/")[1:]
    if any(p in ("", ".") for p in segs):
        return False  # empty or dot segment: normalisation tricks
    if any(p.startswith(".") and any(c in p for c in "*?[") for p in segs):
        return False  # dot-globs reach .git
    if not _inside(t):
        return False
    # symlinks: resolve the longest non-glob prefix (may not exist yet) and recheck
    k = next((i for i, p in enumerate(segs) if any(c in p for c in "*?[")), len(segs))
    real = os.path.realpath("/" + "/".join(segs[:k]))
    return _inside("/".join([real] + segs[k:]))


def safe_rm(seg):
    if not seg or seg[0] != "rm":
        return False
    args = seg[1:]
    targets, opts = [], True
    for a in args:
        if opts and a == "--":
            opts = False
        elif opts and a.startswith("-"):
            if not FLAGS.match(a):
                return False
        else:
            targets.append(a)
    return bool(targets) and all(safe_target(t) for t in targets)


SHELL_WORDS = {"", "do", "then", "else", "elif", "if", "while", "until", "!"}
KEYWORDS = SHELL_WORDS | {"command", "env", "nohup", "time", "exec"}


def after_options(seg, i, short, long):
    """Index of the first operand at or after i. short and long name the options that take a value."""
    while i < len(seg) and seg[i].startswith("-") and seg[i] != "-":  # a bare - is an operand
        w = seg[i]
        if w == "--":
            return i + 1
        k = next((k for k, c in enumerate(w[1:], 1) if c in short), None)
        i += 2 if w in long or (w[1] != "-" and k == len(w) - 1) else 1
    return i


def after_perl_exec(seg, i):
    """Index of the command that `perl -e '...; exec @ARGV'` at i runs (the time limit prefix), or None."""
    while i + 2 < len(seg) and seg[i + 1].startswith("-"):
        i += 1
        if re.fullmatch(r"-\w*e", seg[i]):
            if "exec @ARGV" not in seg[i + 1].raw:
                return None
            return i + 3 if seg[i + 2:i + 3] == ["--"] else i + 2
    return None


def command_index(seg):
    """Index of the command word in a segment, after keywords, patterns and wrappers, or None."""
    i, after_env = 0, False
    if seg[:1] == ["case"] and "in" in seg:
        i = next((k + 1 for k in range(seg.index("in") + 1, len(seg)) if seg[k].endswith(")")), 0)
    elif seg and re.fullmatch(r"\(?[^()]*\)", seg[0]):  # a later case pattern: b) rm
        i = 1
    while i < len(seg):
        w = str(seg[i]).lstrip("({")
        name = os.path.basename(w)
        if name in WRAPPERS:
            short, long, operands = WRAPPERS[name]
            i = after_options(seg, i + 1, short, long) + operands
            continue
        if name == "perl" and (k := after_perl_exec(seg, i)):
            i = k
        elif seg[i + 1:i + 2] == ["()"]:  # f () {
            i += 2
        elif w in KEYWORDS or w.endswith(("()", "(){")):  # f() { rm
            after_env = after_env or w == "env"
            i += 1
        elif re.match(r"^\w+=", w) or (after_env and w.startswith("-")):
            i += 1
        else:
            return i
    return None


def command_name(seg, i):
    return os.path.basename(str(seg[i]).lstrip("({"))


def takes_value(option):
    """True for a shell option whose value is the next word."""
    return option in ("--rcfile", "--init-file") or re.fullmatch(r"[-+][a-zA-Z]*[oO]", option) is not None


def inner_scripts(seg):
    """Scripts this segment hands to a local shell: sh -c, eval, trap."""
    i = command_index(seg)
    if i is None:
        return []
    name, args = command_name(seg, i), seg[i + 1:]
    if name == "eval":
        return [" ".join(a.raw for a in args)] if args else []
    if name == "trap":
        k = after_options(args, 0, "", ())
        return [a.raw for a in args[k:k + 1] if a != "-"]
    if name in SHELLS:
        command, k = False, 0
        while k < len(args) and args[k][:1] in ("-", "+"):
            command = command or SHELL_C.fullmatch(args[k]) is not None
            k += 2 if takes_value(args[k]) else 1
        return [a.raw for a in args[k:k + 1]] if command else []
    return []


def allowed_alone(seg):
    """True when this segment's rm, run as its own command, would be allowed."""
    i = command_index(seg)
    if i is None or any(str(w).lstrip("({") not in SHELL_WORDS for w in seg[:i]):
        return False
    words, skip = [str(seg[i]).lstrip("({")], False
    for a in seg[i + 1:]:
        redirect = re.match(r"^\d*[<>]", a)
        if not skip and not redirect:
            words.append(a)
        skip = bool(redirect and re.fullmatch(r"\d*[<>]+&?", a))
    return safe_rm(words)


def rm_targets(seg):
    """Targets of an rm/rmdir command segment, or None when the segment is another command."""
    i = command_index(seg)
    if i is None or command_name(seg, i) not in ("rm", "rmdir"):
        return None
    out, opts, skip = [], True, False
    for a in seg[i + 1:]:
        if skip:
            skip = False
        elif re.match(r"^\d*[<>]", a):
            skip = re.fullmatch(r"\d*[<>]+&?", a) is not None  # redirect: its file is not a target
        elif opts and a == "--":
            opts = False
        elif opts and a.startswith("-"):
            continue
        else:
            out.append(a)
    return out


def unprivate(path):
    """On macOS /tmp, /etc and /var are links into /private."""
    return re.sub(r"^/private(?=/(?:tmp|etc|var)(?:/|$))", "", path)


def critical(path, cwd, glob):
    """True for /, its direct children and home, or a glob right under one of those, cwd or a parent."""
    home = os.path.expanduser("~")
    if not glob:
        return os.path.dirname(unprivate(path)) == "/" or path == home
    parent = os.path.dirname(path)
    for d in (parent, os.path.realpath(parent)):
        if os.path.dirname(unprivate(d)) == "/" or d == home:
            return True
        if cwd and any((c.rstrip("/") + "/").startswith(d + "/") for c in (cwd, os.path.realpath(cwd))):
            return True
    return False


def rm_denial(t, cwd):
    """Reason to deny one rm target, or None."""
    if t.dyn:
        return DYN_REASON
    p = t.replace("\0", "")
    if cwd and not any(c in p for c in "*?["):
        full = os.path.normpath(p if p.startswith("/") else os.path.join(cwd, p))
        for a, b in ((full, cwd), (os.path.realpath(full), os.path.realpath(cwd))):
            a, b = a.rstrip("/") or "/", b.rstrip("/") or "/"
            if a == "/" or b == a or b.startswith(a + "/"):
                return CWD_REASON
    if p.startswith("/"):
        norm = "/" + os.path.normpath(p).lstrip("/")
        if any(norm == m or norm.startswith(m + "/") for m in MOUNTS):
            return MNT_REASON
        if critical(norm, cwd, re.search(r"(?<!\0)[*?\[]", os.path.basename(t)) is not None):
            return CRIT_REASON
    parts = p.split("/")
    if not p.startswith("/") or any(c in x for x in parts[:-1] for c in "*?["):
        return REL_REASON
    return None


def denial(segs, cwd, budget, depth=0):
    """Reason to deny an rm in these segments or in the scripts they run, or None.

    budget: [characters of inner script still to parse].
    """
    for s in segs:
        targets = rm_targets(s)
        if targets is not None and "xargs" in map(os.path.basename, s[:command_index(s)]):
            return XARGS_REASON
        for t in targets or []:
            reason = rm_denial(t, cwd)
            if reason:
                return reason
        for script in inner_scripts(s):
            reason = script_denial(script, cwd, budget, depth + 1)
            if reason:
                return reason
    return None


def script_denial(script, cwd, budget, depth):
    if depth > MAX_DEPTH:  # not looked into: any mention of rm counts
        return UNPARSED_REASON if re.search(r"\brm(dir)?\b", script) else None
    budget[0] -= len(script)
    try:
        if budget[0] < 0:
            raise ValueError("too much to parse")
        segs, _, inner = split(script)
    except Exception:
        return UNPARSED_REASON if RM_WORD.search(script) else None
    return denial(segs + inner, cwd, budget, depth)


# ---------------------------------------------------------------------------------------------
# BROAD RULES (2026-12-23)
# These deny some commands that would run fine, on purpose: a retry costs seconds, a prompt
# stalls a session. Unneeded denies among 16655 Bash commands of 4 days that ran unprompted
# (prompts taken from the bridge logs):
#   container rm next to a sh -c script: 17
#   ${( in double quotes or an unquoted-delimiter heredoc (ZSH_REASON): 0
# To go back to the narrow behaviour, remove this section, the broad_denial call in decide(), the
# docstring's sentence on the broad rules and the `docker rm` half of the sentence in CLAUDE.md.
# ---------------------------------------------------------------------------------------------
SHELL_C_REASON = ("Claude Code prompts for a container rm next to a sh -c script: run the rm as its own command, "
                  "and put the script in a file that is copied or mounted in (`docker exec c sh /x.sh`).")
# docker rm, $D rm, docker compose/network/... rm
CONTAINER_RM = re.compile(r"(?:\bdocker|\$\{?\w+\}?\"?)(?: (?:compose(?: -[fp] \S+)*|container|image|network|volume))?"
                          r" +rm(?![\w-])")


def runs_shell_c(seg):
    """True when a word of this segment starts a `sh -c` script, also behind docker exec."""
    shell = command = value = False
    for w in seg:  # one pass, the options read as in inner_scripts
        if value:
            value = False
        elif shell and w[:1] in ("-", "+"):
            command = command or SHELL_C.fullmatch(w) is not None
            value = takes_value(w)
        elif command:
            return True
        else:
            shell = os.path.basename(w) in SHELLS
    return False


def broad_denial(cmd, segs, flagged):
    """Reason to deny under a broad rule, or None."""
    if any(quoted for _, quoted in flagged):
        return ZSH_REASON
    if CONTAINER_RM.search(cmd) and any(runs_shell_c(s) for s in segs):
        return SHELL_C_REASON
    return None


# ------------------------------------ end of broad rules -------------------------------------


def decide(data):
    """Return ('deny', reason), ('allow', reason) or None."""
    if not isinstance(data, dict) or data.get("tool_name") != "Bash":
        return None
    cmd = (data.get("tool_input") or {}).get("command")
    if not isinstance(cmd, str):
        return None
    flagged = []
    try:
        segs, ok, inner = split(cmd, flagged)
    except Exception:
        return ("deny", UNPARSED_REASON) if RM_WORD.search(cmd) else None
    for i, s in enumerate(segs):
        if s[0] in ("cd", "pushd") and i < len(segs) - 1:
            return "deny", CD_REASON
    if any(not quoted for _, quoted in flagged):
        return "deny", ZSH_REASON
    cwd = data.get("cwd") if isinstance(data.get("cwd"), str) else None
    reason = denial(segs + inner, cwd, [MAX_SCRIPT_CHARS])
    if reason:
        return "deny", reason
    reason = broad_denial(cmd, segs + inner, flagged)
    if reason:
        return "deny", reason
    if ok and segs and all(safe_rm(s) for s in segs):
        return "allow", "rm on absolute paths inside a worktree or the claude tmp dir"
    if any(allowed_alone(s) for s in segs + inner):
        return "deny", OWN_REASON
    return None


def main():
    try:
        result = decide(json.load(sys.stdin))
    except Exception:
        return
    if result:
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": result[0],
            "permissionDecisionReason": result[1],
        }}))


if __name__ == "__main__":
    main()
