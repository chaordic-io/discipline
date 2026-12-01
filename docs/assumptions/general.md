# Assumptions: questions no proposal owns

Questions about code no proposal's task changed (found by the review loop).

<!-- Questions the spec didn't settle while the code they concern was built. Each was built on the recommended option
(ticked), unless it is marked blocking. To answer, tick the question: with the ticked option unchanged it
confirms what was built; tick another option instead (and untick the built one), or "Other:" with a few
words, to have it changed. Agents process answered questions into decisions and move them to Settled.
Reference: /discipline:working, "Deciding, assuming, asking". -->

## Open

- [ ] **A1. Unverified questions are built, but unverified defects are not** — built (plugins/discipline/workflows/review-loop.js:217)
  Review (behaviour): `questions` includes findings with `real === null`, where the verifier gave no verdict. Non-blocking ones go to `toAssume`, and the fixer changes code for them. Unverified defects with the same null verdict are recorded `open` and not fixed (line 243). So a question nobody has checked against the spec and decisions can lead to code changes, while a defect in the same state can't. The spec does not say which rule should apply.
  - [x] Record unverified questions as open so they are verified again next run before anything is built. This is the more restrictive option and matches how unverified defects are handled. _(recommended, built)_
  - [ ] Build unverified non-blocking questions as well (current behaviour)
  - [ ] Record unverified questions as open so they are verified again next run before anything is built
  - [ ] Other:
  <!-- review: {"file": "plugins/discipline/workflows/review-loop.js", "lens": "behaviour", "title": "Unverified questions are built, but unverified defects are not", "unit": "review-loop"} -->

- [ ] **A2. Bootstrap's recommended commit policy changed to agents committing as the user, with no recorded decision** — built (plugins/discipline/skills/bootstrap/SKILL.md:141)
  Review (behaviour): Batch-3 question 1 now recommends "agents commit as the user (configured git identity, no Co-Authored-By trailer), the user pushes" for every new repository. The old recommendation was "No: the user commits." This default is visible to every plugin user and affects attribution in their history. `discipline decisions search commit` finds only this repository's own setup decision (2026-12-01-working-method-set-up-with-discipline-0-6-0.md), not a plugin-level product decision. The CLAUDE.md rule "Generic in the plugin, specific in the project" applies, so it is unclear whether this project's own preference was meant to become the plugin's default.
  - [x] Keep the new recommendation, and record a product decision (`discipline decisions new ... --kind product`) with the alternatives turned down, so the plugin-level default is explicit and can be revisited. _(recommended, built)_
  - [ ] Keep the new recommendation (agents commit as the user, the user pushes) and record it as a product decision for the plugin (current behaviour)
  - [ ] Revert the recommendation to "the user commits", keeping the three policies as options
  - [ ] Recommend "agents commit as the user" but keep agent attribution (Co-Authored-By) in the recommended option
  - [ ] Other:
  <!-- review: {"file": "plugins/discipline/skills/bootstrap/SKILL.md", "lens": "behaviour", "title": "Bootstrap's recommended commit policy changed to agents committing as the user, with no recorded decision", "unit": "method"} -->

## Settled
