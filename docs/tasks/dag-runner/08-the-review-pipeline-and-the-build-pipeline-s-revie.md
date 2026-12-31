---
title: 'The review pipeline, and the build pipeline''s review stage through it; the review-loop scenarios against the fake runner'
proposal: docs/proposals/dag-runner.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/src/discipline/run_review.py, plugins/discipline/tests/test_run_review.py, plugins/discipline/src/discipline/run.py, plugins/discipline/src/discipline/run_build.py, plugins/discipline/tests/test_run_build.py] # the paths this task changes; nobody else edits them meanwhile
depends-on: [dag-runner/07]  # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [6.1, 6.2, 6.3, 6.8]   # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_run_review.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
started: '2026-12-31T05:20:29.599Z'
base: 7863cbbcc935b1a03917b0df9c5b3ad1b997185b
built: '2026-12-31T05:40:48.404Z'
built-tree: 1ee939f2e11178695c455004ee470608a7dc2d71
units: [records]
blocked-by:
---

## Brief

Build step 8 of docs/proposals/dag-runner.md (§3.4, the review half; docs/SPEC.md §6.1 the review loop,
§6.2 review context, §6.3 checks from before the change, §6.6 the roles' inputs): the review pipeline at
parity with `workflows/review-loop.js`, and the build pipeline's review stage running it.

- **`src/discipline/run_review.py`:** `review plan` (claiming its units, task 06), a reviewer agent per
  unit, a skeptic per unit, the second verifier for refuted critical or high security or supply-chain
  findings, `review touched` (the read-only phases changed nothing; a change fails the run as the
  workflow does), the fixer, up to `maxDelta` delta reviews of the fixer's diff, `review record`. The
  `--input` files of the roles that take one are written as §6.6 says the workflow writes them, now by the
  executor itself instead of an extra agent. Read `workflows/review-loop.js` for each branch.
- **The build pipeline's review stage** (`run_build.py`, `run.py`): replace task 07's "review pending"
  placeholder with a `review` node that expands into the review sub-graph over the batch's units, so `build
  commit --reviewed` follows a complete review and an incomplete one stops the run.

All paths under `src/`, `tests/` and `skills/` are in `plugins/discipline/`. Standard library only, Python
3.10+, no third-party test libraries. Read the proposal's §3 in full before starting; the decision
docs/decisions/2026-12-31-runs-get-their-own-worktrees-in-phase-2-and-the-runner-needs.md and the boundary
in docs/SPEC.md §6.8 (discipline calls no model API and runs no tool loop) hold for every task of this
proposal. Spec: describe what this task builds in docs/SPEC.md §6.9 "The DAG runner" (create the section
after §6.8 if it is not there yet, one sub-heading per piece, marked as phase 2 in progress); task 12 makes
the section whole. The JS workflows stay the default: change nothing in `workflows/`.

Done: the tests below pass and the fast gate is green.

## Tests

- `tests/test_run_review.py` (acceptance): **the review-loop scenarios** pinned in `tests/test_review.py`,
  `tests/test_review_context.py` and `tests/test_checks_from_base.py` (those that drive the workflow or its
  steps) run through the review pipeline with the fake runner against real temporary repositories, each
  with the workflow's outcome (ledger, history, trees, the runs log); the second verifier runs only for
  refuted serious security or supply-chain findings; a read-only agent that edits a file fails the run;
  delta passes stop at `maxDelta`. List under Built which scenarios are covered.
- `tests/test_run_build.py`: the scenarios task 07 left waiting on the review stage pass end to end.

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->

- `src/discipline/run_review.py` (the review pipeline: `Review`, `start`, `resume`), the build's review stage
  through it in `src/discipline/run_build.py` (the placeholder gone), and in `src/discipline/run.py` the step
  results of the review roles (`no-prompt`, `no-verdicts`, `gate-failing`), `Context.steps` and the start
  helpers both pipelines share; spec docs/SPEC.md §6.9 "The review pipeline" and "The build pipeline"
  (the review stage); decision
  docs/decisions/2026-12-31-the-build-s-review-stage-runs-the-review-pipeline-inside-the.md.
- **Review-loop scenarios covered** in `tests/test_run_review.py`, against real repositories with the fake
  runner and a real `review plan`, `touched`, `record` and `mark`: a clean review (ledger, trees, runs log
  with the step's seconds, tokens and cost, claims taken and released); nothing stale; findings kept with
  their kind and type, a question built on its recommendation, an unverified one kept open and reported as a
  flake (test_review `test_findings_keep_their_kind...`, `test_an_unverified_question...`); every agent's
  prompt from the CLI with input files naming the plan's run, written by the executor (no `input:` step);
  the second verifier only for refuted critical or high security or supply-chain findings, disputed and
  rejected; a second verifier without a verdict asked again, then the finding to the fixer; a verifier
  without a verdict asked again, a defect nobody refuted fixed; the fixer's blocking and rejected
  questions; a failed fixer, and the next run building the carried open rows; a reviewer that writes a file
  (nothing fixed or marked); a failed reviewer and a reviewer or delta reviewer without a prompt; delta
  passes stopping at `maxDelta` (2, and 1 by option); a unit another run claimed left to it; why the code
  changed in the reviewer's, skeptic's and delta reviewer's prompts (test_review_context); the checks from
  before the change, and the edited-checks notice (test_checks_from_base); a crash at the fixer and its resume.
- **Build-loop scenarios now through the review stage** in `tests/test_run_build.py`: a batch reviewed (fixer
  and delta included) then committed with `--reviewed` and delivered, the runs log's two runs; an incomplete
  review stopping the run uncommitted; a reviewer's write stopping it; review-pending tasks reviewed and
  committed before anything new; the review after a batch repair over the units it changed; a batch repair
  whose review fails.
- **Not ported as scenarios** (the code follows the workflow's branches): the usage guard (`review quota`
  needs a status-line snapshot), the steps that differ only by label collisions (`verify:carried` beside a
  unit named `carried`), a task still pending after a clean review (the requeue), the approvals of units
  that need a person, and review-pending tasks a live review run holds.
