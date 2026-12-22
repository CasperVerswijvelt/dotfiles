---
name: my-retro
description: Retrospective on Claude Code sessions, measured from the transcripts. Use for "retro", "retrospective", "why was that slow", "why was that expensive", "what did that session cost".
---

# Retro

Input: session ids, or "last N sessions" of a project. Output: an HTML page link and the
top 3 findings.

## Log folder

The logs live outside dotfiles. Read the folder's path first: one line in
`~/.config/dotfiles/retro-log-dir` (a leading `~` is allowed). If that file is missing, empty or
points to no existing folder, ask Casper where to log and offer to write the file. Below,
`<log dir>` is that folder. Create a missing log file with its header:

- `catches.md`: what the checks caught. Severity: blocker, major, minor. Only real catches
  count (a confirmed bug or rule break, not a style nit). Classes: each review area, plan-close
  review, live check, goldens, UI pairs, gate, and any other named check.
  - `## Caught`: date, project, class, what it caught, severity.
  - `## Escaped` (bugs found later that an existing or removed check would have caught): date
    found, project, bug, found by, check that would have caught it, check state (existing /
    removed).
- `fix-ledger.md`: process fixes and their predictions, one ledger for all projects. Status:
  open, worked, no effect, worse, too little data, kept, removed <date>, superseded <date>,
  retired <date>. Rows ending in the last three move to the Archive table.
  - Main table, and `## Archive` with the same columns: id, date, project, change, commits,
    prediction (metric, direction, size), status, evidence.
  - `## Casper's signal`: date of retro, project, round / check, items.
- `retro-log.md`: one table, one row per retro, with the columns of step 8.

Commit changes to these files in the log folder's repo, never in dotfiles.

1. **Measure.** Run from the project's directory and write the JSON to the scratchpad:
   `python3 "$(realpath <skill dir>/../../tools/retro/retro.py)" --json <out.json> <session ids>`
   (`<skill dir>` is this skill's directory, a symlink into the repo, hence `realpath`).
   The project dir defaults to `~/.claude/projects/<slug>`, the cwd's absolute path with
   `/` replaced by `-`; `--project-dir` overrides it. Prefer explicit session ids (or
   `.jsonl` paths). `--last N` takes the newest transcripts by mtime, which includes the
   session running the retro: use `--last N+1` and drop the current session, whose id is
   in the scratchpad path (`.../<project-slug>/<session-id>/scratchpad`). `--help` lists the rest.
   The JSON has `per_task` (cost, orchestrator wakes, gate minutes, review rounds per landed
   task, from the repo's `<plan> Task <n>:` commits in the window); `--tasks N` overrides the
   count, `--repo` the repo.
2. **Plan vs landed.** One `my-scout` reads the plan file and `git log` for the
   window and reports what landed against what was planned. It also counts the items in
   Casper's feedback rounds and milestone checks in the window (the project's roadmap and
   plans, e.g. "Feedback round" plans) and lists them per round.
3. **Review the ledger.** For every `open` row in `<log dir>/fix-ledger.md`
   (and any "too little data"), compare its prediction with this retro's numbers and set the
   status (worked, no effect, worse, too little data) with evidence: retro dates and
   numbers. A "worse" row goes to Casper as a question on the page's findings and in the feature session's
   Needs you, with the revert as one option. Never revert on your own. Append Casper's items
   per round to the ledger's "Casper's signal" table.
4. **Incidents.** One `my-reviewer` checks the transcripts and the JSON for each pattern,
   with timestamps and minutes lost:
   - stall: an agent backgrounded a command and ended its turn, or an orchestrator ended "waiting"
   - interim notifications relayed to Casper
   - queued SendMessage splitting one piece of work
   - duplicate gate runs: hook plus land plus reviewer re-runs, full checks on docs-only changes
   - UI capture re-shoots
5. **Value at this stage.** Measuring waste is not enough: ask whether each activity is
   worth doing now. One `my-reviewer` groups `agents` in the JSON into activity classes by
   `role` and `description` (implementation, each review area and verifier, fix waves,
   gates, landing, and the project's verification activities as named in its CLAUDE.md or
   contract, e.g. UI capture, goldens, live checks), summing `wall`, `cost_usd` and `time`. For each class it reads what it caught
   in the plan file, review findings, fix waves, capture notes and live check
   results, and classifies each catch as confirmed real bug, minor, or nothing. Verdict per
   class: keep, slim, cut or replace. The yardstick is the project's stated priorities: the
   contract `Stage:` line in its CLAUDE.md and the criteria in its decisions log. Output a
   table (activity / time / cost / caught / verdict), then concrete proposals, each with
   the time and cost saved per plan. Read `<log dir>/catches.md` first:
   a class with repeated real catches is marked keep and is not proposed for cutting without
   evidence; a removed check listed under Escaped is proposed for restoring. The reviewer
   then appends this retro's catches and escapes (bugs found later by Casper, a later plan
   or the live app, with the check that would have caught them) to that file.
6. **Rank** findings by measured cost (minutes, dollars). Each gets one concrete fix and
   the file it changes. Propose removals before additions: a rule that did not work, or
   whose ledger row says "worse" or "no effect", is removed from the files that carry it.
   A retro adds no new rule by default; an addition needs measured cost and a prediction.
7. **Publish** an HTML page with the Artifact tool (load `artifact-design` first):
   summary, time and tokens by role, the value table, progress vs plan, ranked findings, main-thread turns
   that needed Casper, and a trend section: per-task metrics across the retro-log rows and
   every ledger row with its status.
8. **Log** one row in `<log dir>/retro-log.md`: date, project,
   sessions, wall, cost, gate minutes, agents, tasks, cost/task, wakes/task, gate min/task,
   review rounds/task (n/a if not measurable). From the JSON: wall = sum of `wall` over
   agents with `role` "main"; cost = `totals.cost` (if an agent's `cost_usd` is null for an
   unpriced model, log the priced subtotal with a `+` suffix); gate minutes =
   `totals.time` gate + land + goldens, seconds / 60; agents = `len(agents)`; the per-task columns come from `per_task`.
   For each process fix applied after this retro, whoever applies it adds a row to
   `<log dir>/fix-ledger.md`: id, date, project, change, the fix's commit sha, a prediction naming
   its metric, direction and size, status `open`. The row is committed in the log folder's repo,
   after the fix's commit.

## What an audit optimises

Wall time and Casper's attention come first: look for gains in minutes to a landed plan and in
the turns Casper has to spend. Tokens come second: cut them where that keeps efficiency, and
say so when a gain costs tokens. The quality bar stays fixed: code that works as expected, is
robust, maintainable and extendable. Rate each cut against that bar as well as its cost.
Casper believes Opus is needed where it is kept: challenge that when evidence says otherwise,
and say plainly when there is no evidence either way.

## Quota yardstick

Report per retro: rate-limit hits (target 0, with the agents they
killed), wall time per task, Casper's turns per plan, and weekly usage as a share of the plan
limit when it is visible. Dollars are API-priced and only rank where time goes.

## Known limits

Say these on the page, and fix them when iterating.
- Agent time is summed, so parallel agents overlap and it exceeds wall time.
- Failed hook runs are undercounted: detection needs `is_error` or an "Exit code" prefix.
  One run reported 0 failures where the transcripts showed 3.
- Per-task numbers need task commits named `<plan> Task <n>:`; other repos pass `--tasks N`.
  Review rounds are a proxy (1 + "review fixes" commits per task): reviewer agents are not
  tagged by round. Orchestrator wakes count starts, resumes and notifications.
- Gate minutes per task include gate time of agents running in parallel, so they can exceed
  wall time.
- Interim notifications are not tagged in the JSON, so the reviewer finds them by reading.
