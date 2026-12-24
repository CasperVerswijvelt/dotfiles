#!/usr/bin/env bash
# UserPromptSubmit hook: names an unnamed session "<PROJECT>: <SUMMARY>" from its first
# prompt. PROJECT is only set inside a git repo; elsewhere the title is just the summary. The OpenCode plugin opencode/plugins/session-title.ts builds the same title.
# A restarted session loses its name, so a title already in the transcript is emitted again.
set -uo pipefail

# The nested `claude -p` below would run this hook again.
[ -n "${SESSION_TITLE_HOOK:-}" ] && exit 0

input=$(cat)
[ -n "$(jq -r '.session_title // empty' <<<"$input")" ] && exit 0

emit() { jq -n --arg t "$1" '{hookSpecificOutput: {hookEventName: "UserPromptSubmit", sessionTitle: $t}}'; }

transcript=$(jq -r '.transcript_path // empty' <<<"$input")
if [ -f "$transcript" ]; then
  # grep narrows a large transcript; jq drops quoted and malformed lines.
  title=$(LC_ALL=C grep -aF '"custom-title"' "$transcript" |
    jq -Rr 'fromjson? | objects | select(.type == "custom-title") | .customTitle // empty' | tail -n 1)
  [ -n "$title" ] && { emit "$title"; exit 0; }
fi

prompt=$(jq -r '.prompt // empty' <<<"$input" | head -c 2000)
cwd=$(jq -r '.cwd // empty' <<<"$input")
[ -z "$prompt" ] && exit 0
[ -d "$cwd" ] || cwd=$PWD

# The main checkout's folder, also from inside a worktree.
common=$(git -C "$cwd" rev-parse --path-format=absolute --git-common-dir 2>/dev/null)
project=""
[ -n "$common" ] && project=$(basename "$(dirname "$common")")

instruction=$(cat "$(dirname "$0")/../session-title.md")
summary=$(SESSION_TITLE_HOOK=1 claude -p --model haiku --tools "" --no-session-persistence \
  "$instruction"$'\n\nMessage:\n'"$prompt" 2>/dev/null)
slug=$(tr '[:lower:]' '[:upper:]' <<<"$summary" | tr -cs 'A-Z0-9' ' ' | awk '{ for (i = 1; i <= NF && i <= 3; i++) printf "%s%s", (i > 1 ? "-" : ""), $i }')
[ -z "$slug" ] && exit 0

if [ -n "$project" ]; then title="$(tr '[:lower:]' '[:upper:]' <<<"$project"): $slug"; else title=$slug; fi
emit "$title"
