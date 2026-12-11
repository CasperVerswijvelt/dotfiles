#!/usr/bin/env python3
"""PreToolUse hook on Bash: deny cd followed by more commands, allow rm on safe absolute paths.

Everything else passes through (no output) so the normal permission flow applies.
"""
import json
import os
import re
import sys

CD_REASON = "Run it without cd: use absolute paths, one plain command (Shell hygiene)."
GLOB = r"[^/*?\[\]{}]+"
WORKTREE = re.compile(r"^/Users/casperverswijvelt/Developer/" + GLOB + r"/\.claude/worktrees/" + GLOB + r"/(.+)$")
TMP = re.compile(r"^/(?:private/)?tmp/claude-501/" + GLOB + r"/(.+)$")
FLAGS = re.compile(r"^-[rRfvdI]+$")


def split(cmd):
    """Split into (segments, ok). A segment is a list of (text, quoted_with_dollar_or_bad) tokens.

    Splits on unquoted ; & | newline. ok is False when the command uses
    redirects, substitutions, variables or anything this lexer does not model.
    """
    segs, toks, cur, has = [], [], [], False
    ok = True
    i, n = 0, len(cmd)

    def end_tok():
        nonlocal cur, has
        if has:
            toks.append("".join(cur))
        cur, has = [], False

    def end_seg():
        nonlocal toks
        end_tok()
        segs.append(toks)
        toks = []

    while i < n:
        c = cmd[i]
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
            cur.append(body.replace("*", "\0*"))
            has, i = True, j + 1
            continue
        if c == "\\":
            ok = False
            i += 2
            continue
        if c in "$`<>()":
            ok = False
        if c in ";&|\n":
            end_seg()
            i += 1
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
