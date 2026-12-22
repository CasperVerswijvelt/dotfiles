#!/usr/bin/env bash
# List stale git worktrees of a repo, and remove the safe ones on request.
# Usage: prune-worktrees.sh [repo] [--base REF] [--sizes] [--no-fetch] [--min-age-hours N]
#                           [--apply [--dropped] <worktree-path>...]
# Default is list only (it fetches origin unless --no-fetch). Never deletes an unmerged branch.
# A worktree is removable once its HEAD is landed in the base. --dropped (with --apply) also
# accepts pushed but unlanded work, for a branch that was given up.
# --force is used only for a worktree with submodules that passed every check (see below).
set -u
# status must not refresh the index: that would bump the mtime we read as last activity.
export GIT_OPTIONAL_LOCKS=0

REPO="."
BASE=""
SIZES=0
FETCH=1
MINAGE=24
APPLY=0
DROPPED=0
PATHS=()
if [ $# -gt 0 ]; then case "$1" in --*) ;; *) REPO="$1"; shift ;; esac; fi
while [ $# -gt 0 ]; do
  case "$1" in
    --base|--min-age-hours) [ $# -ge 2 ] || { echo "$1 needs a value" >&2; exit 2; } ;;
  esac
  case "$1" in
    --base) BASE="${2:-}"; shift 2 ;;
    --sizes) SIZES=1; shift ;;
    --no-fetch) FETCH=0; shift ;;
    --min-age-hours) MINAGE="${2:-}"; shift 2 ;;
    --dropped) DROPPED=1; shift ;;
    --apply)
      APPLY=1; shift
      while [ $# -gt 0 ]; do
        if [ "$1" = --dropped ]; then DROPPED=1; else PATHS+=("$1"); fi
        shift
      done ;;
    *) echo "usage: $0 [repo] [--base REF] [--sizes] [--no-fetch] [--min-age-hours N] [--apply [--dropped] <worktree-path>...]" >&2; exit 2 ;;
  esac
done
[ "$DROPPED" = 0 ] || [ "$APPLY" = 1 ] || { echo "--dropped needs --apply" >&2; exit 2; }

REPO="$(cd -P "$REPO" 2>/dev/null && pwd -P)" || { echo "not a directory" >&2; exit 2; }
g() { /usr/bin/git -C "$REPO" "$@"; }
g rev-parse --git-dir >/dev/null 2>&1 || { echo "not a git repo: $REPO" >&2; exit 2; }

[ "$FETCH" = 0 ] || GIT_TERMINAL_PROMPT=0 GIT_SSH_COMMAND='ssh -o BatchMode=yes' g fetch -q --prune origin 2>/dev/null || echo "note: fetch failed, using local remote refs" >&2

if [ -z "$BASE" ]; then
  BASE="$(g symbolic-ref -q --short refs/remotes/origin/HEAD 2>/dev/null || true)"
  [ -n "$BASE" ] || BASE="origin/main"
fi
# Resolved once here: a ref like HEAD would mean something else inside each worktree.
BASE_SHA="$(g rev-parse -q --verify "$BASE^{commit}" 2>/dev/null || true)"
[ -n "$BASE_SHA" ] || echo "note: base $BASE not found, nothing counts as landed" >&2

HERE="$(/usr/bin/git rev-parse --show-toplevel 2>/dev/null || true)"
[ -n "$HERE" ] && HERE="$(cd -P "$HERE" && pwd -P)"

mtime() { stat -f %m "$1" 2>/dev/null || stat -c %Y "$1" 2>/dev/null; }
fmt() { date -r "$1" '+%Y-%m-%d' 2>/dev/null || date -d "@$1" '+%Y-%m-%d' 2>/dev/null; }

# Working directories of all running processes, resolved (a worktree is in use when one is in it).
# Without lsof we cannot tell, so every worktree is kept.
CWDS=(); NOLSOF=0
if command -v lsof >/dev/null 2>&1; then
  while IFS= read -r c; do
    [ -n "$c" ] || continue
    CWDS+=("$(cd -P "$c" 2>/dev/null && pwd -P || echo "$c")")
  done < <(lsof -a -d cwd -Fn 2>/dev/null | sed -n 's/^n//p' | sort -u)
  # This script's own cwd must show up, else lsof gave no usable output (denied, sandboxed, crashed).
  me="$(pwd -P)"; seen=0
  for c in ${CWDS[@]+"${CWDS[@]}"}; do [ "$c" = "$me" ] && seen=1; done
  if [ "$seen" = 0 ]; then
    NOLSOF=1
    echo "note: lsof gave no usable output, cannot check for running processes: keeping every worktree" >&2
  fi
else
  NOLSOF=1
  echo "note: lsof not found, cannot check for running processes: keeping every worktree" >&2
fi

# Parse the porcelain list into parallel arrays (the first block is the main checkout).
WT=(); BR=(); LK=(); PR=(); MAIN=""
path=""; br=""; lk=0; pr=0; n=0
flush() {
  if [ -n "$path" ]; then
    if [ "$n" = 0 ]; then MAIN="$path"; fi
    if [ "$n" -gt 0 ]; then WT+=("$path"); BR+=("$br"); LK+=("$lk"); PR+=("$pr"); fi
    n=$((n + 1))
  fi
  path=""; br=""; lk=0; pr=0
}
while IFS= read -r line; do
  case "$line" in
    "worktree "*) path="${line#worktree }" ;;
    "branch "*) br="${line#branch refs/heads/}" ;;
    locked*) lk=1 ;;
    prunable*) pr=1 ;;
    "") flush ;;
  esac
done < <(g worktree list --porcelain; echo)

# Is the HEAD of worktree $1 in the base? Sets ANCESTOR=1 when its commits are, else
# succeeds too when merging it would not change the base (squash or rebase merge).
# A conflict, an unknown base or a git without merge-tree --write-tree (< 2.38) means no.
landed() {
  local tree
  ANCESTOR=0
  [ -n "$BASE_SHA" ] || return 1
  if /usr/bin/git -C "$1" merge-base --is-ancestor HEAD "$BASE_SHA" 2>/dev/null; then ANCESTOR=1; return 0; fi
  tree="$(/usr/bin/git -C "$1" merge-tree --write-tree "$BASE_SHA" HEAD 2>/dev/null)" || return 1
  [ "$tree" = "$(g rev-parse "$BASE_SHA^{tree}")" ]
}

# Sets VERDICT, REASON, LAST for worktree index $1.
classify() {
  local i="$1" p="${WT[$1]}" b="${BR[$1]}" gd ts t f out rp c done_ unpushed
  VERDICT=keep; REASON=""; LAST="-"; SUB=0
  if [ ! -d "$p" ]; then
    if [ "${PR[$i]}" = 1 ]; then VERDICT=remove; REASON="directory missing"; else REASON="directory missing, not prunable"; fi
    return
  fi
  gd="$(/usr/bin/git -C "$p" rev-parse --absolute-git-dir 2>/dev/null)"
  ts=0
  for f in index HEAD logs/HEAD; do
    t="$(mtime "$gd/$f")"
    [ -n "$t" ] && [ "$t" -gt "$ts" ] && ts="$t"
  done
  [ "$ts" -gt 0 ] && LAST="$(fmt "$ts")"
  case "$p" in "$MAIN"/.claude/worktrees/*)
    case "$b" in claude/*) VERDICT=app; REASON="desktop app session, archive it in the app"; return ;; esac ;;
  esac
  if [ "$p" = "$HERE" ]; then REASON="current worktree"; return; fi
  if [ "${LK[$i]}" = 1 ]; then REASON="locked"; return; fi
  if [ "$NOLSOF" = 1 ]; then REASON="lsof unavailable, cannot check running processes"; return; fi
  rp="$(cd -P "$p" 2>/dev/null && pwd -P || echo "$p")"
  for c in ${CWDS[@]+"${CWDS[@]}"}; do
    if [ "$c" = "$rp" ] || [[ "$c" == "$rp"/* ]]; then REASON="in use by a running process"; return; fi
  done
  out="$(/usr/bin/git -C "$p" status --porcelain 2>/dev/null | head -n 1)"
  if [ -n "$out" ]; then REASON="dirty"; return; fi
  done_=0; landed "$p" && done_=1
  unpushed="$(/usr/bin/git -C "$p" rev-list HEAD --not --remotes 2>/dev/null | head -n 1)"
  # Landed commits are safe in the base, and a branch keeps its own. A detached HEAD
  # that only matches by content has nothing else holding its commits.
  if [ -n "$unpushed" ] && { [ "$done_" = 0 ] || { [ -z "$b" ] && [ "$ANCESTOR" = 0 ]; }; }; then
    REASON="unpushed commits"; return
  fi
  if [ "$done_" = 0 ] && [ "$DROPPED" = 0 ]; then REASON="not landed"; return; fi
  if /usr/bin/git -C "$p" submodule status --recursive 2>/dev/null | grep -q '^[^-]'; then
    SUB=1
    if ! /usr/bin/git -C "$p" submodule foreach --quiet --recursive \
      'test -z "$(/usr/bin/git status --porcelain)" && test -z "$(/usr/bin/git rev-list HEAD --not --remotes | head -n 1)"' >/dev/null 2>&1; then
      REASON="submodule dirty or unpushed"; return
    fi
  fi
  if [ "$ts" -gt 0 ] && [ $(( $(date +%s) - ts )) -lt $(( MINAGE * 3600 )) ]; then
    REASON="recent (under ${MINAGE}h)"; return
  fi
  VERDICT=remove
  if [ "$done_" = 1 ]; then REASON="clean, landed"; else REASON="clean, pushed, dropped"; fi
}

if [ "$APPLY" = 0 ]; then
  nr=0; nk=0; na=0
  i=0
  while [ "$i" -lt "${#WT[@]}" ]; do
    classify "$i"
    extra=""
    if [ "$VERDICT" = remove ] && [ "$SIZES" = 1 ] && [ -d "${WT[$i]}" ]; then
      extra=" size=$(du -sh "${WT[$i]}" 2>/dev/null | cut -f1)"
    fi
    printf '%s\t%s\t%s\t%s\t%s%s\n' "$VERDICT" "${WT[$i]}" "${BR[$i]:-(detached)}" "$LAST" "$REASON" "$extra"
    case "$VERDICT" in remove) nr=$((nr + 1)) ;; app) na=$((na + 1)) ;; *) nk=$((nk + 1)) ;; esac
    i=$((i + 1))
  done
  echo "base=$BASE remove=$nr keep=$nk app=$na"
  exit 0
fi

[ "${#PATHS[@]}" -gt 0 ] || { echo "--apply needs worktree paths" >&2; exit 2; }
rc=0
for want in "${PATHS[@]}"; do
  want_abs="$(cd -P "$want" 2>/dev/null && pwd -P || echo "$want")"
  idx=-1; i=0
  while [ "$i" -lt "${#WT[@]}" ]; do
    [ "${WT[$i]}" = "$want_abs" ] && idx=$i
    i=$((i + 1))
  done
  if [ "$idx" -lt 0 ]; then echo "refused  $want: not a linked worktree of this repo"; rc=1; continue; fi
  classify "$idx"
  if [ "$VERDICT" != remove ]; then echo "refused  $want: $VERDICT ($REASON)"; rc=1; continue; fi
  b="${BR[$idx]}"
  if [ -d "$want_abs" ]; then
    # git refuses to remove a worktree with initialized submodules without --force.
    # Reached only after the worktree and every submodule passed all checks above.
    ff=""; [ "$SUB" = 1 ] && ff="--force"
    if ! g worktree remove $ff "$want_abs"; then
      echo "refused  $want: git worktree remove failed"; rc=1; continue
    fi
  fi
  g worktree prune
  echo "removed  $want"
  if [ -n "$b" ] && g merge-base --is-ancestor "refs/heads/$b" "$BASE" 2>/dev/null; then
    g branch -d "$b" >/dev/null 2>&1 && echo "deleted branch $b" || echo "kept branch $b (git branch -d refused)"
  elif [ -n "$b" ]; then
    echo "kept branch $b (not merged into $BASE)"
  fi
done
g worktree prune
exit $rc
