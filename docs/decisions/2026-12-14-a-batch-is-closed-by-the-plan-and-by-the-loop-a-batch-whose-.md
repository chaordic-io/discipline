---
title: A batch is closed by the plan and by the loop; a batch whose gate still fails goes back to building
date: 2026-12-14
kind: technical              # product | technical
decided-by: agent            # agent | together | people
people: []                   # who decided (names or roles); empty when an agent decided alone
area: [build]                # one or two of the spec's areas, e.g. invoicing
spec: [6.1]                  # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_build.py, plugins/discipline/tests/test_build_loop.py] # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: gate-speed/05          # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

Building batches in the build loop (docs/proposals/gate-speed.md §3.4, task gate-speed/05). The proposal
says when a batch closes and what happens when its full gate fails, but not where the closing rules
live, how a dependent task starts before the earlier one is reviewed, or what "the tasks stay building"
means for tasks `discipline tasks built` already marked built.

## Decision

- The closing rules are one pure function, `build.batch_closes` (with `build.batch_limits`), table
  tested. `discipline build plan --batch <ids>` applies all of them with the open batch and the queue,
  and returns `batch.close`. The workflow applies the first three (a task that stands alone, N tasks,
  M lines) itself right after a verification (`full` in build-loop.js, the same words), so a batch of one
  task closes in the round that built it, with no extra plan step: the default stays exactly today's
  round. Tests pin both to the same table.
- The open batch is passed explicitly (`--batch <ids>` to `build plan` and `build prepare`), not
  inferred: built tasks in it count as done for dependencies there and nowhere else.
- While a batch is open, tasks join one at a time and in place: its work is uncommitted, and parallel
  worktrees start from HEAD.
- A batch's repair is confined by a task file naming every task and their joint paths
  (`build repair <ids>`), whose id is not a task id, so `discipline gate --affected` compares with HEAD:
  the whole batch's work. The repair is reviewed (the review loop again, incremental) before the commit.
- A batch whose gate still fails after its repair is put back to `building` (`build reopen`): base kept,
  `built` and `built-tree` cleared. Left `built`, its tasks would count as done once reviewed, and the
  tasks depending on them would start on code that fails the gate.

## Alternatives turned down

- The closing rules only in the workflow: not testable as pure functions in Python, and the plan's
  rules (nothing ready, the next task stands alone) need the queue anyway.
- Always asking `build plan` whether to close, even after a verification that fills the batch: one
  more agent step per task for every project, the default included.
- Each task of a failed batch verified again with `tasks built --strict` after the repair: a task's
  strict check compares from its own base, so an earlier task would see the later tasks' changes as
  outside its paths.
- Marking a failed batch `blocked`: `tasks built` needs `building`, and making it ready again would
  start it from a new base, losing what it changed.
- The batch's tasks claiming their paths against the next task: chains of tasks often touch the same
  files, and the maintainer's answer (§Q-a 2) wants dependent tasks batched.
