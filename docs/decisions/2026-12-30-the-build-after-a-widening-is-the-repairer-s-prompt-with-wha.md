---
title: 'The build after a widening is the repairer''s prompt with what was widened, and the one repair still follows'
date: 2026-12-30
kind: technical              # product | technical
decided-by: agent            # agent | together | people
people: []                   # who decided (names or roles); empty when an agent decided alone
area: [build]                # one or two of the spec's areas, e.g. invoicing
spec: [6.1, 6.6]             # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_build_loop.py, plugins/discipline/tests/test_prompt.py] # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: tasks-cover-their-files/04 # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

docs/proposals/tasks-cover-their-files.md §3.6 says the loop "builds the task once more, with the brief
saying what was widened and why", and leaves open which prompt that build gets and how it relates to the
one repair a task already has.

## Decision

- The build after a widening is a `repairer` agent (`discipline prompt repairer <id> --input FILE`), its
  input `{"fixing": what the agent before it reported as not done, "widened": [{path, why}]}`; the prompt
  says what was widened and why, and that it was the task's one widening. Its steps are
  `resume-widened:<id>`, `rebuild:<id>`, `built-widened:<id>` (and `release-widened:<id>` when nothing
  integrates after it), apart from the repair's own `resume:`, `repair:`, `built-again:`, `release:`.
- It does not use up the task's one repair: when its verification fails, and no repair has run yet, the
  repair still follows. So a task gets at most three builds: the builder, the build after the widening,
  and the repair, each at most once.
- It counts among the run's `repairs` in the runs log (a builder run after the first).

## Alternatives turned down

- **A new prompt role (`widened-builder`)**: a second role with the same text as the repairer's except
  one paragraph; the repairer's input file already carries what only the loop knows (SPEC §6.6), so an
  optional key is the smaller change.
- **The build after the widening is the repair**: a task whose builder needs paths would then get no
  repair at all when that build's verification fails, which stops the loop for something one repair
  usually fixes.
- **Not counting it in `repairs`**: the runs log would then hide a builder run that cost tokens.
