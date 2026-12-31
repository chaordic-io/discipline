---
title: 'Fix: worktrees.finish drops the first letter of the first kept file in its reason'
proposal: docs/proposals/dag-runner.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/src/discipline/worktrees.py, plugins/discipline/tests/test_worktrees.py] # the paths this task changes; nobody else edits them meanwhile
depends-on: []               # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [6.9]                  # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_worktrees.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
fixes: [dag-runner/06]       # the commits or tasks it fixes: its commit's `Fixes:` trailer
started: '2026-12-31T08:36:36.962Z'
base: de8301dcfd58bbef683b8ce5b054dfb290d855a9
built: '2026-12-31T08:45:30.681Z'
built-tree: 1f01f3dc812a2a33bb22ac753befb15010b3f835
units: [records]
blocked-by:
---

## Brief

Found by dag-runner/08's builder: `worktrees.finish` builds its "kept" reason from `git status
--porcelain` output after `.strip()`, then takes `l[3:]` per line, so the first file name loses its first
letter (`rc/billing/invoice.py`): strip removes the leading space of the first line's status column. Parse
the porcelain lines without stripping the whole output (or use `-z`), so every path is whole, including
paths with spaces.

## Tests

A regression test in test_worktrees.py that fails without the fix: a run worktree kept because of an
uncommitted change to a tracked file (status ` M`) names the whole path; a second case with an untracked
file and a path with a space.

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->
