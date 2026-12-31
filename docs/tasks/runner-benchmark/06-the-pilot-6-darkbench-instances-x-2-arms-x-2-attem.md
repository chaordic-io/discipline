---
title: 'The pilot: 6 darkbench instances x 2 arms x 2 attempts and 20 review cases, started by the maintainer; spread and cost reported, fixes for what broke'
proposal: docs/proposals/runner-benchmark.md
status: draft                # draft | ready | building | built | blocked | dropped
owns: [bench/]               # the paths this task changes; nobody else edits them meanwhile
depends-on: [runner-benchmark/01, runner-benchmark/03, runner-benchmark/05] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: []                     # the docs/SPEC.md section(s)
acceptance: []               # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
---

## Brief

docs/proposals/runner-benchmark.md §3.5 and build step 6. Waits for the maintainer to start it, and
for darkbench's steps D1-D4. 6 darkbench instances (one per category) × 2 arms × 2 attempts, and 20 review
cases × 2 arms. Report the spread between attempts, cost (API list-price equivalent) and time per run,
and fix what broke, each with a regression test.

## Tests

The pilot's report committed under bench/results/.

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->
