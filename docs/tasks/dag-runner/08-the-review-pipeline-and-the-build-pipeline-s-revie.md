---
title: 'The review pipeline, and the build pipeline''s review stage through it; the review-loop scenarios against the fake runner'
proposal: docs/proposals/dag-runner.md
status: ready                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/src/discipline/run_review.py, plugins/discipline/tests/test_run_review.py, plugins/discipline/src/discipline/run.py, plugins/discipline/src/discipline/run_build.py, plugins/discipline/tests/test_run_build.py] # the paths this task changes; nobody else edits them meanwhile
depends-on: [dag-runner/07]  # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [6.1, 6.2, 6.3, 6.8]   # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_run_review.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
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
