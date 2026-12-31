---
title: 'Run status reads a run from outside it: stalls by two CPU samples, the ETA over the graph known plus expected growth'
date: 2026-12-31
kind: technical              # product | technical
decided-by: agent            # agent | together | people
people: []                   # who decided (names or roles); empty when an agent decided alone
area: [runner]               # one or two of the spec's areas, e.g. invoicing
spec: ['6.9']                # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_runstatus.py, plugins/discipline/tests/test_eta.py]
superseded-by:               # set later: the file of the decision that replaced it
from: docs/proposals/dag-runner.md # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

Task dag-runner/10 builds `discipline run status` with stalls and an ETA (the proposal's §3.8). The run's
own process supervises its nodes (`runners.supervise`, `Liveness`) but records no heartbeat or CPU sample in
its events, and its program adds nodes one step at a time, so the graph never holds the rounds still to
come.

## Decision

- `run status` is read-only and works from outside the run: a running node past its idle limit since its
  last event is a stall only when the run's process tree gained no CPU time across two process-table
  samples one second apart, taken only when some node is past its limit. CPU anywhere in the run's tree
  counts for all its nodes.
- The ETA (`eta.py`, pure) schedules the graph's unfinished nodes as the executor does (order added, each
  kind's concurrency, resource overlap), with durations from earlier runs' step lines (agents) and event
  logs (other nodes), and weights the nodes the run is expected to add by their past frequency. It does
  not guess the rounds the plan hasn't made; it is labelled a lower bound before the first batch closes.
- The concurrency is what the events show (the most nodes of a kind running at once), at least the run's
  `concurrency` option, rather than loading the pipeline again from the run's worktree.

## Alternatives turned down

- Have the executor write heartbeats and CPU samples into the events, so status reads stalls from the log:
  it changes the executor and the event volume of every run (task 07's paths); possible later.
- Report a stall from the event times alone: a four-minute gate run would look stalled.
- Estimate the remaining rounds from `build plan` (tasks ready, the task limit): a second plan per status
  call, with the build's settings and quota, for an estimate the proposal labels a lower bound early anyway.
- Load the run's pipeline file for its concurrency: reads settings and pipelines from a worktree that may
  be gone, for a number the events show.
