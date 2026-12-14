---
title: 'The maintainer confirms the remaining build-workflow, traceability and general assumptions as built'
date: 2026-12-14
kind: product                # product | technical
decided-by: people           # agent | together | people
people: [maintainer]         # who decided (names or roles); empty when an agent decided alone
area: [method]               # one or two of the spec's areas, e.g. invoicing
spec: [§3, §6]               # the docs/SPEC.md section(s)
tests: []                    # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: 'build-workflow#a1'    # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

The maintainer answered in a session on 2026-12-14: "a88: rather rework than left undone. Otherwise, take all your recommendation." The open items were docs/assumptions/build-workflow.md A1, traceability.md A3 and general.md A3.

## Decision

Confirmed as built:
- build-workflow A1: `tasks built --strict` refuses every `.agents/` change except the branch work files
  (`.agents/work/`); under `.claude/review/` it allows history.jsonl, and ledger or trees rows only for
  units the task doesn't touch; everything else is refused.
- traceability A3: unattended runs of /discipline:answers (the build loop, a scheduled `/loop`) process
  only committed ticks; uncommitted ones wait for a session with the user.
- general A3: an affected gate whose `{files}` command is too long runs the full gate and says so;
  `discipline gate --since` without `--affected` is refused with exit 2.

## Alternatives turned down

- Every option not ticked in the items listed above, as each item names it; the maintainer chose the recommended, built option for all of them.
