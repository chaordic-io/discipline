---
title: 'Escaped defects are read from blame and the review trees, never stored'
date: 2026-12-29
kind: technical              # product | technical
decided-by: agent            # agent | together | people
people: []                   # who decided (names or roles); empty when an agent decided alone
area: [method]               # one or two of the spec's areas, e.g. invoicing
spec: [§6.1]                 # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_signals.py, plugins/discipline/tests/test_trace.py, plugins/discipline/tests/test_build.py] # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: harness-independence/04 # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

Build step 4 of docs/proposals/harness-independence.md (§3.12) adds a `Fixes:` trailer and an
`escaped` signal to `discipline retro`: fixes of reviewed lines, and findings in code the same lens
passed before. The records had to say which lines were reviewed, and when, without a new store.

## Decision

- Like every other signal, `escaped` is computed from what the repository already records, never stored:
  git (the `Fixes:`, `Task:` and `Verified:` trailers, and `git blame` on each fix's parent), the task
  files (which tasks are fix tasks, when they were built), the review ledger (when a task's units were
  reviewed) and `.claude/review/trees.jsonl` with the history's `run` (the tree each finding was raised
  on and the tree each pass was marked at).
- A fix's lines are reviewed when the commit that wrote them says `review` on its `Verified:` line, or a
  task it names had every lens of its units reviewed by the time of the fix (`reviewed_at`, the one
  judgement `discipline tasks` uses).
- A finding escaped when the latest real pass of its (unit, lens) before it was raised has a recorded
  tree that already held its line: the line is not among those `git diff -U0 <passed tree> <raised tree>`
  adds. The pass's tree is the unit's trees.jsonl row written with the ledger row (the same `at`, as
  `review mark` writes both). Where the records can't place a finding, it is counted apart (`untold`,
  by why), never guessed.
- `trace.parse_fixes` and `trace.resolve_fix` are the one reading of the trailer; `signals.log` reads it
  through them, as it reads `Verified:` through `trace.parse_verified`.

## Alternatives turned down

- Storing an escaped-defect record when a fix is committed or a finding raised: a second record to keep
  in step with git and the history, against the feedback loop's rule that signals are computed, never
  stored (docs/decisions/2026-12-08-feedback-loop-overlays-in-this-release-evals-separate.md).
- Matching a finding's line by its text anywhere in the passed tree's file: a common line (`return`, a
  closing brace) would match almost everywhere; the position against the diff is exact for what the
  diff shows.
- Taking the unit's latest trees.jsonl row before the finding, whatever pass wrote it: that row may
  belong to a run where this lens was not current, so it would not show what this lens passed.
- Resolving every `Fixes:` value with `git rev-parse` as any revision (`HEAD~2`, branch names): a
  branch name moves, so the trailer would name different commits over time; only object names count.

## Conventions taken during the build

- The window is the rework window (`retro.reworkDays`), reported as an assumption
  (docs/assumptions/harness-independence.md).
- `signals.tree_exists` checks trees in the repository being read (the `root` the signal gets), not the
  process's own repository, so the functions are testable over temporary repositories.
