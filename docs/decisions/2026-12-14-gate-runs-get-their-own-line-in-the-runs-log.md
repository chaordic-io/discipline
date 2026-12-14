---
title: Gate runs get their own line in the runs log
date: 2026-12-14
kind: technical              # product | technical
decided-by: agent            # agent | together | people
people: []                   # who decided (names or roles); empty when an agent decided alone
area: [build]                # one or two of the spec's areas, e.g. invoicing
spec: [6.1]                  # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_tasks.py, plugins/discipline/tests/test_build.py, plugins/discipline/tests/test_signals.py]
superseded-by:               # set later: the file of the decision that replaced it
from: gate-speed/02          # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

Building gate-speed step 2 (docs/proposals/gate-speed.md §3.1): `tasks.run_gate` records each run "in
the current loop run's `runs.jsonl` line, or as its own line outside a loop", keeping the log
append-only and union-merge safe.

## Decision

Every gate run is appended to `.claude/review/runs.jsonl` as a line of its own, when the gate ends,
inside a loop or outside one: `{kind: "gate", started, seconds, passed, scope, tree, tasks, step}`.
`review.runs()` returns only the loop runs (lines without `kind: gate`); `review.gates()` the gate runs.
Retro ties a gate run to a batch through `tasks` and `step` (`verify` from `tasks built`, `commit` from
`build commit`), and to a loop run, when needed, by time (the run's `started`..`finished`). Writing the
line never decides the gate: an unwritable log loses the timing only.

## Alternatives turned down

- Folding the gate runs into the loop run's line: that line is written once, by `discipline build
  record` at the end of the run, after every gate ran; holding gate runs somewhere until then needs a
  second, local pending file and loses them when a loop dies before its Record step, and the CLI can't
  tell reliably whether a loop is running (the workflow sets nothing it can read). A line rewritten in
  place would break the append-only, union-merge rule.
- A separate `gates.jsonl`: one more committed log and `.gitattributes` line for users' repositories
  to migrate, for data that sits naturally beside the runs it belongs to.
