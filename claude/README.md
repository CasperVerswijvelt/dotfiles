# How I use the Claude workflow

A guide for me. The rules themselves are in `CLAUDE.md`, the skills and the agents; this
only shows how they fit.

## Setup

One Opus **feature session** per feature (I run several at once). It discusses the feature
with me, may read code and mock it up, gets a plan review, ships the plan, then starts the
agents itself: `my-implementer` for one task, `my-reviewer` to review it, `my-scout` for
lookups and gate runs, `my-orchestrator` only for a plan with several tasks (size rule: `my-feature-flow`). It answers their
questions with me and closes the plan. It talks to me about product questions only.

## Flow

```mermaid
flowchart TD
    C[Casper]
    P[Feature session: discuss, mockup]
    V[Plan review by a clean my-reviewer]
    S["Ship the plan: commit and push on the feature branch"]
    I[my-implementer<br/>or my-orchestrator for a multi-task plan]
    R[my-reviewer]
    X[Fix, then re-check]
    L[Land on base branch, close the plan]
    O[Short report to Casper]

    C -->|"Feature session: idea"| P
    P --> V --> S --> I --> R
    R -->|minors only| L
    R -->|majors| X --> R
    L --> O --> C
    C -.->|product answers, feel verdicts| P
```

## What I type

| Prompt | What happens |
|---|---|
| `Feature session: <idea>` | Not a keyword. I open a new session and say this; it follows the `Main thread` output style. |
| `Ship the plan` | The session writes `docs/plans/<feature>.md`, commits and pushes it on the feature branch, then starts the agents itself. |
| `Fix: <what>` | Not a keyword. A small fix asked directly of a session; it goes to an implementer with no plan. |
| `continue` | Not a trigger in this repo. A project's contract or tracker may define it. A session that is told to continue reads the project's tracker and plans folder (a plan still there is not yet implemented) and resumes. |
| `audit` | Triggers `my-repo-audit` when I ask for an audit or health check, of the repo or a feature branch. Plan and decisions only, no code. |
| `retro` | Triggers `my-retro` (also "why was that slow or expensive"). Gives an HTML page from the transcripts. |
| `go over open items` | Triggers `my-open-items` (also `/my-open-items`, "what needs me"). One question at a time. The session also starts it itself (`Main thread` output style). |

Other skills fire on their own descriptions: `my-feature-flow` (starting a change), `my-review`
(reviews), `my-decision-log` (a settled decision), `my-consistency-sweep` (on request), `my-worktree-cleanup` (stale worktrees: list, then remove the ones I approve).
`my-workspace-setup` (new account, missing connector, trimming startup context) lists what to connect
and what to turn off. `claude/scripts/tool-usage.py` counts MCP and skill calls over the last N days.
`claude/scripts/agent-guard.py` is a PreToolUse hook that denies Opus on `my-scout`, denies Opus on `my-implementer` unless the prompt carries the plan's `Model: opus` line, and denies the costly built-in agent types (`general-purpose`, `claude`, `Explore`, `Plan`, or none given), naming the `my-*` replacement.

`claude/scripts/bash-guard.py` is a PreToolUse hook on Bash. It denies `cd`/`pushd` followed by more commands, and allows `rm` without a prompt when every target is an absolute path inside an agent worktree or the claude tmp dir. Everything else passes through.

## What lives where

| Dotfiles (generic, this repo) | Project repo |
|---|---|
| Rules every agent needs: `claude/CLAUDE.md`; roles and git rules: `claude/skills/my-feature-flow`; feature-session rules: `claude/output-styles/main-thread.md` | The `## Workflow contract` in its `CLAUDE.md` |
| Skills `my-*` and agents `my-*` | Gate and land scripts, git hooks |
| Retro tools: `claude/tools/retro` (its logs live outside dotfiles: `~/.config/dotfiles/retro-log-dir` names the folder) | Plans, tracker or status file |
| Contract template: `claude/contract-template.md` | Decisions log, review rubric |
| Run cap: `claude/tools/heavy-slot` (heavy runs machine-wide, slots from RAM and performance cores, `HEAVY_SLOTS` overrides; extra fast slots, `HEAVY_FAST_SLOTS`, for commands whose logged runs are all short; detached job plus attach inside Claude Code) | Justfile calls to it |

Nothing project-specific goes in dotfiles. A project without a contract is treated as
`mature`.

## Rules of thumb

- One feature session per feature; it never writes app code itself.
- The session does no hands-on work: it hands paths and tasks to agents.
- Ask me only product questions and lasting choices, batched, with a recommendation.
- Motion and feel are my call on the contract's `Preview`; the work waits for my verdict.
- Every commit goes through the hooks. After a `my-review` grade of A- or better the agent pushes and opens the PR or MR;
  I merge unless the contract's merge policy lets the agent.
- Product decisions and project-specific choices go in the project's decisions log, one line each; workflow rules stay in dotfiles.
