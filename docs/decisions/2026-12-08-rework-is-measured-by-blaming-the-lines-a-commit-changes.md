---
title: Rework is measured by blaming the lines a commit changes
date: 2026-12-08
kind: technical              # product | technical
decided-by: agent            # agent | together | people
people: []                   # who decided (names or roles); empty when an agent decided alone
area: [records]              # one or two of the spec's areas, e.g. invoicing
spec: ["6"]                  # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_signals.py]  # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: feedback-loop/02       # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

Task feedback-loop/02 builds the rework signal of docs/proposals/feedback-loop.md §3: "lines changed by
a commit without a `Task:` trailer within N days of a task's commit" (N = `retro.reworkDays`, default 14,
answer Q3). The proposal doesn't say how the lines are attributed.

## Decision

For each non-merge commit without a `Task:` trailer made (author time) at most N days after some task
commit, `git diff -U0` against its parent gives the old lines it changed or deleted, and one `git blame
--porcelain` per file (several `-L` ranges) on the parent says which commit wrote each. Lines written by a
task's commit at most N days earlier count as rework of that task commit. Pure additions don't count;
files under docs/, .agents/ and .claude/review/ don't count (people answer and record there). Author time
is used, so a rebase doesn't reset the window. Computed on each `discipline retro`, nothing stored.

## Alternatives turned down

- Counting every line a human commit touches in a file a task changed: counts additions next to an
  agent's code and unrelated edits as rework.
- `git log -L` or per-line `git blame` of the whole file: much slower on large files, same result.
- Storing rework as it happens (a hook at commit time): another record to keep and merge, and commits
  made outside sessions would be missed.
