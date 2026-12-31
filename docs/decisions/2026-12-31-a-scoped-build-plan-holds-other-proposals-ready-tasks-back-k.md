---
title: 'A scoped build plan holds other proposals'' ready tasks back, keeping every task in the plan'
date: 2026-12-31
kind: technical              # product | technical
decided-by: agent            # agent | together | people
people: []                   # who decided (names or roles); empty when an agent decided alone
area: [build]                # one or two of the spec's areas, e.g. invoicing
spec: [6.9]                  # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_build.py, plugins/discipline/tests/test_run_cli.py] # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: dag-runner/13          # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

Task dag-runner/13 builds `discipline run build --proposal P ...` (docs/proposals/dag-runner.md §3.1), which
needs `discipline build plan --proposal P ...` to plan only those proposals' tasks.

## Decision

`build.plan(only=...)` scopes the plan in `build.py`, around `tasks.plan`, without changing it: every task
is still given to `tasks.plan`, but the ready tasks of other proposals are passed as not ready (a copy with
status `draft`), so none is picked; their building tasks keep claiming their paths and every task still
counts for dependencies. A task of the scope that depends on a held-back task waits, its reason rewritten
to "depends on X (ready, outside the plan's proposals)". The lists the plan returns (waiting, blocked,
reviewPending, approval, toSlice, skipped) keep only the scope's entries, and `proposals` names the scope.
The run checks each name against the target branch (`git cat-file`) before anything is made, and passes the
names to every round's `build plan`. docs/SPEC.md §6.9 "The run commands".

## Alternatives turned down

- **Filtering the task list before `tasks.plan`:** another proposal's building tasks would stop claiming
  their paths, and a dependency on another proposal's task would read as "doesn't exist".
- **Planning everything and filtering `selected` afterwards:** another proposal's ready tasks would still
  take the plan's slots and claim their paths, so the scope's tasks would wait as "queued" or "overlap"
  behind tasks this run never builds.
- **A scope parameter in `tasks.plan`:** cleaner, but `tasks.py` was outside the task's paths, and `tasks
  plan` has no use for it yet; worth doing if `tasks plan --proposal` is ever wanted.
