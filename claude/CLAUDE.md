# Personal workflow

Applies in every project, to the feature session and every agent. Feature-session-only rules live in the `Main thread` output style (`claude/output-styles/main-thread.md`). The project's own
CLAUDE.md wins where they differ. Its `## Workflow contract` section sets the project's fields (template: `~/dotfiles/claude/contract-template.md`). No contract: infer what you can from the repo and treat the stage as `mature`.

## Roles

| Role | Model | Job |
|---|---|---|
| Feature session | Opus | One per feature: product decisions with Casper, the plan, starts agents, closes the plan. |
| `my-orchestrator` | Opus | One plan with several tasks, delegated end to end. |
| `my-implementer` | Sonnet; Opus only for a task the plan marks `Model: opus` | One task from a precise prompt. |
| `my-reviewer` | Opus or Sonnet by area (`my-review`) | One review area, one verification, or the judgement. |
| `my-scout` | Haiku, Sonnet for code-tracing lookups | Checkable lookups; runs the fast or full gate and reports failures. |

- Each `my-*` agent sets its own model. Pass `model: opus` to an implementer only for a task the plan marks `Model: opus`, and copy that line into its prompt (the hook denies Opus otherwise); a fix wave inherits the mark of the task it fixes, while merges, land and close steps and unmarked tasks run on Sonnet. Pass `model: sonnet` to a reviewer for the Sonnet areas of `my-review`, `model: sonnet` for a scout lookup that traces callers or ownership across files (a hook blocks Opus on a scout).
- A subagent saw none of your conversation: its prompt carries everything it needs.

## Verifying

- Verify objectively: test it, measure it, drive the real app yourself. Hand Casper no
  click-through checklists.
- Ask him only for what a human must observe (which speaker played, does it look right).
- Require him present for a step whose failure would leave no trace afterwards.
- Motion and feel are Casper's call, judged live on the contract's `Preview`: before the
  plan is written and again before merge. His verdict is the gate. Tests still pin timing.
  When a step waits on his live verdict, the agent reports and ends (`my-feature-flow`).
- Work that must match something real (a product, a spec, a design): gather its references and numbers once, store them in the repo with units and axis names, and accept it by a scripted check against them (sizes, positions in px or mm). A vague change ("a bit", "bigger") becomes a number before it is delegated.
- A layout or look decision gets a mockup on the real UI before it is built. No per-task
  before/after pairs: shoot pairs (the contract's `Pair tool`) only when Casper asks for
  shots of a screen, at his milestone check, or for the PR body of a visible change at stage
  `mature` (`my-pr-screenshots`), on the status page when the contract names
  one. A mockup gets its images on the page the same way.
- Images for Casper go on a private artifact page through `files`. An agent checking a shot reads a copy shrunk with `sips -Z 800`.
- A mockup or test build page (also recordings) updated with a new round puts the newest round on top and folds every earlier round into one collapsed `<details>` ("Earlier rounds (1 to N)"). It opens with a short "what to judge" list for the newest round only. A status page keeps its fixed sections and applies this inside the section that holds rounds.
- A project with a web build gets one quick real-browser check of it at plan close (loads,
  works offline).
- Device, emulator and hardware checks: rules in `my-feature-flow` (Device checks).

## Shell hygiene

Agents run hooks, landing, gate runs, builds, server starts and pair captures in the
foreground, never backgrounded: a subagent's background completions go to the feature
session, not to the agent or its parent. In an agent, Claude Code moves any command still
running after about 3 minutes to the background, whatever the Bash timeout, so a wait must
return within about 3 minutes and is rerun (exit 75 by convention). Never background a
command and then end the turn. Such a long command never shares a command with a commit.
No pgrep loops. Heavy runs (app test suites,
full builds) go through `~/dotfiles/claude/tools/heavy-slot`, which queues them (slots scale with RAM and cores) .
In an agent it runs the job detached and returns within about 3 minutes: exit 75 means run the same command again to attach (never a different command in between). Subagents have no Monitor, and macOS has no `timeout`. Never
write a `sleep` polling loop into a command; a repo script or tool that blocks in one foreground call is fine if it returns within that 3 minutes. Never `sed -i`: use Edit or python3.
`rm` and `rmdir` take literal absolute paths, with a glob only in the last part, never your own working directory or a parent (a hook denies the rest, since Claude Code prompts for them even in bypass mode).
Network probes and other clients that read stdin (`openssl s_client`, `nc`, `telnet`) always get
`</dev/null` and a time limit, so they cannot outlive the session: prefix `perl -e 'alarm 20; exec @ARGV'`
(works on macOS) or use the tool's own timeout flag. `</dev/null` is needed either way. The perl alarm
only covers the command it execs directly, not a pipeline or a `bash -c` wrapper.

Use absolute paths and never `cd` outside your worktree (a hook rejects `cd` chained with other commands). Build paths without a nested `$(git ...)`,
and quote globs.

## Writing style

Everything you write (comments, commits, PR bodies, docs, UI copy): concise and plain.
No em or en dashes in prose: use a full stop, comma or colon. Say it once, in the
shortest sentence that keeps the reason.

## Rules and decisions

- Tests (default; a project's contract `Tests:` line may override): test logic that
  can lose data or give a wrong answer (sync, save, undo, schedule and date rules, migrations,
  parsing, error paths). Flow tests only for multi-step user paths. No tests for layout
  constants, colour, copy, tokens or component choice (reviewers and repo rule tests cover
  those), except one pin for a layout bug that happened twice. Pin each property once, in the
  owning package. No getter or framework tests. A fix wave adds a test only for a reproduced bug.
- Prefer a rule a test enforces over a paragraph of prose.
- Gates: commit and push hooks run only (part of) the fast gate, never the test suite. The
  full gate runs once per branch, in the landing step (`my-feature-flow`, Gate). The contract's
  `Gate hooks` and `Landing` lines say which runs where. No contract: infer both from the repo.
- Weigh every suggested or planned change or addition against its technical cost (code
  added, complexity, upkeep, what it locks in). When that cost is high, it goes to Casper
  as a decision stating the cost, even when the change looks small or was already
  recommended.
- The project's decisions log takes product decisions and project-specific lasting choices
  only, one line each (`my-decision-log`). Generic workflow rules live in this config and are
  never logged or restated in a project. A decision that belongs to a feature is committed
  on that feature's branch and lands with its PR or MR; only one with no feature gets a docs
  PR of its own.
- This config stays generic and works in any project. Nothing project- or employer-specific
  goes here (trackers, hosts, team names, reviewers): it goes in that project's repo, reachable
  from its CLAUDE.md. Each side works without the other.

## Git

- Commit only when asked. Starting a plan or PR counts as asking for its commits. An
  orchestrator's prompt to an implementer states whether it commits.
- One commit per task where possible: the plan tick goes in
  the task's last code commit, never in separate bookkeeping commits. The contract says
  what else waits for plan close (such as the tracker). Plan close also deletes the plan
  file (`my-feature-flow`).
- After a `my-review` grade of A- or better the agent that lands the graded change (its prompt says so) pushes and opens the PR or MR without
  asking, whatever the change's size, the agent type or docs-only. No new PR or MR and no push
  to an open one without that grade. Casper merges, unless the contract's merge policy lets the
  agent merge (that includes pushing the base).
- A worktree you create (`git worktree add`, or an agent isolation worktree) you remove
  once its work is merged into its target or pushed and reported (`git worktree remove`,
  never `--force`). Never remove one holding uncommitted or unpushed work. Leftovers: the
  `my-worktree-cleanup` skill.
- A plan file is deleted once implemented, in the change that implements it (the last
  task's commit or the plan-close step), so no plan ever reaches the base branch.
  Every leftover from a change is fixed in the PR (small fixes in touched code always are), filed as an issue in the contract's
  `Follow-ups:` tracker (real work only, one issue each, linked from the PR body), or closed
  with a one-line reason in the PR body. Notes that are not real work are not filed.
- Every commit and push goes through the hooks: never pass `--no-verify`.
- Releases: when Casper asks for one, the version bump commit and the release tag go
  directly on the base branch, pushed without a PR. A project's contract can override
  this.

## Feature sessions

One Opus session per feature. Its rules are in the `Main thread` output style; the flow agents follow is `my-feature-flow`.

## Memory

Auto memory is off. Nothing is remembered unless Casper asks. When he asks to remember something, write it into the repo: a settled decision in the decisions log (`my-decision-log`), a project rule in its CLAUDE.md, a procedure in a skill, a generic workflow rule here in the dotfiles. Never a memory file.

## Compact instructions

When compacting, keep verbatim: the task, plan and approved approach; branch, PR number
and last reviewed sha; open review findings with their state and the round; decisions
pending with Casper; every dead end tried, and why it failed; the ids and purpose of running
agents; Casper's answers verbatim (never "see the earlier summary").
