# Assumptions: questions no proposal owns

Questions about code no proposal's task changed (found by the review loop).

<!-- Questions the spec didn't settle while the code they concern was built. Each was built on the recommended option
(ticked), unless it is marked blocking. To answer, tick the question: with the ticked option unchanged it
confirms what was built; tick another option instead (and untick the built one), or "Other:" with a few
words, to have it changed. Agents process answered questions into decisions and move them to Settled.
Reference: /discipline:working, "Deciding, assuming, asking". -->

## Open

## Settled

- A2. Bootstrap's recommended commit policy changed to agents committing as the user, with no recorded decision → Keep the new recommendation, and record a product decision (`discipline decisions new ... --kind product`) with the alternatives turned down, so the plugin-level default is explicit and can be revisited. (maintainer, 2026-12-01) → docs/decisions/2026-12-01-bootstrap-recommends-that-agents-commit-as-the-user-and-the-.md
- A1. Unverified questions are built, but unverified defects are not → Other: Defects should be fixed, always, if we believe it is a defect. Flakes need to be investigated until they are not flakey. (changed from what was built) (maintainer, 2026-12-01) → docs/decisions/2026-12-01-defects-nobody-refuted-are-fixed-a-verifier-without-a-verdic.md
- A3. Spec still gives the old `discipline gate` usage and doesn't mention the new fallback when the file list is too long → Over-long {files} command: run the full gate and say so; --since without --affected: refused, exit 2 (maintainer, 2026-12-14) → docs/decisions/2026-12-14-the-maintainer-confirms-the-remaining-build-workflow-traceab.md
