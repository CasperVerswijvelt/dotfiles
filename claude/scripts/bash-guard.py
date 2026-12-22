#!/usr/bin/env python3
"""PreToolUse hook on Bash: deny cd followed by more commands, allow rm on safe absolute paths.

Also denies rm/rmdir targets Claude Code prompts for even in bypass mode (variables, relative
paths, the working directory or a parent, mounted drives): a deny returns at once, a prompt blocks.

Everything else passes through (no output) so the normal permission flow applies.
"""
import json
import os
import re
import sys

CD_REASON = "Run it without cd: use absolute paths, one plain command (Shell hygiene)."
GLOB = r"[^/*?\[\]{}]+"
WORKTREE = re.compile(r"^" + re.escape(os.path.expanduser("~")) + r"/Developer/" + GLOB + r"/\.claude/worktrees/" + GLOB + r"/(.+)$")
TMP = re.compile(r"^/(?:private/)?tmp/claude-501/" + GLOB + r"/(.+)$")
DYN_REASON = "rm needs a literal absolute path: no variables, ~ or substitutions (Claude Code prompts for these even in bypass mode)."
REL_REASON = "rm needs an absolute path with a glob only in the last part (Claude Code prompts otherwise)."
CWD_REASON = ("Don't remove your working directory or a parent of it. For a worktree, use "
              "`git -C <main repo> worktree remove <path>` or leave it to the my-worktree-cleanup skill.")
MNT_REASON = "rm on a mounted drive prompts even in bypass mode: ask Casper or use the device's own tools."
MOUNTS = ("/mnt", "/Volumes", "/media")
FLAGS = re.compile(r"^-[rRfvdI]+$")


class Tok(str):
    """A token. dyn: it held an unquoted or double-quoted $, backtick or leading ~."""
    dyn = False


def split(cmd):
    """Split into (segments, ok). A segment is a list of Tok tokens (str with a dyn flag).

    Splits on unquoted ; & | newline. ok is False when the command uses
    redirects, substitutions, variables or anything this lexer does not model.
    """
    segs, toks, cur, has, dyn = [], [], [], False, False
    ok = True
    pending = []  # heredoc delimiters waiting for the next newline
    i, n = 0, len(cmd)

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
        segs.append(toks)
        toks = []

    while i < n:
        c = cmd[i]
        if cmd.startswith("<<", i) and not cmd.startswith("<<<", i):
            m = re.compile(r"""<<-?[ \t]*(?:'([^']*)'|"([^"]*)"|([^\s;&|<>()]+))""").match(cmd, i)
            if m:
                pending.append(next(g for g in m.groups() if g is not None))
                ok = False
                end_tok()
                i = m.end()
                continue
        if c == "'":
            j = cmd.find("'", i + 1)
            if j < 0:
                raise ValueError("unterminated quote")
            cur.append(cmd[i + 1:j].replace("*", "\0*"))  # never glob-like when quoted: keep literal marker
            has, i = True, j + 1
            continue
        if c == '"':
            j = i + 1
            while j < n and cmd[j] != '"':
                if cmd[j] == "\\":
                    j += 1
                j += 1
            if j >= n:
                raise ValueError("unterminated quote")
            body = cmd[i + 1:j]
            if "$" in body or "`" in body or "\\" in body:
                ok = False
            if "$" in body or "`" in body:
                dyn = True
            cur.append(body.replace("*", "\0*"))
            has, i = True, j + 1
            continue
        if c == "\\":
            ok = False
            i += 2
            continue
        if c in "$`<>()":
            ok = False
        if c in "$`" or (c == "~" and not has):
            dyn = True
        if c in ";&|\n":
            end_seg()
            i += 1
            if c == "\n":
                for delim in pending:
                    while i < n:
                        j = cmd.find("\n", i)
                        line, i = (cmd[i:], n) if j < 0 else (cmd[i:j], j + 1)
                        if line.strip() == delim:
                            break
                pending.clear()
            continue
        if c in " \t":
            end_tok()
            i += 1
            continue
        cur.append(c)
        has = True
        i += 1
    end_seg()
    return [s for s in segs if s], ok


def _inside(t):
    for rx in (WORKTREE, TMP):
        m = rx.match(t)
        if m:
            rest = m.group(1)
            if rx is TMP and "/" not in rest.strip("/"):
                return False  # need session dir below claude-501/<x>/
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


KEYWORDS = {"do", "then", "else", "elif", "!", "sudo", "command", "env", "nohup", "time", "exec"}


def command_index(seg):
    """Index of the command word in a segment, after shell keywords and wrappers, or None."""
    after_env = False
    for i, w in enumerate(seg):
        w = str(w).lstrip("({")
        if not w or w in KEYWORDS:
            after_env = after_env or w == "env"
            continue
        if after_env and (w.startswith("-") or re.match(r"^\w+=", w)):
            continue
        return i
    return None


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
    segs, ok = split(cmd)
    for i, s in enumerate(segs):
        if s[0] in ("cd", "pushd") and i < len(segs) - 1:
            return "deny", CD_REASON
    cwd = data.get("cwd") if isinstance(data.get("cwd"), str) else None
    for s in segs:
        for t in rm_targets(s) or []:
            reason = rm_denial(t, cwd)
            if reason:
                return "deny", reason
    if ok and segs and all(safe_rm(s) for s in segs):
        return "allow", "rm on absolute paths inside a worktree or the claude tmp dir"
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
