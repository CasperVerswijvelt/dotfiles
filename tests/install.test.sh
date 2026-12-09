#!/usr/bin/env bash
# Runs install.sh in a temp copy of the repo with a temp HOME. Never touches the real HOME.
set -euo pipefail
HERE="$(cd "$(dirname "$0")/.." && pwd -P)"
T="$(cd "$(mktemp -d)" && pwd -P)"; trap 'rm -rf "$T"' EXIT
export HOME="$T/home"
R="$T/repo"
mkdir -p "$HOME" "$R"
rsync -a --exclude .git --exclude .claude "$HERE/" "$R/"
git -C "$R" init -q
mkdir -p "$R/claude/skills/zz-test"
W="$HOME/.claude-work"
mkdir -p "$HOME/.claude" "$W/skills/synced" "$HOME/.claude-x"
echo '{}' > "$W/.claude.json"
echo keep > "$W/skills/synced/f"
ln -s "$R/claude/CLAUDE.md" "$W/CLAUDE.md"
ln -s "$R/claude/mods" "$W/mods"
ln -s "$R/claude/agents" "$W/agents"
ln -s "$R/claude/output-styles" "$W/output-styles"
before="$(cd "$R" && find . -path ./.git -prune -o -print | sort)"

fail() { echo "FAIL: $*" >&2; exit 1; }
"$R/install.sh" --quiet >/dev/null
ls "$R/claude/skills" | grep -q . || fail "no skills in repo"

for d in "$HOME/.claude" "$W"; do
  for s in "$R"/claude/skills/*/; do
    s="${s%/}"; [ "$(readlink "$d/skills/$(basename "$s")")" = "$s" ] || fail "$d skill $(basename "$s")"
  done
  for f in "$R"/claude/agents/*.md; do
    [ "$(readlink "$d/agents/$(basename "$f")")" = "$f" ] || fail "$d agent $(basename "$f")"
  done
  for f in "$R"/claude/output-styles/*.md; do
    [ "$(readlink "$d/output-styles/$(basename "$f")")" = "$f" ] || fail "$d style $(basename "$f")"
  done
  [ "$(readlink "$d/CLAUDE.md")" = "$R/claude/CLAUDE.md" ] || fail "$d CLAUDE.md"
  [ "$(readlink "$d/settings.json")" = "$R/claude/settings.json" ] || fail "$d settings.json"
  [ "$(readlink "$d/mods")" = "$R/claude/mods" ] || fail "$d mods"
done
[ -d "$W/agents" ] && [ ! -L "$W/agents" ] || fail "agents link not converted"
[ -d "$W/output-styles" ] && [ ! -L "$W/output-styles" ] || fail "output-styles link not converted"
[ "$(cat "$W/skills/synced/f")" = keep ] && [ ! -L "$W/skills/synced" ] || fail "synced touched"
[ ! -e "$HOME/.claude-x/skills" ] || fail ".claude-x was used"
[ "$(cd "$R" && find . -path ./.git -prune -o -print | sort)" = "$before" ] || fail "files written inside the repo"

rmdir_gone() { rm -rf "$R/claude/skills/zz-test"; }
rmdir_gone
"$R/install.sh" --quiet >/dev/null
for d in "$HOME/.claude" "$W"; do
  [ ! -L "$d/skills/zz-test" ] || fail "$d stale skill not pruned"
done
[ -f "$W/skills/synced/f" ] || fail "synced lost on prune"
echo "ok"
