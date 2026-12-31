---
title: 'Runner liveness reads process-tree CPU time from ps, not streamed harness output'
date: 2026-12-31
kind: technical              # product | technical
decided-by: agent            # agent | together | people
people: []                   # who decided (names or roles); empty when an agent decided alone
area: [build, review]        # one or two of the spec's areas, e.g. invoicing
spec: ["6.9"]                # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_runners.py] # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: dag-runner/02          # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

docs/proposals/dag-runner.md §2 left open, marked (verify) for step 2, whether process-tree CPU time is
enough to tell a working harness from a stalled one, or whether adapters need streamed output
(`claude -p --output-format stream-json --verbose`).

## Decision

A node is stalled when its idle limit (default 10 minutes) passes with no new output on its standard
output or error and no CPU time gained by its process tree, read with `ps -A -o pid=,ppid=,time=` every
few seconds (`runners.supervise`, `runners.Liveness`). Gains are compared with each process's time at the
last activity, not at the last sample, and a process new since then counts all of its time, so slow work
adds up although Linux `ps` counts whole seconds. A stalled node, or one past its ceiling, has its process
group (it is started in a session of its own) ended: TERM, then KILL after a grace period. Adapters use
the harness's single JSON output; streamed output is not needed for liveness, and if an adapter ever uses
it, its lines count as output with no change to the check. Shown with real child processes in
`tests/test_runners.py`; docs/SPEC.md §6.9 "Runners".

## Alternatives turned down

- **Streamed output as the liveness signal** (`--output-format stream-json`): ties liveness to one
  harness's streaming format, and every adapter would need a parser for its own; a harness running a
  four-minute gate prints nothing but uses CPU, which the process tree sees anyway.
- **Output only, no CPU:** a silent gate run or a long build would be stalled and killed.
- **Comparing each sample with the previous one:** with whole-second `ps` times, a process using under a
  second per poll interval would never show a gain.
- **Reading `/proc` directly:** finer times and the CPU of reaped children, but Linux only; `ps` works on
  Linux and macOS.

## Conventions taken during the build

- Not yet checked against a live Claude Code session waiting on a long model turn: task dag-runner/03's
  live suite should time one. If a harness shows less than a second of CPU in its idle limit while
  working, its adapter can add streamed output then.
