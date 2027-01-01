---
title: 'A build run''s result says nothingLeft when its plan had nothing more to build'
date: 2027-01-01
kind: technical              # product | technical
decided-by: agent            # agent | together | people
people: []                   # who decided (names or roles); empty when an agent decided alone
area: [build]                # one or two of the spec's areas, e.g. invoicing
spec: [§6.9]                 # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_run_cli.py]   # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: dag-runner/16          # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

Building docs/decisions/2027-01-01-a-foreground-run-exits-3-when-it-stopped-with-work-left.md: a foreground
build run exits 0 only when nothing is left to build. A build's result told "task limit reached (N)" apart
from "nothing left to build" / "nothing ready" only through its `stopped` text: both end in the same branch
of `Build.rounds` and set the same keys.

## Decision

`run_build.Build.rounds` sets `nothingLeft: true` in the result where its last plan picked nothing and the
task limit (`--max`) was not reached. `run.nothing_left(kind, result)` decides the foreground exit from the
result's fields only: a build has nothing left when `nothingLeft` is true and none of `budget`,
`awaitingApproval`, `approvedUncommitted`, `reviewHeld`, `reviewPending`, `deliveryWaits`, `failures` is set;
a review when it was not aborted or stopped (usage guard, budget), no unit failed or was partial, no stale
unit remains, its record was written and its gate did not fail. 0 then, 3 (`run.WORK_LEFT`) otherwise, 1 for
a refusal, a failed run or a stop.

## Alternatives turned down

- Matching the `stopped` message ("nothing left to build"): messages are wording, and the brief rules it out.
- Inferring the task limit from `started >= --max` in run.py: duplicates the build's own limit logic and
  would go wrong if the limit's meaning changes (a batch, a resume counting earlier tasks).
