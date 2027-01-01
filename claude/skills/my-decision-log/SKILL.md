---
name: my-decision-log
description: Keep the project's decisions log to rules, and check it before reopening a question. Use when Casper settles a product decision or project-specific lasting choice, or before adding an exception to a rule or proposing something that may contradict an earlier ruling.
---

# Decision log

The log holds rules, not answers: product decisions and project-specific lasting choices only.
Generic workflow rules (sessions, plan review, test rule, caps, tooling) live in the dotfiles config
and are never logged or restated in a project.

The log is the file the contract names, else `docs/decisions.md` (create it with a
`# Decisions` heading).

Before writing a line, in this order (what Casper asks to remember is always written):

1. It is an exception to an existing rule, or narrows or contradicts one: add no line. Propose to
   Casper a rule that covers the case, this as the rule's one exception, or leaving the case as it
   is. Once he picks the rule or the exception, or if his answer already said so, edit that rule
   where it is written.
2. Write nothing when a rule or test already says it, or when the code shows it (a wording, a
   default value, a size, a one-off step) and nobody would undo it by mistake. The reason goes in
   the commit or PR.
3. Only what is left, a choice someone would otherwise undo or get wrong later, becomes a line,
   written as a rule with its scope: `- YYYY-MM-DD · <rule> · <why>`, in the same commit as
   the change it governs, when there is one. A line holds only the rule and its reason: how odd
   cases are handled goes in the project's feature docs.

- **Growing rules**: a written rule may have one exception. Before a second, or at the third change
  to the same rule within a month, stop and let Casper choose: a simpler rule, or accept the odd
  case as it is. Count from the rule's text and git log. A fix that needs no OK (`my-feature-flow`,
  Git rules) lands without waiting; the rule still goes to him.
- **A default taken for an open question** goes in the plan, then in the PR or MR and the report's
  For you line, not in the log, until Casper answers.
- **Before reopening** a recorded decision, ask Casper. Grep the log first.
- **Size**: the active list stays at or under about 60 lines. At the limit, archive a
  superseded or encoded line, else ask Casper which to merge. Never archive a live rule or raise
  the limit. Where the project has a cheap way, a test holds the limit.
- **Archive** superseded and settled-and-encoded entries to `docs/decisions-archive.md`, and leave a
  pointer line. Never drop a line.
- **Merge** lines into one rule, or drop a rule, only with Casper's approval; the old lines
  go to the archive.
