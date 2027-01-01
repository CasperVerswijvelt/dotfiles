---
name: my-review
description: Review, grade and iterate on a change in any project. Use when asked to review a branch, PR or MR, check whether it is mergeable, run the pre-merge review, or re-review after fixes. Also the reference for what counts as a finding, the severities and the grade.
---

# Review

**Mergeable at A-: zero blockers, zero open majors.** Minors never block. The grade is
computed from counts, never awarded. The rubric's project content (pitfalls, extra
areas) comes from the project's `## Workflow contract` and the files it points to.

## Running it

The agent that starts the review (the orchestrator or the feature session) runs the area reviewers, verifiers and judge, each a `my-reviewer` (a reviewer has no Agent tool, so it cannot start the others). **Model:** Opus (the agent default) for the correctness, protocol and security areas and the judge; pass `model: sonnet` for the test audit, test trim, docs, architecture and UI and product areas. A verifier runs on the same model as the area whose finding it checks; the round-2 verifier and the judge run on Opus. The default one-reviewer-per-task review stays on Opus (Casper decided: it is mostly correctness). Never inline in a context that
wrote the code. Each agent's prompt holds only the refs (`base...head`), the ticket and
the approved approach and, when Casper asked for shots, the pair paths: never the author's rationale or a hint where to look. Commit first.

Agent descriptions follow the rule in `my-orchestrator`.

**Scale by diff, same bar.** Default: ONE `my-reviewer` per task covers every area below,
the contract's extra areas and the UI and product checks included when UI changed, then the
judge; no verify step. Split into separate area reviewers (the full set) only for a schema
change, a security-relevant change or a new screen. Closing review (wins over the small-diff rule), only when the plan touched sync, data
or security, or at milestone close: correctness and architecture only, and no judge when
there are no blockers or majors; the grade then follows from the minor count. A UI-only plan
gets no closing review. Every plan with several tasks that adds or changes behaviour, UI-only too,
gets the zoom-out (`my-repo-audit`) over the whole branch before landing, only for rules the branch
adds a case to (older ones are follow-ups), by the closing review's architecture reviewer (then on Opus), else one
`my-reviewer` on Opus. Its findings count in the branch's grade and follow Rounds.
Reviewers read code and, when given, the before/after pair, not a full capture folder or the author's notes.

No review for a clean merge of the base into a branch (no conflict resolved by hand) or a dependency pin bump (a consumer bumping a pinned dependency version, not the release version bump); the full gate before the PR still runs. A merge with hand-resolved conflicts is reviewed.

1. **Areas**, in parallel, one `my-reviewer` each, blind to each other:
   - **correctness**: logic, state, async, error paths, data loss, trust boundaries.
   - **architecture**: layering, reuse of existing helpers, over-engineering, dead code.
     A special case that a simpler or existing rule makes unnecessary is a finding, not taste
     (scenario: the case and that rule): major if duplicated or unasked complexity (Severity),
     else minor. A rule that changes a recorded decision or costs a user something is "Ask Casper", unfixed.
     For an added special case, exception, retry or stored flag, look up its rule: one `git log`
     search (`-S` or `-L`) in the touched files and one grep of the decisions log and feature docs.
     A written rule past the limit in `my-decision-log` (Growing rules) is "Ask Casper". Otherwise,
     third or later for that rule, counting earlier changes (an exception to "caused by this
     change"), and a simpler rule covering the cases can be named: the rule is the finding, a major,
     handled as Rounds says. None can: one uncounted report line. A rule Casper keeps closes it:
     noted in the feature docs, plus a log line when the rule is written nowhere
     (`my-decision-log`), not filed, and not raised again for the same reason.
     Also the gate and docs checks: cite the gate result you are given (fast for a
     task review, full for the final review). Docs and changelog in step with the change.
     Also report the net line change of production code, apart from tests and docs, and weigh it against the change's intent. Over-built helpers and dead leftovers are ordinary findings. When the change removes something, check what only existed for it (settings, parameters, branches, fields, tests): what it leaves behind counts as caused by this change.
   - **UI and product** (one area, also where the contract names ui and product as
     extra areas): UI at every supported size, the project's UI rules, copy and l10n.
     Use it as a first-time user would. Can everything created be used? Does
     each control do something visible, labelled in the user's words? Is the ticket
     solved, including sibling paths? An instruction taken too literally, where the
     intent was different, is a major. A fix that contradicts a recorded decision is
     marked "ask Casper".
     A project's contract or rubric may fold a built-in area into another reviewer (for
     example UI and product run inside correctness); the area's checks still run.
   - every extra area the contract adds.

   Skip correctness, architecture and UI when no code changed. Correctness still runs for a shortened
   or reworded written rule and compares each such line word by word with the code. Each returns
   `{findings: [{area, severity, file, line, claim, scenario}], followups: []}`.
2. **Verify**: each blocker and major gets its own fresh reviewer that sees only the claim,
   the cited lines and the diff, and tries to refute it; minors get none. Its verdict is
   confirmed, refuted (with evidence) or unconfirmed; only confirmed counts, the others
   are reported.
3. **Judge**: one `my-reviewer`. It merges duplicates, drops
   out-of-scope findings into follow-ups, checks severities against this skill and
   computes the grade. It reads each verifier's verdict body, not only the verdict
   word: a body that contradicts its word (REFUTED over text confirming the finding)
   takes the body's meaning, or the finding is re-verified.

## What counts

A finding is caused by this change: a line it adds or changes, or a regression it
causes elsewhere (cite both sites and the causal chain). It needs a concrete failure
scenario and something the reviewer read. A pre-existing bug, a missing feature the
change never claimed, or a refactor taste is a follow-up (filed only as Git rules in `my-feature-flow` allow), never a finding. Exception: a small
pre-existing bug in code the change touches is fixed in the PR; only unrelated or large ones are follow-ups.

## Severity

- **Blocker**: wrong output, crash, data loss, hang or security hole on a reachable
  path; a broken project principle; the ticket's problem still reachable; a bypassed
  gate (`--no-verify`).
- **Major**: wrong in a rare reachable state; risky logic with no test (per the Tests rule in CLAUDE.md: never a missing layout, colour or copy test); a UI rule
  broken; logic duplicated where a shared helper exists; logic or state copied across blocks
  (save, validation, error or undo handling, a computation) where one helper or a loop over a
  list would do (repeated calls of a shared component or function with different arguments are fine); a dedup, sharing or refactor change that grows production code, unless the report justifies each addition; dead code added; docs now
  contradicting the code; a product dead end; a requirement missing or unasked work added.
- **Minor**: everything else. At most five reported.

## Grade

| Grade | Condition |
|---|---|
| A | 0 blockers, 0 majors, 0-2 minors |
| A- | 0 blockers, 0 majors, 3-5 minors |
| B | 0 blockers, 1-2 majors |
| C | 0 blockers, 3-5 majors |
| D | 1 blocker, or 6+ majors |
| F | 2+ blockers, or a red full gate in the final review (a red fast gate in a task review) |

A gate failure that also fails on the base is pre-existing and does not count. A major
closes by a fix or by Casper's explicit waiver, which becomes a filed issue.

## Rounds

At most two, plus the third round below. What follows a review:

| Findings | Fix wave | Round 2 |
|---|---|---|
| Only minors | One fresh implementer fixes them; its report closes them | None, no verifier |
| Blocker or major | One fresh implementer fixes them and the open minors | One verifier confirms the named findings are fixed, and the minors. A full review only when the fix touched concurrency, sync or ordering code. Every major gets a check, except after a docs-only fix wave |
| Blocker or major, every finding fixed anyway | Skip verify and judge, send the findings straight to the fix | As above |

Skip the round-2 verifier when the fix wave touched only minors or docs (12 such runs found nothing).

A minor that cannot be fixed cheaply follows the leftovers rule in `my-feature-flow` (Git rules).

Round 2 reviews only the fix commits plus the open findings (fixed, not fixed, regressed); new blockers count anywhere, new majors only in fixed code, no minors. When round 2 finds a new major in the fixed code, allow one more local fix plus an independent verifier; if it is still open, it goes to Casper as a decision. A third fix and review round (fix plus verifier) may run without asking only when the remaining fix is small and only tightens behaviour (a stricter check, a narrower input). Anything else still open after round 2 goes to Casper as a decision. When a fix wave or round 2 brings another edge case of the same rule, even a minor one (the exception to "no minors"), stop patching, also where the above allows another fix, and report the rule with its simpler alternative. A rule Casper decided, a user sees, or past the limit in `my-decision-log` (Growing rules) is "Ask Casper": that task pauses, others go on, except that a fix that needs no OK (`my-feature-flow`, Git rules) lands while the rule goes to him. For any other local technical rule the agent picks the simpler one itself, checked by one verifier like any fix.

## Report

```
<branch or PR> [<grade>] round <n>
<what it does, 2 sentences>
Blockers (n) / Majors (n): file:line: defect. Failure: scenario.
Minors (n): file:line: one line
Unconfirmed (n) / Refuted (n): file:line: claim. Evidence.
Net production LOC: <+/-n, tests and docs apart>
Gate: <fast or full, result>. Verdict: mergeable | not: <what must close>.
Ask Casper: <findings marked so, or none>
Follow-ups: <one line each, or omit>
```

## PR or MR description

Whoever opens or updates the PR or MR ends its description with this block, filled from
the last round's report. A later round replaces it.

```
## Review
Grade: <grade>, round <n>. Blockers <n>, majors <n>, minors <n>.
Open minors:
- file:line: one line (or "none")
Gate: <full gate result, e.g. green, 734 tests>.
```
