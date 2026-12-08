# Assumptions: A feedback loop - signals, a visual report, and a retro that adapts the method

Proposal: [docs/proposals/feedback-loop.md](../proposals/feedback-loop.md) · its tasks: `discipline tasks list --proposal feedback-loop`

<!-- Questions the spec didn't settle while the proposal was built. Each was built on the recommended option
(ticked), unless it is marked blocking. To answer, tick the question: with the ticked option unchanged it
confirms what was built; tick another option instead (and untick the built one), or "Other:" with a few
words, to have it changed. Agents process answered questions into decisions and move them to Settled.
Reference: /discipline:working, "Deciding, assuming, asking". -->

## Open

- [ ] **A1. The finding schema already used `kind` for defect or question. Which field carries the new slug?** — built (task feedback-loop/01 · plugins/discipline/workflows/review-loop.js findingSchema; plugins/discipline/src/discipline/review.py outcome_row, carried, finding_kind)
  The proposal and the later tasks all speak of a finding's `kind`; recorded as a technical decision with the options turned down.
  - [x] `kind` becomes the slug; defect or question moves to a new field `type`; old `kind: "question"` rows are still read as questions _(recommended, built)_
  - [ ] Keep `kind` for defect or question and name the slug something else (`category`)
  - [ ] Put the slug in `kind` and keep `question` as one of its values
  - [ ] Other:

- [ ] **A2. Is `kind` required of every finding, or optional?** — built (task feedback-loop/01 · plugins/discipline/workflows/review-loop.js findingSchema `required`)
  Counting repeats needs kinds on as many findings as possible; old and hand-made rows still work.
  - [x] Required in the schema (a reviewer always gives one; the CLI still accepts rows without one, read as `unknown`) _(recommended, built)_
  - [ ] Optional
  - [ ] Other:

- [ ] **A3. Is `flakes` in runs.jsonl a list of what flaked or a count?** — built (task feedback-loop/01 · plugins/discipline/src/discipline/review.py run_row; both workflows)
  The proposal's signal is 'verifier flakes per lens', which needs the lens; the count is the list's length.
  - [x] A list of objects (review: lens, unit, file, title of each finding no verifier judged; build: {step}) _(recommended, built)_
  - [ ] A number
  - [ ] Other:

- [ ] **A4. What counts as a flake for the build loop?** — built (task feedback-loop/01 · plugins/discipline/workflows/build-loop.js spawn)
  The build loop has no verifiers; the review loop it calls logs its own flakes in its own run line.
  - [x] A step whose agent returned nothing _(recommended, built)_
  - [ ] Nothing; always an empty list
  - [ ] The nested review loop's verifier flakes
  - [ ] Other:

- [ ] **A5. What does `tasks` list for a build run?** — built (task feedback-loop/01 · plugins/discipline/workflows/build-loop.js tasksStarted)
  Whether each one got built can be read from the task files.
  - [x] The tasks the run started _(recommended, built)_
  - [ ] Only the tasks it built
  - [ ] Other:

- [ ] **A6. Is a review run that ends before its Record step (nothing to review, usage guard at plan) logged?** — built (task feedback-loop/01 · plugins/discipline/workflows/review-loop.js early returns)
  Such runs spawn one or two agents; leaving them out barely changes cost per run or per fixed finding.
  - [x] Not logged (no record step runs) _(recommended, built)_
  - [ ] Logged, which costs one more agent per run
  - [ ] Other:

- [ ] **A7. What do the run id and the times look like?** — built (task feedback-loop/01 · plugins/discipline/src/discipline/review.py run_id, run_row)
  Same units as the other files in .claude/review/; the id makes retried record steps idempotent.
  - [x] `run` = `<loop>-<UTC start to the millisecond>`; `started` and `finished` in milliseconds, like the history's `at` _(recommended, built)_
  - [ ] ISO strings, like the task files
  - [ ] Other:

- [ ] **A8. What counts as a repair in the review loop?** — built (task feedback-loop/01 · plugins/discipline/workflows/review-loop.js repairs)
  Comparable to the build loop's repair attempts.
  - [x] Fix passes after the first (fixing what a delta review found) _(recommended, built)_
  - [ ] Every fixer pass
  - [ ] Other:

## Settled
