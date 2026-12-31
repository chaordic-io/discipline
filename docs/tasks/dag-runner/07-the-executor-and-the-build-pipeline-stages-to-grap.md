---
title: 'The executor and the build pipeline: stages to graph, command and agent nodes, verify, repair, commit, deliver, record; the build-loop scenarios against the fake runner'
proposal: docs/proposals/dag-runner.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/src/discipline/run.py, plugins/discipline/src/discipline/run_build.py, plugins/discipline/tests/test_run_build.py] # the paths this task changes; nobody else edits them meanwhile
depends-on: [dag-runner/02, dag-runner/04, dag-runner/05, dag-runner/06] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [6.1, 6.8]             # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_run_build.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
started: '2026-12-31T04:54:55.266Z'
base: c46f5cf4d25ddf67cc3223b501b21f892c0cbbc6
built: '2026-12-31T05:19:37.412Z'
built-tree: 9b4780b8e8ba1a5660e1d5b4c3156d5e6c319b1b
units: [records]
blocked-by:
---

## Brief

Build step 7 of docs/proposals/dag-runner.md (§3.2, §3.4 "What the pipelines do", the build half; §3.9;
§4, first option: not a line-by-line translation; §5 "Parity"): the executor that turns a pipeline into a
graph and runs it, and the build pipeline at parity with `workflows/build-loop.js`.

- **`src/discipline/run.py`, the executor:** load the pipeline (task 05) and turn its stages into graph
  nodes (task 01); run the scheduler loop: start ready nodes; `command` nodes call the CLI's functions
  in-process (the gate as a subprocess in its own process group); `agent` nodes get their prompt from
  `prompt.render` (the text `discipline prompt <role>` prints), save it under the run's `prompts/`, and call
  the role's runner (task 04's resolution, task 02's contract) in the node's worktree; write every event
  (task 01); enforce idle limits and ceilings (task 02); stop as today's loops stop (a failing gate after
  its repair, an incomplete review, a budget, a blocking question), with the reason and what a person does
  next in the final event. Work happens in the run's worktree (task 06), never in the person's checkout;
  claims are taken and released. **Evidence** (§3.9): each agent node writes its `kind: step` line to
  `runs.jsonl` in phase 1's format (docs/SPEC.md §6.1, "Time and cost per agent step"), now with seconds,
  tokens, cost and billing; the run's `kind: run` line carries the pipeline's hash, the runner mapping and
  the totals.
- **`src/discipline/run_build.py`, the build pipeline** (§3.4): answers (agent `answers`); slice accepted
  proposals without tasks (agent `slicer`, then `build sliced`); review and commit tasks built earlier;
  `build plan`; per task `build prepare`, agent `builder`, `build integrate`, `tasks built --strict
  [--affected]`, one `repairer`; when the batch closes, the review stage, then `build commit --reviewed`
  with the one batch repair, `deliver` (task 06), `build push` only when `commits.push` is `agent`, and
  `build record`. Until task 08 the review stage is a placeholder that stops the run with "review pending"
  and the batch's units. Every decision stays in the CLI commands the workflow calls today (`build.py`,
  `tasks.py`); this module only orders them. Read `workflows/build-loop.js` for each branch's behaviour.

All paths under `src/`, `tests/` and `skills/` are in `plugins/discipline/`. Standard library only, Python
3.10+, no third-party test libraries. Read the proposal's §3 in full before starting; the decision
docs/decisions/2026-12-31-runs-get-their-own-worktrees-in-phase-2-and-the-runner-needs.md and the boundary
in docs/SPEC.md §6.8 (discipline calls no model API and runs no tool loop) hold for every task of this
proposal. Spec: describe what this task builds in docs/SPEC.md §6.9 "The DAG runner" (create the section
after §6.8 if it is not there yet, one sub-heading per piece, marked as phase 2 in progress); task 12 makes
the section whole. The JS workflows stay the default: change nothing in `workflows/`.

Done: the tests below pass and the fast gate is green.

## Tests

- `tests/test_run_build.py` (acceptance): **the build-loop scenarios** of `tests/test_build_loop.py` (read
  each: its scripted agents and the outcome it asserts) run through the executor with the fake runner
  against real temporary repositories (`tests/test_team.py` `Repo`), each asserting the workflow's outcome
  (the tasks' statuses, commits and their trailers, the runs log, the stop reason). Scenarios that need the
  review stage assert the "review pending" stop until task 08; list under Built which scenarios are covered
  and which wait for task 08. Also: agent nodes' prompts equal `discipline prompt`'s output (by hash); step
  lines carry seconds and the fake runner's usage; a crash and resume mid-batch reruns only the unfinished
  node; the person's checkout is untouched.

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->

- `src/discipline/run.py` (the executor) and `src/discipline/run_build.py` (the build pipeline); spec
  docs/SPEC.md §6.9 "The executor" and "The build pipeline"; decisions
  docs/decisions/2026-12-31-the-runner-s-command-nodes-run-the-cli-in-the-run-s-worktree.md (command
  nodes are `python -m discipline` subprocesses in the run's worktree, not in-process calls: the modules
  bind their paths to the repository they are imported in) and
  docs/decisions/2026-12-31-the-build-pipeline-is-a-program-of-steps-replayed-from-the-r.md.
- **Scenarios of `tests/test_build_loop.py` covered** in `tests/test_run_build.py`, against real
  repositories with the fake runner: a task built, verified, its assumption listed, committed with its
  trailers (review off), delivered and recorded; the runs log's run and step lines (seconds, tokens, cost,
  billing, prompt hashes); the hash of the prompt an agent gets; a task that changed no reviewed unit;
  one repair after a failed verification; a task failing twice; a builder that didn't finish; widening
  after `needsPaths`; a second request for paths; a refused widening; a rebuild that returns nothing; a blocking question; when the user commits; parallel
  tasks in task worktrees; agents pushing, and a failed push; answers processed once; the task limit;
  nothing ready; a batch with one commit; a failing batch gate with one repair, and one that still fails;
  review-pending tasks first; a failed slicing agent. New with the runner: a silent builder ended at its
  idle limit; a delivery that conflicts; a budget; a crash mid-batch and its resume; the person's
  checkout untouched.
- **Waiting for task 08** (the review stage): every scenario whose outcome is a review's (a review that
  completes, then the commit with `--reviewed` of a batch with units: today they stop with "review
  pending", asserted), the units a batch repair changed reviewed, review-pending tasks a live review run
  holds, the requeue named after a clean review, and the approvals of units that need a person (reviewed,
  then waiting).
- **Not ported as scenarios yet** (the code follows the workflow's branches; no test pins them here):
  the usage limit (`plan.quota`), a failed plan step, a repair or widening that can't be confined, the
  smoke command's wordings, new files the commit left out, and the successful, returned and refused
  slicings.
