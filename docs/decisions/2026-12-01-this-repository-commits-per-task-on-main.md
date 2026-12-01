---
title: 'This repository commits per task, on main'
date: 2026-12-01
kind: technical              # product | technical
decided-by: people           # agent | together | people
people: [maintainer]         # who decided (names or roles); empty when an agent decided alone
area: [method]               # one or two of the spec's areas, e.g. invoicing
spec: []                     # the docs/SPEC.md section(s)
tests: []                    # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: 'traceability#a1'      # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

docs/assumptions/traceability.md A1 (traceability §Q1, unanswered when the build started, built on the
recommendation); the maintainer confirmed it on 2026-12-01.

## Decision

Commits here are per task, on `main`, with `Task:` and `Proposal:` trailers (`.claude/review/project.json`
`commits`: by agent, granularity task, since 2026-12-01). Agents commit as the maintainer; the
maintainer pushes.

## Alternatives turned down

- **Per proposal, a branch per proposal squash-merged:** most changes here are one or two tasks, and the
  maintainer pushes from main. Available whenever a proposal runs long; a dated change of the setting.
