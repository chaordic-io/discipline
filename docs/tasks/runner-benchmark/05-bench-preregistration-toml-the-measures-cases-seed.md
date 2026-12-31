---
title: 'bench/preregistration.toml: the measures, cases, seed, attempts and commits, its hash, and the report refusing data from another'
proposal: docs/proposals/runner-benchmark.md
status: ready                # draft | ready | building | built | blocked | dropped
owns: [bench/]               # the paths this task changes; nobody else edits them meanwhile
depends-on: [runner-benchmark/04] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: []                     # the docs/SPEC.md section(s)
acceptance: [bench/tests/]   # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
---

## Brief

docs/proposals/runner-benchmark.md §3.6, build step 5. `bench/preregistration.toml`: the measures, the
cases (by id), the seed, the attempts, the discipline commits of each arm (v0.8.1's ec7b4e9 and the
runner's), and darkbench's pre-registration hash it pairs with. Its hash (of a canonical form) goes into
every results line; the report refuses lines with another hash, naming how many.

## Tests

Round-trip and canonical-hash tests (key order and whitespace don't change it, a value does); the report
refusing mixed hashes.

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->
