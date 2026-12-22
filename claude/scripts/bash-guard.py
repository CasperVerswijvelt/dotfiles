#!/usr/bin/env python3
"""PreToolUse hook on Bash: deny cd followed by more commands, allow rm on safe absolute paths.

Also denies rm/rmdir targets Claude Code prompts for even in bypass mode (variables, relative
paths, the working directory or a parent, mounted drives): a deny returns at once, a prompt blocks.
A safe rm mixed with other commands is denied too, so that it is retried alone and allowed, and so
is an rm in a command this lexer cannot parse.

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
# rm in command position, for commands the lexer gives up on
RM_WORD = re.compile(r"(?:^|[;&|\n(){`]|\b(?:do|then|else|sudo)\b)[ \t]*(?:\S*/)?(?:rm|rmdir)(?=[\s;&|)`]|$)")
HEREDOC = re.compile(r"""<<(-?)[ \t]*(?:'([^']*)'|"([^"]*)"|([^\s;&|<>()]+))""")
MOUNTS = ("/mnt", "/Volumes", "/media")
FLAGS = re.compile(r"^-[rRfvdI]+$")


class Tok(str):
    """A token. dyn: it held an unquoted or double-quoted $, backtick or leading ~."""
    dyn = False


def closing(cmd, i, quote):
    """Index of the next unescaped quote at or after i."""
    while i < len(cmd) and cmd[i] != quote:
        i += 2 if cmd[i] == "\\" else 1
    if i >= len(cmd):
        raise ValueError("unterminated quote")
    return i


def arithmetic_end(cmd, i):
    """Index after the (( ... )) whose first paren is at i, or None when it is not arithmetic."""
    depth = 0
    for j in range(i, len(cmd)):
        depth += {"(": 1, ")": -1}.get(cmd[j], 0)
        if depth == 0:
            return j + 1 if cmd[j - 1] == ")" else None
    return None


def split(cmd):
    """Split into (segments, ok, inner). A segment is a list of Tok tokens (str with a dyn flag).

    Splits on unquoted ; & | newline. inner holds the segments inside $( ) and backticks. ok is
    False when the command uses redirects, substitutions, variables or anything this lexer does
    not model. Comments and heredoc bodies are skipped. Raises ValueError when it cannot parse.
    """
    segs, inner = [], []
    ok = True
    pending = []  # (delimiter, strip tabs) of heredocs waiting for the next newline
    n = len(cmd)

    def quoted(i):
        """Index of the double quote closing the one before i."""
        while i < n and cmd[i] != '"':
            if cmd[i] == "\\":
                i += 2
            elif cmd.startswith("$((", i) and arithmetic_end(cmd, i + 1):
                i = arithmetic_end(cmd, i + 1)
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
        for delim, tabs in pending:
            while i < n:
                j = cmd.find("\n", i)
                start, line, i = (i, cmd[i:], n) if j < 0 else (i, cmd[i:j], j + 1)
                bare = line.lstrip("\t") if tabs else line
                if bare == delim:
                    break
                if close == ")" and bare.startswith(delim + ")"):
                    i = start + len(line) - len(bare) + len(delim)
                    break
        pending.clear()
        return i

    def lex(i, close):
        """Lex from i up to the unquoted close character (None: the end). Returns its index."""
        nonlocal ok
        out = segs if close is None else inner
        toks, cur, has, dyn, depth = [], [], False, False, 0

        def end_tok():
            nonlocal cur, has, dyn
            if has:
                t = Tok("".join(cur))
                t.dyn = dyn
                toks.append(t)
            cur, has, dyn = [], False, False

        def end_seg():
            nonlocal toks
            end_tok()
            if toks:
                out.append(toks)
            toks = []

        def opaque(text, is_dyn=True):
            nonlocal has, dyn, ok
            cur.append(text)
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
                opaque("<<<", False)
                i += 3
                continue
            if cmd.startswith("<<", i):
                m = HEREDOC.match(cmd, i)
                if m:
                    dash, single, double, plain = m.groups()
                    delim = plain.replace("\\", "") if plain is not None else single if single is not None else double
                    pending.append((delim, bool(dash)))
                    ok = False
                    end_tok()
                    i = m.end()
                    continue
            if cmd.startswith("$((", i) or (cmd.startswith("((", i) and not has and not toks):
                j = arithmetic_end(cmd, i + (c == "$"))
                if j:
                    opaque("(())", c == "$")
                    i = j
                    continue
            if cmd.startswith("$(", i) or c == "`":
                i = lex(i + 2, ")") + 1 if c == "$" else lex(i + 1, "`") + 1
                opaque("$()")
                continue
            if cmd.startswith("$'", i):
                j = closing(cmd, i + 2, "'")
                opaque(cmd[i + 2:j].replace("*", "\0*"))
                i = j + 1
                continue
            if c == "'":
                j = cmd.find("'", i + 1)
                if j < 0:
                    raise ValueError("unterminated quote")
                cur.append(cmd[i + 1:j].replace("*", "\0*"))  # never glob-like when quoted: keep literal marker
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
                has, i = True, j + 1
                continue
            if c == "\\":
                escaped = cmd[i + 1:i + 2]
                if escaped != "\n":  # else a line continuation: the word goes on
                    opaque(escaped.replace("*", "\0*"), False)
                i += 2
                continue
            if c in "$<>()":
                ok = False
                depth += {"(": 1, ")": -1}.get(c, 0)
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
KEYWORDS = SHELL_WORDS | {"sudo", "command", "env", "nohup", "time", "exec"}


def command_index(seg):
    """Index of the command word in a segment, after shell keywords and wrappers, or None."""
    after_env = False
    for i, w in enumerate(seg):
        w = str(w).lstrip("({")
        if w in KEYWORDS or w.endswith("()"):  # f() { rm
            after_env = after_env or w == "env"
            continue
        if re.match(r"^\w+=", w) or (after_env and w.startswith("-")):
            continue
        return i
    return None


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
    if i is None or os.path.basename(str(seg[i]).lstrip("({")) not in ("rm", "rmdir"):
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
        norm = os.path.normpath(p)
        if any(norm == m or norm.startswith(m + "/") for m in MOUNTS):
            return MNT_REASON
    parts = p.split("/")
    if not p.startswith("/") or any(c in x for x in parts[:-1] for c in "*?["):
        return REL_REASON
    return None


def decide(data):
    """Return ('deny', reason), ('allow', reason) or None."""
    if not isinstance(data, dict) or data.get("tool_name") != "Bash":
        return None
    cmd = (data.get("tool_input") or {}).get("command")
    if not isinstance(cmd, str):
        return None
    try:
        segs, ok, inner = split(cmd)
    except Exception:
        return ("deny", UNPARSED_REASON) if RM_WORD.search(cmd) else None
    for i, s in enumerate(segs):
        if s[0] in ("cd", "pushd") and i < len(segs) - 1:
            return "deny", CD_REASON
    cwd = data.get("cwd") if isinstance(data.get("cwd"), str) else None
    for s in segs + inner:
        for t in rm_targets(s) or []:
            reason = rm_denial(t, cwd)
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
