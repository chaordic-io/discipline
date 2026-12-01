# Assumptions: Traceability from request to commit

Proposal: [docs/proposals/traceability.md](../proposals/traceability.md) · its tasks: `discipline tasks list --proposal traceability`

<!-- Questions the spec didn't settle while the proposal was built. Each was built on the recommended option
(ticked), unless it is marked blocking. To answer, tick the question: with the ticked option unchanged it
confirms what was built; tick another option instead (and untick the built one), or "Other:" with a few
words, to have it changed. Agents process answered questions into decisions and move them to Settled.
Reference: /discipline:working, "Deciding, assuming, asking". -->

## Open

- [ ] **A3. Should a scheduled `/loop 30m /discipline:answers` run process ticks that aren't committed yet?** — built (plugins/discipline/skills/answers/SKILL.md:228)
  Review (behaviour): The skill now recommends running answers on a schedule (`/loop 30m /discipline:answers`, also in the CHANGELOG). It tells the agent to treat uncommitted ticks as the maintainer's and process them. A scheduled run can fire while a person is still editing a checklist. For example, they have saved an "Other:" tick with half-written words, or one tick before removing another. The run then records a decision, rewrites the spec, creates a task and moves the item to Settled while the edit is unfinished. If the editor then saves its stale buffer, it overwrites the moved item, leaving behind a decision and task that nothing in the checklist points to. Who answered is also a guess for uncommitted ticks. The spec and the proposals don't say whether unattended runs may act on uncommitted answers.
  - [x] In unattended runs (the build loop, a scheduled /loop), process only items whose ticks are committed, and leave uncommitted ones for a session with the user. Say this in step 2 of the skill next to the existing rule for unattended runs. _(recommended, built)_
  - [ ] Process uncommitted ticks in every run, scheduled or not, attributed to the maintainer (current)
  - [ ] In unattended runs (the build loop, a scheduled /loop), process only items whose ticks are committed, so git names who answered; process uncommitted ones only in a session with the user
  - [ ] Never process uncommitted ticks
  - [ ] Other:
  <!-- review: {"file": "plugins/discipline/skills/answers/SKILL.md", "lens": "behaviour", "title": "Should a scheduled `/loop 30m /discipline:answers` run process ticks that aren't committed yet?", "unit": "method"} -->

## Settled

- A1. Which commit granularity does this repository use? → Per task, on main, as today (maintainer, 2026-12-01) → docs/decisions/2026-12-01-this-repository-commits-per-task-on-main.md
- A2. Should a commit without Task/Proposal trailers warn or fail the gate? → Warn (maintainer, 2026-12-01) → docs/decisions/2026-12-01-commits-without-task-trailers-are-a-gate-warning-not-a-failu.md
