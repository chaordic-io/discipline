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

- [ ] **A9. `build commit` leaves out new docs/ files that `tasks built --strict` accepted as the task's work, and the build loop never reports it** — built (plugins/discipline/src/discipline/build.py:200)
  Review (behaviour): Which new docs/ files a task's commit should hold. Verification lets a task create any file under docs/, but a new file in docs/ can also be a person's own file. The existing test expects a docs/templates file written after `tasks built` to stay out of the commit.
  - [x] `tasks built` records the tree it verified as `built-tree:` in the task file, and `build commit` also keeps new docs/ (or owned) files that were in that tree but not in the task's base _(recommended, built)_
  - [ ] Keep every new docs/ file that appeared since the task's base, including a person's files created during the build
  - [ ] Keep only tasks.COMMIT_RECORDS and name the other files as left out, the behaviour before this fix
  - [ ] Other:
  <!-- review: {"file": "plugins/discipline/src/discipline/build.py", "lens": "behaviour", "title": "`build commit` leaves out new docs/ files that `tasks built --strict` accepted as the task's work, and the build loop never reports it", "unit": "records"} -->

- [ ] **A10. The gate runs on the working tree, but the commit now excludes untracked files, so a commit can be broken although the gate passed** — built (plugins/discipline/src/discipline/build.py:239)
  Review (behaviour): What `build commit` should do when a new file it would leave out could change whether the gate passes
  - [x] Refuse the commit before running the gate when a left-out new file is code (tasks.is_code), and name the files; Markdown and notes stay out as before _(recommended, built)_
  - [ ] Stash the left-out files while the gate runs
  - [ ] Refuse whenever any new file would be left out
  - [ ] Other:
  <!-- review: {"file": "plugins/discipline/src/discipline/build.py", "lens": "behaviour", "title": "The gate runs on the working tree, but the commit now excludes untracked files, so a commit can be broken although the gate passed", "unit": "records"} -->

- [ ] **A11. Does rework count changes to records (docs/, .agents/, .claude/review/)?** — built (task feedback-loop/02 · plugins/discipline/src/discipline/signals.py rework_events (RECORDS); docs/SPEC.md §6)
  People tick assumptions and update task files that agents wrote. Counting those would report answers as rework.
  - [x] No: rework counts only files outside docs/, .agents/ and .claude/review/ _(recommended, built)_
  - [ ] Yes: every file a task commit wrote counts
  - [ ] Other:

- [ ] **A12. Which rejected findings count as refuted, and which as rejected?** — built (task feedback-loop/02 · plugins/discipline/src/discipline/signals.py category())
  The history has no field saying who rejected a finding. The review loop writes the fixer's rejections with a "fixer: " prefix and a verifier's with its verdict as the reason.
  - [x] A rejection whose reason starts with "fixer:" is the fixer's; every other rejection is a verifier's refutation _(recommended, built)_
  - [ ] Count all rejections together, with no split
  - [ ] Other:

- [ ] **A13. When is a task accepted, for the flow signal?** — built (task feedback-loop/02 · plugins/discipline/src/discipline/signals.py retro() first_added(docs/tasks))
  Nothing records when a proposal was accepted. Its tasks are created at acceptance.
  - [x] When its task file was first committed (git) _(recommended, built)_
  - [ ] The proposal's date
  - [ ] Leave it out: flow starts at started
  - [ ] Other:

- [ ] **A14. What does "cost per fixed finding" and "per built task" divide by?** — built (task feedback-loop/02 · plugins/discipline/src/discipline/signals.py cost())
  The runs log is new. Dividing by findings fixed before it existed would understate the cost.
  - [x] Work fixed or built since that loop's first logged run, divided by the totals of the logged runs over the same period _(recommended, built)_
  - [ ] Every fixed finding and built task in the period, including work from before the runs log existed
  - [ ] Other:

- [ ] **A15. What counts as a task failing `tasks built`?** — built (task feedback-loop/02 · plugins/discipline/src/discipline/signals.py tasks_signal())
  runs.jsonl counts repairs per run, not per task. Nothing records a failed verification of a specific task.
  - [x] A task a build run started that is still building or blocked; repairs are summed per run _(recommended, built)_
  - [ ] Store each failed verification per task (a new record)
  - [ ] Other:

- [ ] **A16. How many data points does a signal need before its ratios are shown?** — built (task feedback-loop/02 · plugins/discipline/src/discipline/signals.py MINIMUM)
  The proposal says a signal without enough data says so, but gives no numbers. Fewer points than the minimum give status "little" and null ratios.
  - [x] findings 10, kinds 5, assumptions 3, tasks 3, flakes 3, rework 1, flow 1, coverage 1, cost 2 runs of that loop _(recommended, built)_
  - [ ] A single threshold for every signal
  - [ ] Other:

- [ ] **A17. Which time does the rework window measure from?** — built (task feedback-loop/02 · plugins/discipline/src/discipline/signals.py log())
  Recorded in the rework decision. It can be changed later.
  - [x] Author time of both commits, so a rebase doesn't reset the window _(recommended, built)_
  - [ ] Committer time
  - [ ] Other:

- [ ] **A18. Where does the units × lenses coverage grid get the state of every pair?** — built (task feedback-loop/03 · plugins/discipline/src/discipline/report.py: render(), grid(), main())
  retro --json lists only the pairs that are not ok, and the brief asks for a full grid.
  - [x] report.py calls signals.coverage_pairs() itself and passes the pairs to render(); with only the JSON, the section shows just the summary bar of pairs by state _(recommended, built)_
  - [ ] Add a full grid key to the retro JSON in signals.py (outside this task's paths)
  - [ ] Other:

- [ ] **A19. How much history do the charts show?** — built (task feedback-loop/03 · plugins/discipline/src/discipline/report.py: WEEKS_SHOWN, ROWS_SHOWN)
  The brief and proposal set no limits; without them, long histories make the charts unreadable.
  - [x] Trend charts show the latest 26 weeks; bar charts show the first 20 rows, in the order the signals already sort them _(recommended, built)_
  - [ ] Show every week and every row
  - [ ] Other:

- [ ] **A20. Which chart does each signal get?** — built (task feedback-loop/03 · plugins/discipline/src/discipline/report.py: body())
  The proposal names bar and line charts, the funnel and the grid, but not which signal uses which.
  - [x] Findings: the funnel per lens as stacked bars, refuted share per lens, and lines over weeks. Kinds: fixed and not-fixed bars per kind. Assumptions: confirmed/changed/open per area. Flakes: bars per lens and per step. Rework: lines per task. Flow: wait/build/review days per task as stacked bars. Coverage: a state bar plus the grid. Cost: minutes and agents/results per week. Every weekly chart also gets a table of its values. _(recommended, built)_
  - [ ] One chart per signal only
  - [ ] Other:

- [ ] **A21. Does the default output .claude/report.html get gitignored in this task?** — built (task feedback-loop/03 · plugins/discipline/src/discipline/report.py: main())
  Until then, running discipline report here without --out leaves an untracked file.
  - [x] No: build step 6 makes discipline init add it to .gitignore, and this repository's .gitignore is outside this task's paths _(recommended, built)_
  - [ ] Add it to the gitignore now
  - [ ] Other:

- [ ] **A22. What does the retro do when no signal is worth acting on?** — built (task feedback-loop/04 · plugins/discipline/skills/retro/SKILL.md step 6)
  The proposal says the retro writes a proposal with recommended changes, but not what happens when there are none.
  - [x] Write no proposal; report the signals in a few lines and stop _(recommended, built)_
  - [ ] Always write a retro proposal, even an empty one
  - [ ] Other:

- [ ] **A23. What if an earlier retro proposal is still unanswered?** — built (task feedback-loop/04 · plugins/discipline/skills/retro/SKILL.md step 1)
  Running it on a schedule with /loop would otherwise pile up unanswered retro proposals.
  - [x] Update that file and say which of its points the new data changes _(recommended, built)_
  - [ ] Write a new retro-<date>.md next to it
  - [ ] Other:

- [ ] **A24. What period does a retro look at?** — built (task feedback-loop/04 · plugins/discipline/skills/retro/SKILL.md step 1)
  The spec gives `--since` but not which date the skill should pass.
  - [x] Since the date of the last retro proposal (`--since`); everything for the first one _(recommended, built)_
  - [ ] Always the full history
  - [ ] Other:

- [ ] **A25. Can signals with status `little` or `none` drive a change?** — built (task feedback-loop/04 · plugins/discipline/skills/retro/SKILL.md step 2)
  The proposal says a signal without enough data says so rather than showing a misleading number.
  - [x] No: they are listed under Current state with their note, and no change is proposed from them _(recommended, built)_
  - [ ] Yes, with a caveat
  - [ ] Other:

- [ ] **A26. Can the model invoke the skill on its own?** — built (task feedback-loop/04 · plugins/discipline/skills/retro/SKILL.md frontmatter)
  Nothing is applied until someone accepts the proposal.
  - [x] Yes (no disable-model-invocation), since all it writes is a proposal _(recommended, built)_
  - [ ] Slash command only, like /discipline:upgrade
  - [ ] Other:

- [ ] **A27. Which thresholds count as 'worth acting on' for each signal?** — built (task feedback-loop/04 · plugins/discipline/skills/retro/SKILL.md step 2 table)
  The proposal leaves the triggers open; fixed numbers would mean different things in projects of different sizes.
  - [x] Judged by the agent from the records, using the skill's table of typical triggers (high refutedShare, kinds in `repeated`, high changedShare, high repairRate, ...) _(recommended, built)_
  - [ ] Fixed numeric thresholds in the skill
  - [ ] Other:

## Settled
