---
title: 'A project''s own copy of a workflow keeps working in 0.9.0'
date: 2026-12-30
kind: product                # product | technical
decided-by: people           # agent | together | people
people: [maintainer]         # who decided (names or roles); empty when an agent decided alone
area: [method]               # one or two of the spec's areas, e.g. invoicing
spec: []                     # the docs/SPEC.md section(s)
tests: []                    # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: 'harness-independence#a22' # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

docs/assumptions/harness-independence.md#a22: the maintainer confirmed the option built (the recommended one), ticked in commit 763285d on 2026-12-30.

## Decision

The 0.9.0 migration note promises a project that runs its own copy of a workflow that the copy keeps working: the commands take what they took before, and per-step records are optional. Its agents keep the copy's prompts and its runs log no steps; to get the CLI's prompts and the step records, the project takes the plugin's new workflow again (CHANGELOG, Unreleased, Migration, "The prompts.").

## Alternatives turned down

- Requiring such projects to re-copy the workflow: a breaking step the code doesn't need.
