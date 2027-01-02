---
name: my-repo-audit
description: Audit a repo with specialist auditors, verify every finding, and turn what survives into a plan of independent PRs plus the product decisions they need. Use only when Casper asks for an audit, a health check or "what should we fix", for the whole repo, since a ref, or a feature branch against its base ("final audit of this feature"). Audit and plan only.
---

# Repo audit

Ends with a PR plan and Casper's decisions, never with code. It runs many agents, so
say the rough count before starting.

## 1. Scope

Release audit: one per release, when Casper asks, always `since` the previous release's tag (whole
repo when there is none), with every specialty in step 2. He can ask for another audit at any
scope: whole repo, `since <ref>` (check it with `git rev-parse --verify`; auditors read
`git diff <ref>...HEAD` plus the code around it), or a feature branch against its base
("final audit of this feature", run before a large feature lands: read like `since <base>`,
only the specialties it touches). Run from a clean checkout of the
current base (of the branch, for a feature). List open PRs with the host CLI, so nothing in
flight is re-found.

## 2. Audit

One `my-reviewer` per specialty, in parallel, blind to each other: correctness, state and
concurrency, architecture, dead code and leanness (features or
options tacked on that complicate the UI, UX or code), code quality and resource leaks, UI
and responsive layout (including static performance: unneeded rebuilds, heavy visual
components, expensive work in build), copy and accessibility, docs against code, security
and leaked data, tests and CI, product fit. Also these standard areas:
- **UI guidelines:** are there written and test-enforced rules for which component serves
  which goal, spacing, radii, button hierarchy, sheets vs pages vs dialogs, scroll-behind?
  Report gaps and unenforced rules, and propose the missing ones.
- **Visual consistency and widget reuse:** the same kind of thing looks the same
  everywhere; report local copies or near-duplicates of shared components.
- **UX walk:** walk the product as its user would. Friction is reported as product
  questions with a concrete example, not as fixes.

Add the contract's extra areas; drop what the repo has no surface for (a non-UI project
skips the UI areas). When the focus is architecture, state and concurrency folds into the
architecture reviewer (they duplicated each other).

**Zoom-out**, always, at every scope: one more `my-reviewer` beside the specialties. It lists
the rules and decisions behind the code and, per rule, the special cases, exceptions, retries,
stored flags and past fixes (git log) it caused. When one rule caused three or more, the finding is
the rule, not the cases. Propose a simpler or more consistent one (`CLAUDE.md`, Rules and
decisions), also when the rule is Casper's own decision. It also questions the whole system for overengineering and, at stage `mvp` (the
contract's Stage line), asks "what would we delete for the actual user count": architecture
weight, dead code, features not worth their upkeep.

**Rule check**, always, at every scope: one more `my-reviewer` (several for a large rule set, each reading
every rule and judging its share) gives every active rule (decisions log, the project's `CLAUDE.md` files, UI
guidelines) one verdict: followed, broken (`file:line`), contradicts another (name it) or outdated. A rule a
passing test fully enforces is followed. All but followed are findings, with no 12-finding cap. A `since` or
feature scope judges "broken" on the diff only. Each broken rule is one item for Casper, fix or drop, with a
recommendation (data and security fixes are planned anyway, step 4). Changing or dropping a rule is Casper's
decision. A log past the size in `my-decision-log` is a finding too: propose archiving, and merges where they
help.

Every simplification, from any auditor, states evidence (`file:line`), the smallest version of
the change, what a user loses in one sentence, net lines, and what it must come before or
after. Those with minimal or no loss come first.

Each auditor gets: the scope, the open PRs, the severities in `my-review` (the "caused by
this change" rule does not apply), and these rules: cite a `file:line` you read and a
concrete failure scenario; check code, not comments; at
most 12 findings, most severe first; read-only. A finding that argues against a recorded
decision is framed as "decision X costs Y", not as a bug: question it, never change it unasked.

## 3. Verify

One fresh reviewer per blocker or major finding (none for minors) tries to refute it, defaulting to "not valid" when
unsure. Every item that will go to Casper as a decision gets one too, whatever its
severity: it tries to refute the premise (does the situation it describes happen in the
code, file:line). Each returns: valid, worth fixing, severity, visible to users, needs hardware or
a human to settle, the smallest fix and the files it touches.

## 4. Plan

One `my-reviewer` merges duplicates, groups the kept findings by the rule that causes them, and only
then plans fixes: a fix that adds a special case only when no simpler rule covers it; a data loss or
security bug under such a rule is still planned now. A state found only by reading code, unreported
and needing an unlikely combination of events, is accepted: not fixed or filed, listed to Casper in
one folded block to pull from, no question per item. Never accept data loss, a security risk, a
wrong result, a crash, a hang or a lockout. Every kept finding states its origin,
from git log: old (any cause other than a fix), caused by a fix, or another case of a
patched rule (this one when two fit). The fixes go into PRs: one theme each, reviewable in one
sitting, every PR off the base and independent of the others (no stacking; a feature audit plans
tasks on its branch instead). Per PR: title, why, files, screenshots yes/no, overlap with an open
PR, risk, technical cost (low, medium, high: lines and complexity added or removed, upkeep).
Only findings about stored data, sync, data loss and security are planned into PRs. Every
other finding goes into one list Casper picks from (a Needs you item; broken rules are not in it, each is
its own decision), and is not executed by default. A finding whose fix costs high (the cost rule in
`CLAUDE.md`), any UX-walk friction and any finding that reopens a recorded decision is a product decision with its cost, not a
planned PR. Simplification deletions come first in the order, before any hardening task,
so no fix hardens code that is about to be cut. A finding whose fix adds stored state, a stored
check or a new format goes to Casper as one question with a recommendation, not as a
series of edge-case decisions. Then a merge order, and the product decisions, each with options and a
recommendation. Other technical choices are made, not asked.

Every audit, the planner also produces:
- A short map of the canonical flow every feature should follow (how it reads, writes,
  syncs or communicates data). It is the yardstick for findings.
- An exceptions table: each place that deviates from that flow, with `file:line`, why it
  deviates, its existence cost (low, medium, high: lines, complexity, upkeep) and one
  option: make it fit (how, cost), remove (impact), or keep it as its rule's
  one exception, with the details and the trigger that ends it in the feature docs
  (`my-decision-log`).
- Proposed long-term rules, and existing ones found broken or slipping, each marked test-enforced (which test,
  and how; only if cheap) or reviewer-enforced.

## 5. Present

Counts (reported, kept, accepted, needs a human, rejected), the flow map, the exceptions table, the
proposed rules, the PR table, the merge order, then the decisions. More than about 8 items to
decide: one private interactive page, instead of a chat list or `my-open-items`. Per item: what
changes for him, the recommended choice marked, a one-line reason (always when it is not "merge"),
room for feedback (a note without a choice is a valid answer), before and after pictures folded;
answered items fold away. Fewer: Needs you items (`my-open-items`). A recommendation to drop or
close something is first checked against the decisions log and names the decision it goes against.
Spot-check two kept findings first.

Include the score: active rules, exceptions (table rows) and production lines (no tests, docs or generated
code), at the audited commit. Write it, how it was counted, that sha and the three origin counts into the plan, and present
them beside the previous release audit's. The feature session that runs the plan
recounts once the planned and picked PRs have landed, before the plan file is deleted, and reports before and
after, with one sentence on why for any number that went up. It then puts the sha, score, how it was counted and the origin
counts in the last PR's body under `## Audit score: <scope>`
(`release <tag>` for a release audit), where the next audit reads them.

Afterwards the planned PRs and the findings Casper picked run as plans through
`my-feature-flow`. A plan entry and its decisions are the input. After a simplification lands,
review that change once: no further bug-hunting rounds on the same code.
