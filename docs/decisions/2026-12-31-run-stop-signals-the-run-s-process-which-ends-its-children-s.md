---
title: 'run stop signals the run''s process, which ends its children''s process groups and leaves the run resumable'
date: 2026-12-31
kind: technical              # product | technical
decided-by: agent            # agent | together | people
people: []                   # who decided (names or roles); empty when an agent decided alone
area: [build]                # one or two of the spec's areas, e.g. invoicing
spec: ["6.9"]                # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_run_cli.py] # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: dag-runner/09          # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

Building `discipline run stop` (dag-runner task 09, proposal §3.1, §2 "Processes"): the brief says a stop
ends the run's agents "(a signal to the process group)" and leaves the run resumable, and that the run's
`kind: run` line is written for a stopped run too.

## Decision

- `run stop` sends TERM to the run's process only. The run's process handles it (and Ctrl-C) by ending the
  process groups its descendants lead (agents, command nodes and their gates, each started in a group of
  its own by `runners.supervise` and the gate), TERM then KILL after a few seconds, and raising
  `StopRequested` (a BaseException) in its main thread, so the program stops where it is.
- The nodes that were running are left unfinished: a `node-stopped` event each, so a resume runs them again
  from their snapshots; the executor never records them as failed.
- The stop's `kind: run` line goes into the run's worktree's runs log with `interrupted: true`; a resume
  removes it (and its step lines) first, so the resumed run's own record is its only line.
- A run that doesn't end within a minute is killed with its agents' groups, and `run stop` records the stop.

## Alternatives turned down

- **killpg on the run's own group:** the run's group also holds the in-process git commands (a delivery's
  `git merge --ff-only` in the person's checkout, under the delivery lock); a TERM there could cut one off
  and leave an index lock in a person's checkout. And the agents are not in that group anyway.
- **Throwing `Stopped` into the program, as a budget does:** the program would run its final steps and
  record the run as ended; a resume replays the program without the throw, so it would take another path
  than the recorded one, and the record node, already done, would keep the stopped run's totals.
- **Letting the stopped nodes finish as failed:** a resume reruns only nodes that never finished, so the
  stopped work would count as a failure instead of running again.
- **Writing the stopped run's line into the person's checkout:** the person's checkout is never written to
  by a run (§6.9 "Run worktrees").
