---
title: 'Ten parallel runs against one serial: a test that fails only in parallel fixed with a regression test'
proposal: docs/proposals/parallel-tests.md
status: ready                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/tests/] # the paths this task changes; nobody else edits them meanwhile
depends-on: [parallel-tests/02] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
alone: yes                   # yes: committed in a batch of its own (migrations, shared configuration, the gate)
spec: []                     # the docs/SPEC.md section(s)
acceptance: []               # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
---

## Brief

docs/proposals/parallel-tests.md §3.3. Run the full suite ten times in parallel (`make test`) and once
serially (`make test-serial`); compare the tests run and their results. Any test that fails only in
parallel is a bug in that test (it writes outside its temporary folder or shares state): fix the test's
isolation with a regression test that shows it, never by running it serially. Record the ten wall times
in the Built section.

## Tests

The ten runs' results and times in the Built section; a regression test per fix. Without findings, the
task changes no test files and says so.

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->
