---
title: 'Commits without task trailers are a gate warning, not a failure'
date: 2026-12-01
kind: product                # product | technical
decided-by: people           # agent | together | people
people: [maintainer]         # who decided (names or roles); empty when an agent decided alone
area: [method]               # one or two of the spec's areas, e.g. invoicing
spec: []                     # the docs/SPEC.md section(s)
tests: []                    # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: 'traceability#a2'      # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

docs/assumptions/traceability.md A2 (traceability §Q2, unanswered when the build started, built on the
recommendation); the maintainer confirmed it on 2026-12-01.

## Decision

`discipline check` warns about commits since `commits.since` that carry no `Task:` or `Proposal:`
trailer; it never fails on them. Never committing broken code stays the only hard rule for commits.

## Alternatives turned down

- **Fail the gate, with an explicit `Task: none` for commits outside any task:** small fixes outside any
  task are legitimate, and a failing gate over a missing trailer would block a correct commit.
