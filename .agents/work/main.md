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
2026-12-30. Released up to 0.8.1 (awaiting the maintainer's push); next release 0.9.0, no intermediate
ones. Built this session: configs-in-yaml (01-07), settle-via-proposal/01, tasks-cover-their-files/01;
fixes 32d3c3b (review: files a unit took in are read in full) and d5a7fb3 (commit takes along built
tasks' trailers). f71d7b3 lacks Task: trailers for configs-in-yaml/03 and /07: maintainer said leave it.
Run 9 committed cy/06, svp/01, tc/01 (bb7834a); tc/04 widened by cli.py, README.md and verified by hand; run 10 (wf_ea81e41b-a52) reviews and commits tc/02-04 and builds tc/05.
docs/proposals/dag-runner.md (harness-independence phase 2) written 2026-12-30, §Q answered and accepted
by the maintainer the same day (to build overnight). Next, after run 9 ends:
1. commit the dag-runner proposal and its acceptance (`discipline proposals accept dag-runner --by maintainer`);
2. decision: run worktrees in phase 2, no sandbox awareness (reverses harness-independence §Q 3);
   harness-independence.md: Antigravity (`agy -p`, sources in this session) joins phase 4 with Codex,
   Copilot, Pi; phase 5 keeps rebase/squash/PRs/node worktrees; §3.3 sandbox text superseded;
3. settle harness-independence#a10 `--via-proposal project-owned-lenses`;
4. build loop with maxTasks 20 until dag-runner is built; full gate; then one live
   `discipline run build --budget usd=3` (dag-runner §5, §Q-a 5) and report.

## In progress

<!-- The step being worked on now and the files it touches: written before the step starts, set back to
"nothing" when it is done. A session that finds a step here knows the last one stopped in the middle
of it, and checks those files for half-done edits before going on. -->
nothing

## Goal of this branch

<!-- The roadmap item(s) from STATUS.md this branch delivers, with the proposal and who asked. -->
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
