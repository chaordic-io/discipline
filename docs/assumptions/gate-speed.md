# Assumptions: Gate speed - measured, cached, affected-only while building, and batched commits; build-loop follow-ups

Proposal: [docs/proposals/gate-speed.md](../proposals/gate-speed.md) · its tasks: `discipline tasks list --proposal gate-speed`

<!-- Questions the spec didn't settle while the proposal was built. Each was built on the recommended option
(ticked), unless it is marked blocking. To answer, tick the question: with the ticked option unchanged it
confirms what was built; tick another option instead (and untick the built one), or "Other:" with a few
words, to have it changed. Agents process answered questions into decisions and move them to Settled.
Reference: /discipline:working, "Deciding, assuming, asking". -->

## Open

- [ ] **A1. Should a never-reviewed unit's context also list the tasks already built into it, besides the proposals whose tasks own its paths?** — built (task gate-speed/01 · plugins/discipline/src/discipline/trace.py review_context (built tasks are filtered by `built > since`, and since is 0 for a never-reviewed unit))
  A task can create a new unit, which is then never reviewed. Listing that task's brief and acceptance gives the first review its intent. The spec text only states the proposals.
  - [x] Yes: tasks built into it (as for any review, since 'never'), plus the proposals _(recommended, built)_
  - [ ] Only the proposals whose tasks own its paths, as the brief's case (3) says
  - [ ] Other:

- [ ] **A2. Should a unit's first (never-reviewed) review also tell reviewers that a behaviour change nothing on record explains is worth a finding?** — built (task gate-speed/01 · plugins/discipline/workflows/review-loop.js intent(first) and whySection (FIRST set))
  A full first review has no change to explain. Without this exception, every behaviour of the unit would count as 'unexplained' and invite spurious findings.
  - [x] No: leave that clause out of a first review, and say the unit has never been reviewed _(recommended, built)_
  - [ ] Yes: the same prompt for every review
  - [ ] Other:

- [ ] **A3. With nothing known, what does `--json` print?** — built (task gate-speed/01 · plugins/discipline/src/discipline/review.py cmd_context; docs/SPEC.md §6.2)
  The brief says 'empty output when nothing is known'. I applied that to the text that goes into prompts and kept the JSON shape stable for scripts.
  - [x] The full object with every key and empty lists (the text output is empty) _(recommended, built)_
  - [ ] Nothing at all, as for the text output
  - [ ] Other:

## Settled
