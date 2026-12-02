---
branch: main
started: 2026-12-01
who: maintainer              # the person (and their sessions) working on this branch
roadmap: 0.6.0               # the roadmap item from STATUS.md, with its proposal
owns: [plugins/discipline/]   # the directories this branch changes; others don't edit them meanwhile
---

# Work on `main`

<!-- This branch's continuation point and state. The shared roadmap and open questions are in
.agents/STATUS.md; `discipline work --list` shows every branch's front matter (who, roadmap, owns).
Update the continuation point after every step. When the
branch is merged: move what was done to HISTORY.md, anything still open to STATUS.md, then delete
this file. Budget: 80 lines. -->

## Continuation point (start here)

<!-- The next concrete step, precise enough that a fresh session can start on it without asking. -->
0.6.0 is committed (HEAD 5dbf7e5). README.md has an uncommitted rewrite of the opening hook and the
"Where it fits: a light software factory" section (gate passes), awaiting the maintainer's read; commit
it when they approve. Next: the maintainer pushes and tags v0.6.0 (on the new commit). Then process their answers to docs/assumptions/build-workflow.md
A1 and traceability.md A3 when ticked (/discipline:answers), and the follow-ups in .agents/STATUS.md
(the Stop hook nagging during background steps first).

## In progress

<!-- The step being worked on now and the files it touches: written before the step starts, set back to
"nothing" when it is done. A session that finds a step here knows the last one stopped in the middle
of it, and checks those files for half-done edits before going on. -->
- nothing

## Goal of this branch

<!-- The roadmap item(s) from STATUS.md this branch delivers, with the proposal and the user's words. -->
Roadmap item 1, 0.6.0 (`CHANGELOG.md`): tasks in `docs/tasks/`; assumptions as Markdown checklists in
`docs/assumptions/<proposal>.md` ("build the recommendation, record the assumption, raise it to the
user"; blocking only at a very high bar); the review loop builds non-blocking questions; one path from
answer to task for both loops. Plus: this repository set up on discipline itself (the maintainer asked
for the "meta improvement", 2026-12-01).

## State

- **Done (2026-12-01):** build-workflow/01-07 and traceability/01-04, built and reviewed (runs
  wf_7d2333cc-dcd and wf_5dd787b0-f00: 29 findings, 28 fixed, 1 rejected, 2 assumptions); both proposals built.
- **Done on this branch:** 0.6.0 built; discipline set up on itself; first self-review run
  (wf_32cde5ac-576): 28 findings, 23 fixed, 3 rejected with reasons, 2 built as assumptions;
  `make check` passes (189 tests, also on Python 3.10); committed (d5faacc). README rewritten
  and reviewed (1 finding, fixed: the gate rule was stated as a guarantee).
- **Uncommitted:** README.md, new opening hook and simpler factory section (2026-12-02).
- **README rewritten** for 0.6.0 (reviewed: run wf_d5160a2a-7dd, 3 findings, 3 fixed).
- **Finding (dogfooding):** "a dependency must be done (reviewed) before dependents start" forces a
  review between sequential tasks by one builder; dependency links were dropped for this build.
- **Open for the maintainer:** docs/assumptions/build-workflow.md A1, traceability.md A3 (built on the
  recommendation by the review run).
- **Follow-up found:** the Stop hook asks for a work-file update on every turn while a background
  step (the review run's fixer) edits files that "In progress" already names; it could skip those.

## Assumptions to confirm

<!-- Each assumption built on this branch where nothing written settled the question: its item in
docs/assumptions/ (`discipline assumptions add`) and where the spec marks it "(assumed <date>, not
confirmed; docs/assumptions/<proposal>.md#aN)". Removed when it is settled. -->
