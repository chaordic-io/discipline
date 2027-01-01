---
title: 'The review-half driver: each case in a clean worktree at its tree, 0.8.1''s review loop and discipline run review, findings with cost and time'
proposal: docs/proposals/runner-benchmark.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [bench/]               # the paths this task changes; nobody else edits them meanwhile
depends-on: [runner-benchmark/02] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: []                     # the docs/SPEC.md section(s)
acceptance: [bench/tests/]   # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
started: '2027-01-01T12:56:51.120Z'
base: ba51d633359a47d5ea20053f6f94708b70921e9b
built: '2027-01-01T13:05:39.353Z'
built-tree: dce94d2bc577d6660ca8e77c0006fa7a63b92615
units: [bench]
blocked-by:
---

## Brief

docs/proposals/runner-benchmark.md §3.1 (review half), §3.3 and build step 3. `bench/bench.py review
CASE --arm workflow-0.8.1|runner`: a clean worktree at the case's tree, only the case's unit and lenses
pending; the workflow arm runs 0.8.1's `/discipline:review-loop` under `claude -p` with `--plugin-dir`
a clean worktree of tag v0.8.1 (ec7b4e9), writing the JSON configs 0.8.1 reads; the runner arm runs
`discipline run review --foreground --json --units <unit>` from the pinned commit. Collect the findings
raised, cost and time per case (from runs.jsonl's step lines and the run's result) into one results line.
Never run a live arm in tests: the command lines and the collection are tested with stub harnesses.

## Tests

bench/tests/: the worktree is at the case's tree and only its pairs are pending; each arm's command line
(pinned plugin dir, flags); findings, cost and time collected from recorded outputs; the worktree removed
after.

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->

`bench/bench.py review CASE --arm workflow-0.8.1|runner` (its docstring says the whole behaviour); tests in
`bench/tests/test_review.py` with stub harnesses. How the checkout is made and scoped: decision
2027-01-01-the-review-benchmark-reviews-each-case-in-a-throwaway-reposi.md. Assumptions reported to the
workflow (not settled): the case's unit is pending under every lens it has, reviewed in full (not only the
case's lens, not as a diff); the workflow arm's prompt is the bare `/discipline:review-loop`, scoped by the
ledger; the JSON configs replace the YAML ones in the workflow arm; both arms run their harness's default
model (no `--model`); cost is the harness's total when it reports one, else the steps' sum; the runner arm
needs `--commit`, the workflow arm defaults to v0.8.1's ec7b4e9.
