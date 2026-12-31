---
title: 'The runner''s command nodes run the CLI in the run''s worktree'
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

Building the executor of docs/proposals/dag-runner.md (task dag-runner/07), whose brief says command
nodes "call the CLI's functions in-process". The CLI's modules bind their paths to the repository they
are imported in, at import time: `review.ROOT` is found once (`find_root`, the git repository around the
current directory), and `review.STATE`, `review.RUNS`, `build.STATE`, `assumptions.DIR`,
`decisions.DIR` and others are built from it. The runner works in the run's own worktree
(`.discipline/worktrees/<run>/`), never in the checkout it was started from, so a call in the runner's
process would act on the wrong checkout.

## Decision

A command node runs the CLI's own command, `python -m discipline <argv>` (this package on `PYTHONPATH`),
as a subprocess in the run's worktree (or a task worktree in it), in a process group of its own and
supervised for its idle limit and ceiling (`runners.supervise`), with `DISCIPLINE_RUN` set to the run
and the GIT_* variables a hook exports dropped. The node keeps its exit status, the end of its output
and the last JSON line it printed, which is what the workflows' bookkeeping steps read too. The functions
that take a path (the delivery, `worktrees.deliver`; the claims) are called in the runner's process.
docs/SPEC.md §6.9, "The executor".

## Alternatives turned down

- **Calls in the runner's process, with the module paths patched to the worktree** (as some tests patch
  `review.ROOT`): about fifteen modules build constants from the root at import, so every one would have
  to be re-rooted, and parallel task worktrees would need different roots at once in one process; any
  constant missed acts on the person's checkout, which the runner must never build in.
- **Reworking every module to take its root as an argument:** the right shape in the long run, but a
  change across the whole CLI, outside this task's paths; it can replace the subprocesses later without
  changing the pipeline, which only sees each command's status, output and JSON.
- **One long-lived worker process rooted in the worktree, taking commands over a pipe:** saves the start
  of a Python process per command (about a tenth of a second, small beside a gate run or an agent), at
  the cost of a protocol and of state kept between commands; not worth it yet.
