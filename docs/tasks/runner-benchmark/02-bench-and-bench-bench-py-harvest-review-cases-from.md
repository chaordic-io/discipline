---
title: 'bench/ and bench/bench.py harvest: review cases from history.jsonl and refs/review/trees/, known non-issues, the stratified seeded sample; bench/ tests in the gate'
proposal: docs/proposals/runner-benchmark.md
status: ready                # draft | ready | building | built | blocked | dropped
owns: [bench/, Makefile, .github/affected.py] # the paths this task changes; nobody else edits them meanwhile
depends-on: []               # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
alone: yes                   # yes: committed in a batch of its own (migrations, shared configuration, the gate)
spec: []                     # the docs/SPEC.md section(s)
acceptance: [bench/tests/]   # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
---

## Brief

docs/proposals/runner-benchmark.md §3.3 and build step 2. A new top-level `bench/` (this repository's
evidence, not the plugin; standard library only, Python 3.10+): `bench/bench.py harvest` reads
`.claude/review/history.jsonl` and the trees pinned under `refs/review/trees/`, and writes case files: a
fixed finding whose reviewed tree is reachable becomes a case (the tree before the fix, unit, lens,
file, line, kind); refuted findings become known non-issues; cases whose unit no longer exists are
skipped and counted. `harvest --sample N --seed S` draws a sample stratified by lens. Add `bench/`'s
tests to `make test` (and to `.github/affected.py` so a change in bench/ runs them), and cover
`bench/` in a review unit (`discipline review cover`).

## Tests

bench/tests/ against real git repositories in temporary folders with seeded review histories (the
`Repo` pattern of plugins/discipline/tests/test_team.py), never this repository: fixed → case, refuted →
non-issue, unreachable tree and missing unit skipped and counted, the sample's strata and its
determinism for one seed. The gate runs them.

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->
