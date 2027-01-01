---
title: 'Change: What exit code does a foreground run return → Non-zero whenever the run stopped for anything other than ''nothing'
proposal: docs/proposals/dag-runner.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/src/discipline/run.py, plugins/discipline/tests/test_run_cli.py, plugins/discipline/src/discipline/run_build.py] # the paths this task changes; nobody else edits them meanwhile
depends-on: []               # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [§6.9]                 # the docs/SPEC.md section(s)
acceptance: []               # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
from: 'docs/assumptions/dag-runner.md#a66' # the answered assumption it builds (docs/assumptions/…#aN): the answer approves it
started: '2027-01-01T17:20:41.048Z'
base: 2e94867f3941d772d0e80d5be65701074303448c
built: '2027-01-01T17:26:31.886Z'
built-tree: 9c560b954ae21f50c897b4e94822d496d73943cc
units: [records]
blocked-by:
widened: [plugins/discipline/src/discipline/run_build.py] # the paths the build loop added to `owns` (`discipline build widen`): once per task
---

## Brief

What exit code does a foreground run return? Answer: Non-zero whenever the run stopped for anything other than 'nothing left to build' (Wille Faler, 2027-01-01; docs/decisions/2027-01-01-a-foreground-run-exits-3-when-it-stopped-with-work-left.md; was docs/assumptions/dag-runner.md#a66). Where: — built (task dag-runner/09 · plugins/discipline/src/discipline/run.py foreground()). The spec doesn't say. CI may want a non-zero exit when a gate fails after its repair.

Build the decision: a foreground run (`discipline run build|review --foreground`, `run resume
--foreground`) exits 0 when it ended with nothing left to do (nothing ready, nothing waiting for review
or approval, no stale unit left for a review); 3 when it stopped for anything else (a budget, the task
limit `--max`, a failing gate after its repair, an incomplete review, a delivery that waits, a task
waiting for a person's approval); and 1, as now, for a refusal, a failed run or a stop. Work out
"nothing left" from the run's result (its `stopped` reason and what it reports as next/waiting), not by
matching message text; if the result doesn't say it, add a field to it. A detached start keeps exiting
0 once the run is made. SPEC §6.9 (the `--foreground` paragraph) already states it; update `run
--help`'s text if it names the exit codes. Done: tests in test_run_cli.py for each case (nothing left
0, a budget stop 3, the task limit 3, a refusal 1), with the fake runner.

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

- run.py: `nothing_left(kind, result)` decides the foreground exit from the result's fields (0 / `WORK_LEFT` = 3 / 1);
  `foreground()` takes the run's kind. A review's result already says it (aborted, stoppedForQuota, budget,
  failedUnits, partialUnits, remainingUnits, recordOk, gate.passing). A build's does not: the task limit is told
  apart from "nothing left to build" only by its message, so the build result needs a `nothingLeft: true` field
  set by `run_build.Build.rounds` where its last plan picked nothing and the task limit was not reached
  (needs plugins/discipline/src/discipline/run_build.py, not owned by this task in its first build).

- Paths widened by the build loop: plugins/discipline/src/discipline/run_build.py (plugins/discipline/src/discipline/run_build.py: The brief says to work out 'nothing left' from the run's result, not its message text, and to add a field if the result doesn't say it. A build result only tells 'task limit reached (N)' apart from 'nothing left to build' / 'nothing ready' through its `stopped` text: both take the same `not picked` branch in `Build.rounds` and set the same keys. The fix is to set `self.results["nothingLeft"] = True` in that branch when `self.started < limit`. run.py's `nothing_left` already reads that field. Until it exists, every build exits 3, and 2 tests in test_run_cli.py fail.); listed as docs/assumptions/dag-runner.md#a97; dag-runner/17 ordered after it.
