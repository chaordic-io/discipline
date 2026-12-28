---
title: discipline orchestrates any agent CLI and builds no harness
date: 2026-12-28
kind: product                # product | technical
decided-by: together         # agent | together | people
people: [maintainer]         # who decided (names or roles); empty when an agent decided alone
area: [build, review]        # one or two of the spec's areas, e.g. invoicing
spec: ["0"]                  # the docs/SPEC.md section(s)
tests: []                    # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: docs/proposals/harness-independence.md # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

The maintainer (2026-12-28): discipline depends on Claude Code, and coming work must also run with Codex
and/or Copilot. They asked whether the method should live outside the harness rather than depend on one
or be ported to each.

## Decision

SPEC §0's non-goal "hosting or orchestrating agents outside Claude Code" is replaced by "building an agent
harness: discipline calls no model API and runs no agent's tool loop; it orchestrates harnesses through
their command lines" (wording confirmed by the maintainer). discipline becomes harness agnostic: its
control flow moves into a DAG runner in the CLI, and Claude Code, Codex, Copilot or another agent CLI
runs each agent step. How it is built is docs/proposals/harness-independence.md.

## Alternatives turned down

- Staying Claude Code only: the coming work needs other harnesses.
- Porting the method to each harness: copies of the control flow drift apart (E2).
- Building our own harness (model API calls, our own tool loop): harnesses do that better and keep
  improving; discipline's value is the method, the records and the checks.
