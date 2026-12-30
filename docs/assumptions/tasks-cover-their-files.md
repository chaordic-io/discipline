# Assumptions: Tasks cover their own new files, and the loop widens a task's paths it can't finish inside

Proposal: [docs/proposals/tasks-cover-their-files.md](../proposals/tasks-cover-their-files.md) · its tasks: `discipline tasks list --proposal tasks-cover-their-files`

<!-- Questions the spec didn't settle while the proposal was built. Each was built on the recommended option
(ticked), unless it is marked blocking. To answer, tick the question: with the ticked option unchanged it
confirms what was built; tick another option instead (and untick the built one), or "Other:" with a few
words, to have it changed. Agents process answered questions into decisions and move them to Settled.
Reference: /discipline:working, "Deciding, assuming, asking". -->

## Open

- [ ] **A1. What exit code does `review cover` give when it refuses (a file already covered, outside the roots, globally excluded, missing or ignored by git; an unknown --unit)?** — built (task tasks-cover-their-files/01 · plugins/discipline/src/discipline/review.py cmd_cover)
  The brief sets exit 1 only for a file left without a unit; 2 lets the loop tell 'run the command it names' apart from 'the call was wrong'.
  - [x] 2, nothing written, the same code as the other usage and config errors _(recommended, built)_
  - [ ] 1, the same as a file left without a unit
  - [ ] Other:

- [ ] **A2. When some files are decided and others are left open (a tie), are the decided ones written?** — built (task tasks-cover-their-files/01 · plugins/discipline/src/discipline/review.py cover)
  The two are independent, and after a partial write the repair only needs `--unit` for the open files.
  - [x] Yes: the decided files are added, the open ones are listed, exit 1 _(recommended, built)_
  - [ ] No: nothing is written until every file has a unit
  - [ ] Other:

- [ ] **A3. What counts as 'the files in f's folder', and which number does the reason text divide by?** — built (task tasks-cover-their-files/01 · plugins/discipline/src/discipline/review.py choose_unit)
  This matches §3.1's examples (27 covered modules, records 11).
  - [x] The folder's own files (not its subfolders'), counted among those a unit covers: '2 of 3 covered files in src/shared/ are in core' _(recommended, built)_
  - [ ] Every file in the folder, covered or not, as the denominator
  - [ ] Other:

- [ ] **A4. Does an explicit file that is already covered get refused on a second run with the same arguments?** — built (task tasks-cover-their-files/01 · plugins/discipline/src/discipline/review.py _cover_refusal)
  A second run with no file arguments exits 0 and changes nothing either way.
  - [x] Yes: refused, exit 2, nothing changes (the brief lists 'a file already covered' as refused) _(recommended, built)_
  - [ ] Treat it as done (exit 0) when it is already in the requested unit
  - [ ] Other:

- [ ] **A5. What happens when the chosen unit's `exclude` matches the file, so adding the path to its include wouldn't cover it?** — built (task tasks-cover-their-files/01 · plugins/discipline/src/discipline/review.py cover)
  The spec doesn't cover this; adding a path that covers nothing would leave `discipline check` failing.
  - [x] The file is left without a unit (exit 1), with that reason _(recommended, built)_
  - [ ] Add it anyway, or try the runner-up unit
  - [ ] Other:

## Settled
