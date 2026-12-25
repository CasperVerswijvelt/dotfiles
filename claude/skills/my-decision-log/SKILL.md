---
name: my-decision-log
description: Keep the project's decisions log to rules, and check it before reopening a question. Use when Casper settles a product decision or project-specific lasting choice, or before proposing something that may contradict an earlier ruling.
---

# Decision log

The log holds rules, not answers: product decisions and project-specific lasting choices only.
Generic workflow rules (sessions, plan review, test rule, caps, tooling) live in the dotfiles config
and are never logged or restated in a project.

The log is the file the contract names, else `docs/decisions.md` (create it with a
`# Decisions` heading).

Before writing a line, in this order:

1. An existing rule or a passing test already says it: write nothing.
2. It is an exception to an existing rule, or narrows or contradicts one: add no line. Propose to
   Casper to change the rule so it covers the case, or to drop the exception. Once he agrees, edit
   that rule's line in place.
3. It is visible in the code and nobody would undo it by mistake (a wording, a default, a size, a
   one-off step): write nothing. The reason goes in the commit or PR.
4. Only what is left, a choice someone would otherwise undo or get wrong later, becomes a line,
   written as a rule that holds everywhere: `- YYYY-MM-DD · <rule> · <why>`, in the same commit as
   the change it governs, when there is one.

- **A default taken for an open question** goes in the plan or PR (the PR once the plan is
  deleted), not in the log, until Casper answers.
- **Before reopening** a recorded decision, ask Casper. Grep the log first.
- **Size**: the active list stays at or under about 60 lines. At the limit, a new rule needs a merge
  or an archived line first. Where the project has a cheap way, a test holds the limit.
- **Archive** superseded and settled-and-encoded entries to `docs/decisions-archive.md`, and leave a
  pointer line. Never drop a line.
- **Merge** lines into one rule, or drop a rule, only with Casper's approval; the old lines
  go to the archive.
