---
name: my-feature-flow
description: Take a change from branch to merge or open PR or MR, in any project, by its Workflow contract. Use when starting feature or fix work, when work on a ticket begins, when taking a change to a PR or MR, or when asked what still has to happen before a change lands.
---

# Branch to PR or MR

The feature session (one Opus session per feature, rules in the `Main thread` output style) runs this flow. Size picks who does the work (this is the one place that says so). A single-task feature or a look-and-feel loop: it starts a
`my-implementer` that does the task and lands it, then a `my-reviewer` (`my-review`),
with no orchestrator. A plan with several tasks: it starts a `my-orchestrator`, which runs
these steps and delegates each one (gate runs, rebases and tracker edits included). Read the
project's `## Workflow contract` first: its stage picks the path in step 6.

Agent descriptions follow the rule in `my-orchestrator`.

## Roles

| Role | Model | Job |
|---|---|---|
| Feature session | Opus | One per feature: product decisions with Casper, the plan, starts agents, closes the plan. |
| `my-orchestrator` | Opus | One plan with several tasks, delegated end to end. |
| `my-implementer` | Sonnet; Opus only for a task the plan marks `Model: opus` | One task from a precise prompt. |
| `my-reviewer` | Opus or Sonnet by area (`my-review`) | One review area, one verification, or the judgement. |
| `my-scout` | Haiku, Sonnet for code-tracing lookups | Checkable lookups; runs the fast or full gate (prompt names the contract's command) and reports failures. |

- Each `my-*` agent sets its own model. Pass `model: opus` to an implementer only for a task the plan marks `Model: opus`, and copy that line into its prompt (the hook denies Opus otherwise); a fix wave inherits the mark of the task it fixes, while merges, land and close steps and unmarked tasks run on Sonnet. Pass `model: sonnet` to a reviewer for the Sonnet areas of `my-review`, `model: sonnet` for a scout lookup that traces callers or ownership across files (a hook blocks Opus on a scout).
- A subagent saw none of your conversation: its prompt carries everything it needs.

## Git rules

- After a `my-review` grade of A- or better the agent that lands the graded change (its prompt says so) pushes and opens the PR or MR without
  asking, whatever the change's size, the agent type or docs-only. No new PR or MR and no push
  to an open one without that grade. Casper merges, unless the contract's merge policy lets the
  agent merge (that includes pushing the base).
- A worktree you create (`git worktree add`, or an agent isolation worktree) you remove
  once its work is merged into its target or its branch is dropped (`git worktree remove`,
  never `--force`). Never remove one holding uncommitted or unpushed work. Leftovers: the
  `my-worktree-cleanup` skill.
- A plan file is deleted once implemented, in the change that implements it (the last
  task's commit or the plan-close step), so no plan ever reaches the base branch. Before it
  is deleted, each unanswered default is copied into the report's For you line and the PR or MR
  description, when there is one.
- Every leftover from a change is fixed in the PR (small fixes in touched code always are), filed as an issue in the contract's
  `Follow-ups:` tracker (one issue each, linked from the PR body), or closed
  with a one-line reason in the PR body. File only what a user would notice in a state that
  really occurs, possible data loss, a security risk or a waived major.
- A fix's PR or MR body says whether it adds or removes a special case, or neither. Adding one
  needs Casper's OK first (a recorded default is not an OK), unless it prevents data loss, a
  security risk, a wrong result, a crash or a hang.
- Releases: when Casper asks for one, the version bump commit and the release tag go
  directly on the base branch, pushed without a PR. A project's contract can override
  this.

## 1. Branch off the base

Work continues on the plan's feature branch, where `docs/plans/<feature>.md` lives until
plan close. Task branches or worktrees are cut from the feature branch and merge into it; the
feature branch merges to the base at plan close, with the plan file deleted.
The commands below apply only when no branch exists yet.

```bash
git -C <repo> fetch origin <base>
git -C <repo> switch -c <type>/<slug> origin/<base>
git -C <repo> branch --unset-upstream
```

The last line keeps a bare `git push` off the base branch.

## 2. Plan

Read the ticket (the contract says how). Write a lean plan: per task the goal, files,
interfaces (signatures), test names with what each asserts, acceptance. Never full code.
A `my-scout` gathers what you need to know about the code.

- A new screen or changed layout (a layout decision): a mockup on the real UI (the
  actual app with only the asked change, the current look beside it) goes up for approval
  before it is built.
- A task about motion or feel carries Casper's verdict from a live check on the contract's
  `Preview`; without it the task waits, and the orchestrator stops and reports (it does
  not stay alive waiting). The feature session resumes with a fresh agent that reads the plan file. This
  holds between preview rounds too: report and end, the session hands the verdict to a fresh
  agent.
- Product questions go up to the feature session as `my-orchestrator` says; a changed answer becomes a
  follow-up task. Rulings, defaults and open questions go in the plan file.
- A big change (new screen, data model change) waits for Casper's approval of the plan.
- A task with a high technical cost (see the cost rule in `CLAUDE.md`) goes to Casper as a decision before the plan is final.

Before implementation:

- **Preflight.** Check every task's files and interfaces against the base, read only, and
  record each adaptation or conflict in the plan file with its cost if wrong. An
  implementer reusing a preflight commit checks `git diff <base>` for deletions outside
  the task: preflight commits lag the base and would undo merged review fixes.
- **UI task check**, written in the plan: the user goal in one sentence; everything the
  task lets the user create is usable within the task; for each spec or decision
  instruction, what the user sees and does (if it reads oddly, ask Casper); the states
  (empty, loading, error, long, scrolled, saving) and their transitions, each with an
  animation note; the shared components used (a new one needs a reason).

Split any task expected to take over about 45 minutes at planning time. Scope each implementer task to finish under about 100k tokens: one concern, relevant files named in the prompt. Pieces split from one change share one review and one full gate per branch.

Questions for Casper are raised here, in preflight. Dependent tasks wait; a default with
its cost goes in the plan file.

**Plan review**, for every plan including 1 to 2 task plans. Before the plan ships, a clean `my-reviewer` reads the draft with the spec and
decisions log and lists every question an implementer would still have to ask, and every special case the plan adds, with any simpler or existing rule that avoids it. The feature
session answers each with Casper or records a default.

**Required plan sections:** scope in and out (scope includes small fixes found in the code the change already touches; only unrelated or large finds are follow-ups); acceptance tests per task; a task for protocol, sync, migration or security work carries `Model: opus` (the model rule under Roles applies); every open question
with Casper's answer or a stated default; "decide yourself" rules for small details; per look
check, the device it needs (web, emulator, phone). Look and feel is signed off before
shipping (mockup on the real UI; a test APK for blur, motion or insets). A worker hitting
something unsettled takes the plan's default and lists it in its report; it stops only for a
real product decision.

Done when every task has files, interfaces, test names and acceptance, and the review's questions are answered.

## 3. Implement

One `my-implementer` per task, tests first. The prompt states whether it commits. Tasks run in parallel only when their files
are disjoint, and each parallel task gets its own worktree: the `my-implementer`'s prompt names the exact
path and it works only there.

## 4. Gate

This section owns gate placement. The contract's fast gate is green before each review, and the review cites that result.
While iterating, an implementer runs only the touched files' tests. The full gate runs
once per branch, in the landing step before the PR, MR or merge, never per task, branch
merge or fix wave. A red full gate grades F in the final review.

## 5. Review

Commit, then run `my-review` until it passes or round 2 ends (a third round only as `my-review` Rounds allows). Fixes go to a fresh
implementer and are committed before the next round. The implementer that did the task, or the last fix wave, lands its
own commit (step 6; after a whole-branch review see `my-orchestrator`): no separate land, publish, merge or PR-only agents. Version bump commits get no review.
A fix after a failed land is a fix wave (gets the review rules) only if it changes more than the failing test.

## 6. Land

**mvp**: no changelog, PR screenshots or release steps. After the review passes, merge to
the base if the merge policy allows (through the contract's landing step when it has one),
push. Run the full gate once first.

**Plan close** is light (on the single-task path the landing implementer does it in its
landing call and the session only reports): delete the plan file (leftovers follow Git rules), point the tracker at what is next, run the
contract's `Cleanup` command (with none, remove the task's own worktrees and merged
branches, with `my-worktree-cleanup`'s script). The same cleanup follows a standalone change.
Stop what the feature itself used: release its leases (`~/dotfiles/claude/tools/lease android|ios|orb release <owner>`)
and stop dev servers and flutter/dart processes. Never `xcrun simctl shutdown all`: it stops simulators other agents hold. Never stop a Claude session or remote-control process: SIGTERM makes claude
archive the session on claude.ai and delete its worktree. Closing a session is Casper's call
(archive on claude.ai).

**Milestone close** (the contract's milestone, or Casper's call) is the heavy one: the
contract's full gate once, when the branch lands, before the PR, MR or merge; the full status rewrite;
a review over the whole milestone per `my-review`. A plan that touched sync, data or
security also gets a closing review at its own close; other plans get none (the zoom-out review in `my-review` is separate).

**mature**:
1. Changelog entry, when the project keeps one (one line).
2. A change with a visible UI result ships before/after screenshots in the PR or MR body, shot once at the final reviewed head, per `my-pr-screenshots` (captured with the contract's `Pair tool`).
3. Rebase on the base and run the full gate once, before the PR or MR. This is the last rebase.
4. After a `my-review` grade of A- or better, push and open the PR or MR without asking. A stacked PR or MR names its base PR at the top of its body; the base merges first, then the stacked one is retargeted to the base branch.
   Its description ends with a "Local review" section from the `my-review` Report: the grade per round, each blocker, major and minor with how it closed (fixed, waived, kept on purpose with reason, or the issue filed for it), and what was not done (device test, full gate parts not run).
5. After posting: sync by merging the base in, never force-push. New commits get a
   round-2 review.
6. Casper merges. Releases follow the Releases rule under Git rules, never on the branch.

## Device checks

Web build or goldens first. The emulator only for what web cannot show (blur, insets, tablet
metrics, native behaviour), only inside an agent, only through
`~/dotfiles/claude/tools/lease android` (acquire prints the serial; exit 75 = busy, run again), always
`-d <serial>`, released when done. The iOS Simulator the same way through `lease ios` (acquire prints the
UDID). Never boot an emulator or simulator any other way.
An OrbStack machine only through `~/dotfiles/claude/tools/lease orb` (`--machine`, default `flt`; it leases the machine, not the engine). Scripts use `lease <resource> run <name> -- <cmd>`.
Agents acquire with an owner unique to the agent (worktree or task name, never a shared word) and release when done.

Hardware and live-device work runs in an agent, never hands-on in the feature session. The
agent asks the session through its final report; the session relays to Casper and resumes the
agent with SendMessage. Casper can pre-approve a class of live writes; the session puts those
in the agent prompt so not every write needs its own confirm.

## 7. Report

The completion report, in the format `my-orchestrator` defines.
