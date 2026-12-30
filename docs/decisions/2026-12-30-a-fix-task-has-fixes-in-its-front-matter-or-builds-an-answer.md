---
title: 'A fix task has fixes: in its front matter, or builds an answer that changed what was built'
date: 2026-12-30
kind: product                # product | technical
decided-by: people           # agent | together | people
people: [maintainer]         # who decided (names or roles); empty when an agent decided alone
area: [method]               # one or two of the spec's areas, e.g. invoicing
spec: ["6.1"]                     # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_build.py, plugins/discipline/tests/test_trace.py]                    # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: 'harness-independence#a14' # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

docs/assumptions/harness-independence.md#a14: the maintainer confirmed the option built (the recommended one), ticked in commit 763285d on 2026-12-30.

## Decision

A fix task is a task with `fixes:` in its front matter (it fixes those values), or one built from an answered assumption or review question (`from:`) whose settled line says "changed from what was built"; it then fixes the task that built the guess, as the checklist names it, and gets no `Fixes:` line when the checklist names none. A task building the answer to a blocking question, where nothing was built, and one whose answer kept the guess, fix nothing.

## Alternatives turned down

- Every task with `from:`, including answers to blocking questions: those build something new, so they would count as fixes of nothing.
- Only tasks with an explicit `fixes:` field: tasks from changed answers, the commonest fix, would be missed.
