# Assumptions: Build workflow and build-time verification

Proposal: [docs/proposals/build-workflow.md](../proposals/build-workflow.md) · its tasks: `discipline tasks list --proposal build-workflow`

<!-- Questions the spec didn't settle while the proposal was built. Each was built on the recommended option
(ticked), unless it is marked blocking. To answer, tick the question: with the ticked option unchanged it
confirms what was built; tick another option instead (and untick the built one), or "Other:" with a few
words, to have it changed. Agents process answered questions into decisions and move them to Settled.
Reference: /discipline:working, "Deciding, assuming, asking". -->

## Open

## Settled

- A1. E10: the claim that `tasks built --strict` catches any Bash write is false for `.claude/review/`, `.agents/` and parallel worktrees → Refuse every .agents/ change except the branch work files (.agents/work/). Under .claude/review/, allow history.jsonl, and ledger or trees rows only for units the task doesn't touch. Refuse everything else (maintainer, 2026-12-14) → docs/decisions/2026-12-14-the-maintainer-confirms-the-remaining-build-workflow-traceab.md
