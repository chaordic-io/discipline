---
title: Review context is computed from the records and carried by the plan
date: 2026-12-14
kind: technical              # product | technical
decided-by: agent            # agent | together | people
people: []                   # who decided (names or roles); empty when an agent decided alone
area: [review]               # one or two of the spec's areas, e.g. invoicing
spec: [6.2]                  # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_review_context.py] # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: gate-speed/01          # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

Task gate-speed/01 (docs/proposals/gate-speed.md §3.5): reviewers must always know why the code they
review changed, and the plan step gathers it per unit.

## Decision

- `discipline review context` is worked out each time from what is already recorded (the task files'
  `units`, `built`, `base` and `built-tree`, `trees.jsonl` and the ledger, the assumption checklists, git
  history with its `Task:` / `Proposal:` trailers, `git status`). Nothing new is stored. The code lives in
  `trace.py` (`review_context`, `context_markdown`), next to the other readings of trailers and checklists;
  `review.py` only adds the command and the plan's `why`.
- `discipline review plan` puts the text into each selected unit as `why`, and the workflow puts it into
  the prompts, so the reviewer, the skeptics and the delta reviewer get the same text and none of them
  has to run a command for it.
- A commit counts as explaining a change only when it touched one of the unit's changed files that no
  listed task covers, and left that file different from the reviewed tree (so committing reviewed code,
  as `build commit` does after the review, and a change undone later, explain nothing).
- A record that can't be read puts the reason in `why`; it never fails the plan.

## Alternatives turned down

- Reviewers running `discipline review context <unit>` themselves: the skeptic and the delta reviewer
  would each have to run it for several units, and a model may skip a step; the prompt text is certain.
- Storing each task's context with the review state when it is built: a second copy of the task files
  that goes stale when a brief or an assumption changes.
- Listing every commit since the last review: commits of reviewed code (the build loop commits after the
  review) would show up as unexplained changes.
- Including a lens's context files (a contract outside the unit): they change for reasons of their own,
  and their commits would crowd out the unit's.

## Conventions taken during the build

- At most the last 200 commits that touched the unit are looked at for the 10 listed.
- `--json` always prints every key, with empty lists when nothing is known; the text output is empty then.
