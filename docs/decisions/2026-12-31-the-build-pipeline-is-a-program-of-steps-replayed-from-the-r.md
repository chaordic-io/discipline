---
title: 'The build pipeline is a program of steps, replayed from the run''s events on resume'
date: 2026-12-31
kind: technical              # product | technical
decided-by: agent            # agent | together | people
people: []                   # who decided (names or roles); empty when an agent decided alone
area: [build]                # one or two of the spec's areas, e.g. invoicing
spec: ["6.9"]                # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_run_build.py] # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: dag-runner/07          # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

Task dag-runner/07: the executor turns the build pipeline into a graph and runs it at parity with
`workflows/build-loop.js` (69 scenarios in `tests/test_build_loop.py`), with growth bounded and a resume
from the event log after a crash (docs/proposals/dag-runner.md §3.2, §3.4, §4: "not a line-by-line
translation"; the parity scenarios are the measure).

## Decision

The pipeline's control flow is a Python generator (`run_build.Build`): it yields one step, or several
that may run at once, and is sent each step's outcome. The executor (`run.Executor`) adds each step to
the graph as it is asked for, the first by `add`, every later one as growth of a finished node of a named
kind under the pipeline's bounds (rounds, steps per round, one repair and one widening per task, one
batch repair per commit), runs it, records it in the events, and sends the outcome back. Nothing is added
ahead of time, so a failed step blocks nothing; the program reads the outcome and decides. On resume the
graph is rebuilt from the events and the program runs again from its start: each step whose node finished
gets its recorded outcome without running, so the program reaches the same state, and the first unfinished
node runs again from its snapshot. The program is deterministic in its outcomes for this (no clock, no
reads of its own; the run's start time comes from `run.json`). docs/SPEC.md §6.9, "The executor" and "The
build pipeline".

## Alternatives turned down

- **The whole round's sub-graph added up front, with edges, and handlers per node kind:** a task's steps
  after its builder depend on what the builder answered (a blocking question, `needsPaths`, unfinished),
  and the batch's close on which tasks verified, so most nodes would be added late anyway; with edges in
  advance, a failed step blocks its successors, while the build loop goes on beside a failed task. The
  workflow's branches would be scattered across handlers, which makes parity harder to keep and to check.
- **A state machine whose state is folded from the finished nodes:** the same replay, with the control
  flow spread over transitions; turned down for the same reason.
- **Growth that counts along one chain of every node** (each step grown by the step before it): the
  graph's bound counts a kind along the chain of expansions, so a second task's repair would count the
  first's and be refused. Steps grow from their scope instead: a round's from its `build plan` node, a
  task's repair and widening from its builder node, a batch repair from its commit node.
