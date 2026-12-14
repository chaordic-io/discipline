---
title: One commit per batch; every commit passes the full gate
date: 2026-12-14
kind: product                # product | technical
decided-by: people           # agent | together | people
people: [maintainer]         # who decided (names or roles); empty when an agent decided alone
area: [build, review]        # one or two of the spec's areas, e.g. invoicing
spec: []                     # the docs/SPEC.md section(s)
tests: []                    # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: docs/proposals/gate-speed.md # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

Discussing gate speed (docs/proposals/gate-speed.md), the maintainer proposed batching small tasks before
running the gate. Asked whether a batch's tasks should each get their own commit with the full gate run
only on the last, the maintainer, 2026-12-14: "I think one commit per batch. Every commit should have run
the gate. We can be flexible on whether a commit is a batch or singular task, based on what makes sense."
And: "Currently output is very high quality, works first time. We don't want to lose that, so we should
tread carefully if batches meaningfully change this."

## Decision

- When the build loop batches tasks, the batch is one commit, carrying every task's `Task:` and
  `Proposal:` trailers. A commit holds a batch or a single task, whichever the batch rules give.
- Every commit passes the full gate on exactly what it contains; the rule in CLAUDE.md is unchanged.
  Affected-only checks verify tasks inside a batch, never a commit.
- Batching must not cost first-time quality: it is introduced carefully, measured against the history
  before it, and shrunk when the signals get worse (the defaults are the proposal's §Q).

## Alternatives turned down

- Per-task commits inside a batch, with the full gate on the batch's last commit only (the merge-queue
  way): the earlier commits would never have passed the full gate.
- No batching (the full gate per task, twice): keeps quality, but the gate's cost grows with the
  codebase on every task.
