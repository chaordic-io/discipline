---
title: 'A finding''s kind is a slug; defect or question moves to type'
date: 2026-12-08
kind: technical              # product | technical
decided-by: agent            # agent | together | people
people: []                   # who decided (names or roles); empty when an agent decided alone
area: [records]              # one or two of the spec's areas, e.g. invoicing
spec: [6. Quality workflow]  # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_review.py]  # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: feedback-loop/01       # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

Task feedback-loop/01 (docs/proposals/feedback-loop.md §3 "Recording"): findings gain `kind`, a short
kebab-case slug the reviewer chooses (`missing-test`, `unvalidated-input`), so repeats can be counted.
The review loop's finding schema already had a field `kind` with the values `defect` and `question`,
and the history kept `kind: "question"` on open questions so the next run builds them. One field can't
carry both.

## Decision

- `kind` is the slug, as the proposal names it: in the finding schema of `workflows/review-loop.js`, in
  `.claude/review/history.jsonl` and in `discipline review show`. `discipline review record` normalises it
  (lower case, kebab case, at most 40 characters); a row without one reads as `unknown`
  (`review.finding_kind`).
- Whether a finding is a defect or a question moves to `type` (`defect` | `question`), written on every
  new history row.
- Old history stays valid: a row with `kind: "question"` and no `type` is an open question from before
  this change. It is read as `type: "question"` with kind `unknown` (`review.is_question`,
  `review.finding_kind`), and `review record` converts such a row the same way.

## Alternatives turned down

- Keep `kind` for defect or question and give the slug another name (`category`, `topic`): no rename,
  but the proposal, the decision behind it and the later tasks (signals, report, retro) all speak of a
  finding's `kind`; two names for one idea across the docs and the code would mislead.
- Put the slug into `kind` and keep `question` as one of its values: a reserved word inside a free
  slug, and every reader would have to tell a question from a finding whose kind is "question".

## Conventions taken during the build

- A slug longer than 40 characters is cut; one that normalises to nothing is dropped (read as `unknown`).
