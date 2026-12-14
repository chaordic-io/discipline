# Assumptions: Traceability from request to commit

Proposal: [docs/proposals/traceability.md](../proposals/traceability.md) · its tasks: `discipline tasks list --proposal traceability`

<!-- Questions the spec didn't settle while the proposal was built. Each was built on the recommended option
(ticked), unless it is marked blocking. To answer, tick the question: with the ticked option unchanged it
confirms what was built; tick another option instead (and untick the built one), or "Other:" with a few
words, to have it changed. Agents process answered questions into decisions and move them to Settled.
Reference: /discipline:working, "Deciding, assuming, asking". -->

## Open

## Settled

- A1. Which commit granularity does this repository use? → Per task, on main, as today (maintainer, 2026-12-01) → docs/decisions/2026-12-01-this-repository-commits-per-task-on-main.md
- A2. Should a commit without Task/Proposal trailers warn or fail the gate? → Warn (maintainer, 2026-12-01) → docs/decisions/2026-12-01-commits-without-task-trailers-are-a-gate-warning-not-a-failu.md
- A3. Should a scheduled `/loop 30m /discipline:answers` run process ticks that aren't committed yet? → In unattended runs (the build loop, a scheduled /loop), process only items whose ticks are committed, and leave uncommitted ones for a session with the user. Say this in step 2 of the skill next to the existing rule for unattended runs. (maintainer, 2026-12-14) → docs/decisions/2026-12-14-the-maintainer-confirms-the-remaining-build-workflow-traceab.md
