# Assumptions: questions no proposal owns

Questions about code no proposal's task changed (found by the review loop).

<!-- Questions the spec didn't settle while the code they concern was built. Each was built on the recommended option
(ticked), unless it is marked blocking. To answer, tick the question: with the ticked option unchanged it
confirms what was built; tick another option instead (and untick the built one), or "Other:" with a few
words, to have it changed. Agents process answered questions into decisions and move them to Settled.
Reference: /discipline:working, "Deciding, assuming, asking". -->

## Open

- [ ] **A3. Spec still gives the old `discipline gate` usage and doesn't mention the new fallback when the file list is too long** — built (docs/SPEC.md:130)
  Review (contracts): No spec text, decision or proposal settles what the affected gate does when a {files} command is longer than the argument limit, or whether --since is accepted without --affected. The fixer built both. The spec now describes them, marked as assumed (docs/assumptions/gate-speed.md#a24 and #a25).
  - [x] Over-long {files} command: run the full gate and say so; --since without --affected: refused, exit 2 _(recommended, built)_
  - [ ] Over-long command: refuse to run, exit 2; --since alone: accepted and ignored
  - [ ] Over-long command: split the files over several runs
  - [ ] Other:
  <!-- review: {"file": "docs/SPEC.md", "lens": "contracts", "title": "Spec still gives the old `discipline gate` usage and doesn't mention the new fallback when the file list is too long", "unit": null} -->

## Settled

- A2. Bootstrap's recommended commit policy changed to agents committing as the user, with no recorded decision → Keep the new recommendation, and record a product decision (`discipline decisions new ... --kind product`) with the alternatives turned down, so the plugin-level default is explicit and can be revisited. (maintainer, 2026-12-01) → docs/decisions/2026-12-01-bootstrap-recommends-that-agents-commit-as-the-user-and-the-.md
- A1. Unverified questions are built, but unverified defects are not → Other: Defects should be fixed, always, if we believe it is a defect. Flakes need to be investigated until they are not flakey. (changed from what was built) (maintainer, 2026-12-01) → docs/decisions/2026-12-01-defects-nobody-refuted-are-fixed-a-verifier-without-a-verdic.md
