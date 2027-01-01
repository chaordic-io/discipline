---
title: 'Change: Does a build that stops with ''nothing ready: every remaining task waits'' exit 0 or 3 → 3: remaining tasks still '
proposal: docs/proposals/dag-runner.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/src/discipline/run.py, plugins/discipline/tests/test_run_cli.py] # the paths this task changes; nobody else edits them meanwhile
depends-on: []               # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [§6.9]                 # the docs/SPEC.md section(s)
acceptance: []               # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
from: 'docs/assumptions/dag-runner.md#a94' # the answered assumption it builds (docs/assumptions/…#aN): the answer approves it
started: '2027-01-01T18:20:07.617Z'
base: 8d4d4dc4d4559dbb0e73c505b9b5c84cab011583
built: '2027-01-01T18:22:41.341Z'
built-tree: 2b0fb865bb559c1f2ed85ff83917aa41fd77a762
units: [records]
blocked-by:
---

## Brief

Does a build that stops with 'nothing ready: every remaining task waits' exit 0 or 3? Answer: 3: remaining tasks still wait on something (Wille Faler, 2027-01-01; docs/decisions/2027-01-01-a-foreground-build-whose-remaining-tasks-all-wait-exits-3.md; was docs/assumptions/dag-runner.md#a94). Where: — built (task dag-runner/16 · plugins/discipline/src/discipline/run.py nothing_left()). The brief lists 'nothing ready' among the 0 conditions. The waiting tasks are waiting on dependencies or questions, not on anything the run could do.

Build the decision: in run.py's `nothing_left()`, a build whose last plan stopped with "nothing
ready" while tasks still wait (on a dependency outside the run, or a question) is not "nothing left":
the foreground run exits 3 (`WORK_LEFT`). 0 only when the last plan had nothing ready and nothing
waiting; tasks not in the plan at all (drafts) don't count. Use the build result's fields (its
`waiting` list, or add one if the result doesn't carry it), not its message text. SPEC §6.9 (the
`--foreground` paragraph) already states it. Done: a test in test_run_cli.py with the fake runner where
the only remaining task depends on a task outside the run's proposals (exit 3), next to the existing
nothing-left test (exit 0).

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
