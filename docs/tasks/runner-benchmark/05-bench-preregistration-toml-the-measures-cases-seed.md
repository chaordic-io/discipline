---
title: 'bench/preregistration.toml: the measures, cases, seed, attempts and commits, its hash, and the report refusing data from another'
proposal: docs/proposals/runner-benchmark.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [bench/]               # the paths this task changes; nobody else edits them meanwhile
depends-on: [runner-benchmark/04] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: []                     # the docs/SPEC.md section(s)
acceptance: [bench/tests/]   # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
started: '2027-01-01T13:10:40.328Z'
base: 96ad7e5c214aee41ee358495ec6d7fba65dc92d2
built: '2027-01-01T13:17:37.492Z'
built-tree: b0260ae8798f09033ebcb4c87d60ffdd6415939d
units: [bench]
blocked-by:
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

- `bench/preregistration.toml`, read and written by `bench/prereg.py` (a TOML subset: Python 3.10 has no
  `tomllib`; decision 2027-01-01-the-benchmark-s-pre-registration-a-toml-subset-read-and-writ). Its hash is
  `sha256:` over the values as canonical JSON. `bench.py preregistration` prints it and the values still
  open: the runner's commit, the cases, darkbench's instances and its pre-registration hash, written in
  from the pilot (task 06).
- `bench.py review` writes the hash into every line (`--preregistration`, default the committed file) and
  refuses to run without a readable one. `bench.py report` refuses lines with another hash or none (counted
  per hash), run at another commit than their arm's registered one, or on an unregistered case. Its
  `[analysis]` gives the report's defaults, and a flag that differs is shown as a departure.
- Assumptions (reported to the loop): the sample's seed 20261231; 3 attempts per case in the review half
  (the build half's full-run figure); lines without a hash are refused like another hash; refusing extends
  to registered commits and cases; the analysis settings are part of the pre-registration.
