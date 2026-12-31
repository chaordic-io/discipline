---
title: 'Deprecation when the verdict is equivalent: the build-loop and review-loop skills start the runner and say the workflows are deprecated; README, CHANGELOG, pinning tests'
proposal: docs/proposals/runner-benchmark.md
status: draft                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/skills/build-loop/, plugins/discipline/skills/review-loop/, README.md, CHANGELOG.md, plugins/discipline/README.md, plugins/discipline/tests/test_plugin.py, docs/SPEC.md] # the paths this task changes; nobody else edits them meanwhile
depends-on: [runner-benchmark/07] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [6.9]                  # the docs/SPEC.md section(s)
acceptance: []               # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
---

## Brief

docs/proposals/runner-benchmark.md §3.7 and build step 8. Only when the maintainer's verdict is
equivalent: the build-loop and review-loop skills start `discipline run build|review` (detached,
followed with `run status`) and say the workflows are deprecated; the workflows stay callable by name
until phase 8. README, CHANGELOG (0.9.0, with a migration note: nothing changes in users' files), the
plugin README and SPEC §6.9. When the verdict is worse, this task is dropped and each difference becomes a
task.

## Tests

tests/test_plugin.py pins that each deprecated skill names its replacement and that no prompt claims a
command that doesn't exist.

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->
