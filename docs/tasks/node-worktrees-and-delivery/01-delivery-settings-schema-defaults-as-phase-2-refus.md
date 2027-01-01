---
title: 'delivery: settings: schema, defaults as phase 2, refused combinations, the build pipeline filled from them, the drift warning'
proposal: docs/proposals/node-worktrees-and-delivery.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/src/discipline/config.py, plugins/discipline/src/discipline/pipelines.py, plugins/discipline/src/discipline/pipelines/build.yaml, plugins/discipline/tests/test_config.py, plugins/discipline/tests/test_pipelines.py, plugins/discipline/skills/bootstrap/templates/claude/review/project.yaml] # the paths this task changes; nobody else edits them meanwhile
depends-on: []               # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [§6.9]                 # the docs/SPEC.md section(s)
acceptance: []               # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
started: '2027-01-01T22:20:28.857Z'
base: 1509c68a0e57ec5cbcb9da9f67813aa1e4a0af6f
built: '2027-01-01T22:27:52.778Z'
built-tree: 8f16b78cb29ab6b866d8c380b9e82094cbc9025d
units: [method, records]
blocked-by:
---

## Brief

Proposal §3.1, §Q-a 1. Add `delivery: {target, unit, via, integrate, queue, autoMerge}` to the project
settings schema (config.py): every key optional, absent meaning phase 2's behaviour (`target` the branch
the primary worktree has checked out, `unit: run`, `via: merge`, `integrate: merge`, `queue: local`,
`autoMerge: false`); unknown values refused by the schema; `discipline check` refuses combinations that
can't work (`queue: merge-queue` without `via: pr`; `via: pr` with no remote), one line each, and warns
when `delivery.unit` and `commits.granularity` disagree, naming both (`delivery.unit` decides). The build
pipeline's delivery stage is filled from these settings as batches are filled from `build:` today
(pipelines.py, pipelines/build.yaml), and a project copy that differs gets the existing settings-drift
warning. The template project.yaml gets a commented `delivery:` block. Nothing changes for a project
without the block. Done: config tests for each key, value and refused combination; pipeline tests that
the defaults reproduce phase 2's pipeline exactly and that a `delivery:` block fills the stage; a drift
warning test.

<!-- What to build, precisely enough for an agent that knows nothing else: the proposal's build step,
the spec sections and decisions it rests on, and what done looks like (the acceptance tests). -->

## Tests

<!-- How this task proves it works: the acceptance tests (named in `acceptance:`, which must exist and
change with the task), and the kinds it needs: property or fuzz tests for parsers, conversions and
invariants; tests against the real service for code that talks to one (E5); a regression test that
fails without the fix. `discipline tasks built` refuses code changed without a test, unless waived
with the reason (`--no-tests "<reason>"`). -->

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->
