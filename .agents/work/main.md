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
0.7.0 (versions bumped 2026-12-14, not tagged, never published) also gets gate-speed. Build
gate-speed and the build-loop follow-ups with the build loop (maintainer, 2026-12-14: "build everything
we have discussed now"). docs/proposals/evals.md is written and
waits for the maintainer's answers to its §Q and acceptance. docs/proposals/gate-speed.md (in 0.7.0) is
accepted (13 tasks; 01 committed bd4cf55; 10-13 from published practice, PRACTICE.md written, linked
from the README by task 06). All 13 built; 06 (the docs: SPEC §6.4, README, CHANGELOG 0.7.0
"(unreleased)" with migration notes, PRACTICE.md, skills, this repo's build.batch 3 and commits.push
user) awaits its review and commit by the build loop. Open for the maintainer: the assumptions in
docs/assumptions/gate-speed.md and feedback-loop.md (process ticks with /discipline:answers) and
build-workflow A1, traceability A3; an affectedGate for this repository (STATUS follow-up); dating and
tagging 0.7.0. Untracked docs/.allmend,
docs/AGENTS.md, docs/Inbox.md, docs/templates/, docs/views/ are not ours. Git identity set locally.

## In progress

<!-- The step being worked on now and the files it touches: written before the step starts, set back to
"nothing" when it is done. A session that finds a step here knows the last one stopped in the middle
of it, and checks those files for half-done edits before going on. -->
- build loop from plugins/discipline/workflows/build-loop.js (scriptPath, maxTasks 9) over gate-speed/05-13
  (01-05 and 07-13 done and committed; 06 built, gate passed, in review, then commit). If it stops: `discipline
  tasks list`, finish the building task by hand (tasks built --strict, review loop on its units, build
  commit --reviewed), rerun. Tell the maintainer to restart the session when all are committed.

## Goal of this branch

<!-- The roadmap item(s) from STATUS.md this branch delivers, with the proposal and the user's words. -->
Roadmap item 1, 0.6.0 (`CHANGELOG.md`): tasks in `docs/tasks/`; assumptions as Markdown checklists in
`docs/assumptions/<proposal>.md` ("build the recommendation, record the assumption, raise it to the
user"; blocking only at a very high bar); the review loop builds non-blocking questions; one path from
answer to task for both loops. Plus: this repository set up on discipline itself (the maintainer asked
for the "meta improvement", 2026-12-01).

## State

- Follow-ups found while building are in `.agents/STATUS.md`, "Follow-ups and known issues".

- **Done (2026-12-01):** build-workflow/01-07 and traceability/01-04, built and reviewed (runs
  wf_7d2333cc-dcd and wf_5dd787b0-f00: 29 findings, 28 fixed, 1 rejected, 2 assumptions); both proposals built.
- **Done on this branch:** 0.6.0 built; discipline set up on itself; first self-review run
  (wf_32cde5ac-576): 28 findings, 23 fixed, 3 rejected with reasons, 2 built as assumptions;
  `make check` passes (189 tests, also on Python 3.10); committed (d5faacc). README rewritten
  and reviewed (1 finding, fixed: the gate rule was stated as a guarantee).
- **Uncommitted:** nothing.
- **README rewritten** for 0.6.0 (reviewed: run wf_d5160a2a-7dd, 3 findings, 3 fixed).
- **Finding (dogfooding):** "a dependency must be done (reviewed) before dependents start" forces a
  review between sequential tasks by one builder; dependency links were dropped for this build.
- **Open for the maintainer:** docs/assumptions/build-workflow.md A1, traceability.md A3 (built on the
  recommendation by the review run).
- **Build run 1 (wf_2ff51199-9ba):** feedback-loop/01 built but failed verification: its `owns` (set
  when planning) left out cli.py (help line), tasks.py (runs.jsonl as appended review state) and
  .gitattributes. Widened by hand, the three edits made with a regression test, `tasks built --strict`
  passed. Run 2 (wf_da9261f2-476) stopped at once: the build loop only reviews tasks its own round
  built, so a task built by hand stays "review pending" and its dependents wait. Review run
  wf_818ad155-434 (units cli, records, review-loop) reviews it; then commit it (`discipline build commit
  feedback-loop/01 --reviewed`) and start the build loop again.

## Assumptions to confirm

<!-- Each assumption built on this branch where nothing written settled the question: its item in
docs/assumptions/ (`discipline assumptions add`) and where the spec marks it "(assumed <date>, not
confirmed; docs/assumptions/<proposal>.md#aN)". Removed when it is settled. -->
