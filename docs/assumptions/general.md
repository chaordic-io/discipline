# Assumptions: questions no proposal owns

Questions about code no proposal's task changed (found by the review loop).

<!-- Questions the spec didn't settle while the code they concern was built. Each was built on the recommended option
(ticked), unless it is marked blocking. To answer, tick the question: with the ticked option unchanged it
confirms what was built; tick another option instead (and untick the built one), or "Other:" with a few
words, to have it changed. Agents process answered questions into decisions and move them to Settled.
Reference: /discipline:working, "Deciding, assuming, asking". -->

## Open

- [ ] **A4. The batch-commit rule for fixes was built but is missing from SPEC §6.1** — built (docs/SPEC.md:427)
  Review (contracts): When one commit names fix tasks and other tasks (a batch), which of its changed lines count as the fix for escaped defects? Neither the spec nor the proposal says. docs/SPEC.md §6.1 (a) now marks the rule with #a19, and so does the escaped_fixes docstring in plugins/discipline/src/discipline/signals.py.
  - [x] Blame only the files the fix tasks own. A commit whose tasks are all fix tasks, or that has only a hand-written Fixes:, is blamed whole _(recommended, built)_
  - [ ] Blame the whole commit whenever it names any fix task
  - [ ] Other:
  <!-- review: {"file": "docs/SPEC.md", "lens": "contracts", "title": "The batch-commit rule for fixes was built but is missing from SPEC \u00a76.1", "unit": null} -->

## Settled

- A2. Bootstrap's recommended commit policy changed to agents committing as the user, with no recorded decision → Keep the new recommendation, and record a product decision (`discipline decisions new ... --kind product`) with the alternatives turned down, so the plugin-level default is explicit and can be revisited. (maintainer, 2026-12-01) → docs/decisions/2026-12-01-bootstrap-recommends-that-agents-commit-as-the-user-and-the-.md
- A1. Unverified questions are built, but unverified defects are not → Other: Defects should be fixed, always, if we believe it is a defect. Flakes need to be investigated until they are not flakey. (changed from what was built) (maintainer, 2026-12-01) → docs/decisions/2026-12-01-defects-nobody-refuted-are-fixed-a-verifier-without-a-verdic.md
- A3. Spec still gives the old `discipline gate` usage and doesn't mention the new fallback when the file list is too long → Over-long {files} command: run the full gate and say so; --since without --affected: refused, exit 2 (maintainer, 2026-12-14) → docs/decisions/2026-12-14-the-maintainer-confirms-the-remaining-build-workflow-traceab.md
