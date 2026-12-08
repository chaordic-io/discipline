---
title: 'Feedback loop: overlays in this release, evals separate'
date: 2026-12-08
kind: product                # product | technical
decided-by: people           # agent | together | people
people: [maintainer]         # who decided (names or roles); empty when an agent decided alone
area: [method, records]
spec: []                     # the docs/SPEC.md section(s)
tests: []                    # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: docs/proposals/feedback-loop.md # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

The feedback-loop proposal's questions (docs/proposals/feedback-loop.md §Q). The maintainer, 2026-12-08:
"In terms of questions: recommended, except 1, we go with b." Then, on evals: "I think we do another
Eval proposal?", and accepted the proposal.

## Decision

- Scope of 0.7.0: signals (`discipline retro`), the visual report (`discipline report`), the
  `/discipline:retro` skill, recording (`kind`, `runs.jsonl`), and project overlays
  (`.agents/overlays/`). Eval sets for the method's prompts are a separate proposal.
- The retro's changes come as a proposal; accepting it approves them.
- Rework window: 14 days, configurable (`retro.reworkDays` in `.claude/review/project.json`).
- Lessons for any project: the retro drafts an issue text; the maintainer decides whether to send it.

## Alternatives turned down

- Signals, report and retro only, overlays later (recommended at first): the maintainer wanted overlays now.
- Evals in this release: kept separate, to be designed on their own proposal.
- The retro applying changes itself as assumptions: these files steer every later run (E10).
- A 7-day window, or until the next release tag.
- Leaving upstream lessons out.
