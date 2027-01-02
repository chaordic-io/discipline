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
2026-12-31. Released up to 0.8.1 (awaiting the maintainer's push); next release 0.9.0, no intermediate
ones. Built since: configs-in-yaml, settle-via-proposal, tasks-cover-their-files, and dag-runner
(harness-independence phase 2) 01-15, all done and committed; the gate passes (1494 tests).
The phase's live run (dag-runner §5) done: run 20261231-112227-05da built, reviewed, committed and
delivered dag-runner/15 (022a0a8) in 17 min for $2.06; two earlier attempts ($0.26) found fixes a366c4b
(a run's target branch's work file held back its tasks) and 870ff41 (a denial the agent worked around
failed its node; assumption dag-runner#a93, departs from the proposal's wording). New follow-ups in
STATUS. Nothing pushed. Phase 3: docs/proposals/runner-benchmark.md accepted 2026-12-31 (0.8.1's workflows against the runner at main; darkbench for the build half, 60 seeded review cases here; no margin, the maintainer judges; on the subscription, costs at API list price). Tasks 01-05 done (6b8c44c, f7e3431 by hand: the workflow's 10-min shell cap vs a ~9-min gate; 03-05 by `discipline run build`, 22515c4, $9.02); 06-08 drafts (the pilot, the full run, deprecation) wait for the maintainer. parallel-tests (accepted 2027-01-01) built and delivered by run 20270101-152526-94b3 (09b0111, f8b3bc7, a0e35e6; $4.71): `make check` now ~1:45 instead of ~9 min, so the workflow's commit fits its 10-min cap again. darkbench cloned to /workspace/darkbench (git-ignored here; the maintainer pushes from the host); its proposal discipline-runner-arm committed there (7465c63), waiting for the maintainer to accept it in a darkbench session (its own 0.8.1 loop builds it). All 184 open assumptions answered and settled 2027-01-01 (182 confirmed; dag-runner#a66 and #a46 changed: built as dag-runner/16, /17 (300e065, $4.60) and a94 changed too, built as dag-runner/18 (fa8a8fb, $1.45)). darkbench: discipline-runner-arm accepted (3d050e9), A5 answered as mount only .credentials.json (e73870a); its 0.8.1 build loop runs headless in /workspace/darkbench; then smoke runs and the pilot (runner-benchmark/06), which the maintainer asked to start when ready. Next: phase 3; phase 4 (docs/proposals/copilot-and-pi-runners.md) accepted 2027-01-01 (a009547), 7 tasks waiting on the pilot (01 is a draft: the maintainer logs in to Copilot CLI and Pi). Phases 5-8 proposals written 2027-01-01 (node-worktrees-and-delivery, agents-md-and-discipline-home, retro-triggers-and-autonomy, start-on-acceptance), their questions with the maintainer.

## In progress

<!-- The step being worked on now and the files it touches: written before the step starts, set back to
"nothing" when it is done. A session that finds a step here knows the last one stopped in the middle
of it, and checks those files for half-done edits before going on. -->
Recovering from the OAuth expiry at 04:10 (2027-01-02): agents-md-and-discipline-home/03 and 04, built in run 20270102-015255-c059, brought to main from 04's built tree (its review, whose fixer failed on the expiry, dropped, to be done again); 05's partial work dropped, back to ready. Then restart the run. Overnight 2027-01-01/02 (maintainer asleep): phases 5-8 built in order by `discipline run build` (no USD budget, decision 2027-01-01-phases-5-8-are-built-before-phase-4...); darkbench's discipline-runner-arm loop, then smoke runs and the pilot (runner-benchmark/06); stop before the full run.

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
