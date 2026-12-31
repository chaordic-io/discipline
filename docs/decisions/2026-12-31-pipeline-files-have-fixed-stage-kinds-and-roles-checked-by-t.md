---
title: 'Pipeline files have fixed stage kinds and roles, checked by their own rules in pipelines.py'
date: 2026-12-31
kind: technical              # product | technical
decided-by: agent            # agent | together | people
people: []                   # who decided (names or roles); empty when an agent decided alone
area: [build, review]        # one or two of the spec's areas, e.g. invoicing
spec: ["6.9"]                # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_pipelines.py] # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: dag-runner/05          # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

Task dag-runner/05 (docs/proposals/dag-runner.md §3.7): the pipelines a run executes become files people
can read and tune, and a file must not be able to drop a fixed rule of the method.

## Decision

- Each stage kind is done by one fixed role (or by the CLI, with no role); a file names the role, so it
  reads as a full copy, and a role other than the kind's is refused. The role's write access follows from
  the role (`readOnly` must agree), never from the file.
- Every stage that isn't optional (`answers`, `push`) is required, once; the order is a dependency table
  per kind (`AFTER` in `pipelines.py`), so independent stages may be reordered and dependent ones not.
- The rules live in `pipelines.py`, with a small validator of their own, rather than as a schema in
  `config.py`: `config.py` is the loader of the three configs people edit (SPEC §5), and a pipeline's
  rules (order, roles, runners) go beyond a per-key type schema.
- Unknown keys are warnings, as for the configs (§5); `_`-prefixed keys are comments.

## Alternatives turned down

- Letting a file choose any role for a stage: a builder's prompt on a review stage (or a reviewer's on a
  build stage) is never meaningful, and it would let a file turn a read-only step into a writing one.
- Only the rules the proposal names (version, kinds, commit after verify and review, no read-only
  writer, accepted proposals, runners) with every other stage droppable: a file dropping `touched` or
  `record` would silently lose a check or the records.
- A `config.Field` schema in `config.py` for the pipelines: it would make `config.py` read files that are
  not configs, and the ordering and role rules would still need code of their own.
