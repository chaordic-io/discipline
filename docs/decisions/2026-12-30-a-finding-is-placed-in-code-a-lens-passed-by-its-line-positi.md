---
title: A finding is placed in code a lens passed by its line position
date: 2026-12-30
kind: product                # product | technical
decided-by: people           # agent | together | people
people: [maintainer]         # who decided (names or roles); empty when an agent decided alone
area: [method]               # one or two of the spec's areas, e.g. invoicing
spec: ["6.1"]                     # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_signals.py]                    # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: 'harness-independence#a16' # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

docs/assumptions/harness-independence.md#a16: the maintainer confirmed the option built (the recommended one), ticked in commit 763285d on 2026-12-30.

## Decision

A confirmed defect (fixed, or rejected by the fixer; questions aside) escaped an earlier review when the latest real pass of the same unit and lens before it, through the tree that pass recorded (its trees.jsonl row written at the same time), already held the finding's line: the line is not among those changed between that tree and the tree the finding was raised on. The line is judged by position, so a finding about new code that points at an unchanged line counts.

## Alternatives turned down

- By the line's text appearing anywhere in the file in the passed tree: common lines (a closing bracket, a return) would match by chance.
- Any earlier pass of the unit, whatever lens: a lens that never looked for that kind of defect would be blamed for it.
