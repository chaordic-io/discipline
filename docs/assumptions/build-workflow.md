# Assumptions: Build workflow and build-time verification

Proposal: [docs/proposals/build-workflow.md](../proposals/build-workflow.md) · its tasks: `discipline tasks list --proposal build-workflow`

<!-- Questions the spec didn't settle while the proposal was built. Each was built on the recommended option
(ticked), unless it is marked blocking. To answer, tick the question: with the ticked option unchanged it
confirms what was built; tick another option instead (and untick the built one), or "Other:" with a few
words, to have it changed. Agents process answered questions into decisions and move them to Settled.
Reference: /discipline:working, "Deciding, assuming, asking". -->

## Open

- [ ] **A1. E10: the claim that `tasks built --strict` catches any Bash write is false for `.claude/review/`, `.agents/` and parallel worktrees** — built (plugins/discipline/workflows/build-loop.js:19)
  Review (security): With `tasks built --strict`, a build may change docs/ besides its own paths. The finding asks that .agents/ count as outside the task. But people's sessions update their branch work file (.agents/work/<branch>.md) while a build runs, and the Stop hook asks them to. If every .agents/ change were refused, verification would fail whenever the main session updated its continuation point. Nothing written says which handover files a build may see change.
  - [x] Refuse every .agents/ change except the branch work files (.agents/work/). Under .claude/review/, allow history.jsonl, and ledger or trees rows only for units the task doesn't touch. Refuse everything else _(recommended, built)_
  - [ ] Refuse every change under .agents/ and .claude/review/ (only docs/ exempt)
  - [ ] Keep all of docs/, .agents/ and .claude/review/ exempt (the old behaviour)
  - [ ] Other:
  <!-- review: {"file": "plugins/discipline/workflows/build-loop.js", "lens": "security", "title": "E10: the claim that `tasks built --strict` catches any Bash write is false for `.claude/review/`, `.agents/` and parallel worktrees", "unit": "review-loop"} -->

## Settled
