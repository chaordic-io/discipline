---
title: Gate speed answers; reviewers always know why code changed
date: 2026-12-14
kind: product                # product | technical
decided-by: people           # agent | together | people
people: [maintainer]         # who decided (names or roles); empty when an agent decided alone
area: [build, review]        # one or two of the spec's areas, e.g. invoicing
spec: []                     # the docs/SPEC.md section(s)
tests: []                    # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: docs/proposals/gate-speed.md # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

The gate-speed proposal's questions (docs/proposals/gate-speed.md §Q). The maintainer, 2026-12-14:
"Reviewers should know why something changes. This is fundamental. Let's keep your recommendations."

## Decision

- Reviewers always know why the code they review changed: the review loop gives the reviewer, the
  skeptic and the delta reviewer the tasks that changed each unit (brief, acceptance criteria, proposal,
  the builders' assumptions), and for changes no task records, the commits' messages and the tasks and
  proposals their trailers name. Built first in gate-speed, and for every review, batched or not.
- The default batch size is 1 task (today's behaviour) for every project; a project raises it, and
  `/discipline:retro` may propose a larger batch after 10 batches at the current size with first-time
  quality no worse than the history before batching.
- Tasks that depend on each other may share a batch, once the earlier one passed its acceptance tests and
  the affected gate.
- This repository tries a batch of 3 tasks on its next proposal before recommending batches to users.
- A batch whose full gate fails gets one repair over the whole batch; still failing, nothing is
  committed and the loop stops for a person.
- Everything in gate-speed ships in 0.7.0: it was never tagged or published (the maintainer, the same
  day: "this becomes 0.7.0. It does not exist on Github"), so the earlier answer that gate timing
  waits for 0.8.0 no longer applies.

## Alternatives turned down

- A default batch of 3 for new projects, or everywhere: risks first-time quality before any project has
  measured it.
- Batching only tasks independent of each other: proposals' tasks are mostly chains, so it would rarely
  batch.
- Retro proposing a larger batch after 5 batches, or never: 5 is too few to tell; never leaves the speed
  gain to chance.
- Splitting a failing batch and committing the tasks that pass alone, or stopping at once: splitting
  re-runs the full gate per task, the cost batching avoids; stopping at once gives up a repair that
  usually works for single tasks.
- Review context only for tasks built by the loop: changes made by hand would still be reviewed blind.
