---
title: 'Only the files a batch commit''s fix tasks own count as its fix'
date: 2026-12-30
kind: product                # product | technical
decided-by: people           # agent | together | people
people: [maintainer]         # who decided (names or roles); empty when an agent decided alone
area: [method]               # one or two of the spec's areas, e.g. invoicing
spec: ["6.1"]                     # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_signals.py]                    # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: 'harness-independence#a19' # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

docs/assumptions/harness-independence.md#a19 and docs/assumptions/general.md#a4 (the same rule, raised by two reviews: the code, then its missing spec text): the maintainer confirmed the option built (the recommended one), ticked in commit 763285d on 2026-12-30.

## Decision

When a commit names fix tasks and tasks that are not fix tasks (a build-loop batch), escaped defects blame only the changed or deleted lines in the files the fix tasks own (`paths`). A commit whose tasks are all fix tasks, or that has only a hand-written `Fixes:` and no `Task:`, is blamed whole. SPEC §6.1 (a) states the rule.

## Alternatives turned down

- Blaming the whole commit whenever it names a fix task: the other tasks' ordinary edits of reviewed code would count as escaped defects.
- Skipping mixed batch commits (counted apart as untold): a real fix in a batch would never count.
