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

- [ ] **A6. When the rule places some of a task's new files but can't choose for others, should `tasks built` write the ones it placed?** — built (task tasks-cover-their-files/02 · plugins/discipline/src/discipline/tasks.py cover_new_files)
  The proposal's §3.4 says `built` fails when the rule can't choose, but not what happens to the files it could place.
  - [x] Write the placed ones and name them in the failure ('added meanwhile'), as `review cover` does _(recommended, built)_
  - [ ] Write nothing until every file has a unit
  - [ ] Other:

- [ ] **A7. When is the note on covered files written to the task's Built section?** — built (task tasks-cover-their-files/02 · plugins/discipline/src/discipline/tasks.py cover_new_files / append_built)
  The brief asks that the Built section show what was added; a retry after a failed gate covers nothing new, so a note written only on success would be lost.
  - [x] When the units file is edited, so the note stays if a later check fails and the retry finds nothing left to cover _(recommended, built)_
  - [ ] Only once `built` succeeds
  - [ ] Other:

- [ ] **A8. What does each `covered` entry in `tasks built --json` hold?** — built (task tasks-cover-their-files/02 · plugins/discipline/src/discipline/tasks.py main (built --json))
  The brief names {path, unit, why}; a new folder is added as `<folder>/**`, which `path` alone doesn't show.
  - [x] {path, unit, why} plus `include`, the path actually added (for example `tests/cases/**`) _(recommended, built)_
  - [ ] Only {path, unit, why}
  - [ ] Other:

- [ ] **A9. May a slicing agent run `discipline review cover --dry-run`?** — built (task tasks-cover-their-files/02 · plugins/discipline/hooks/readonly_guard.py SLICER_BASH)
  The brief says only that a slicer may not run `review cover`.
  - [x] Yes: it writes nothing, the same exception the guard makes for `config migrate --dry-run` _(recommended, built)_
  - [ ] No: deny every form of `review cover` to a slicer
  - [ ] Other:

- [ ] **A10. Is an unordered overlapping pair a failing problem of `discipline check`, or a warning?** — built (task tasks-cover-their-files/03 · plugins/discipline/src/discipline/tasks.py problems(); docs/SPEC.md §6.1 "Tasks that share a path are ordered")
  As an error, a user repository with such a pair fails its gate after the upgrade until a depends-on orders the tasks. That needs a CHANGELOG migration note, and CHANGELOG.md is outside this task's paths.
  - [x] A failing problem (an error), as the proposal says "a problem" _(recommended, built)_
  - [ ] A warning, so existing user repositories don't fail their gate after upgrading
  - [ ] Other:

- [ ] **A11. What counts as a finished task that is left out of the check?** — built (task tasks-cover-their-files/03 · plugins/discipline/src/discipline/tasks.py unordered_overlaps)
  The brief says "not done or dropped". A built task whose review is pending may still change under the review's fixer.
  - [x] Done (`is_done`: built and reviewed) or dropped; drafts, building tasks and built tasks still awaiting review are unfinished _(recommended, built)_
  - [ ] Built (reviewed or not) or dropped
  - [ ] Other:

- [ ] **A12. Does a dropped task still order the tasks it sits between (A <- dropped B <- C)?** — built (task tasks-cover-their-files/03 · plugins/discipline/src/discipline/tasks.py _before)
  The spec says only "directly or through other tasks".
  - [x] Yes: the order is in the files' depends-on, whatever B's status _(recommended, built)_
  - [ ] No: dependencies through dropped tasks don't count
  - [ ] Other:

- [ ] **A13. Which path does the report name when one task owns a folder and the other a file under it?** — built (task tasks-cover-their-files/03 · plugins/discipline/src/discipline/tasks.py shared_path / overlap_problem)
  The narrower path is the one both tasks actually edit.
  - [x] The narrower path (src/billing/x.py when the other owns src/) _(recommended, built)_
  - [ ] The broader one (src/)
  - [ ] Other:

- [ ] **A14. What is the new function called, given that `tasks.overlaps` is taken by the two-list helper?** — built (task tasks-cover-their-files/03 · plugins/discipline/src/discipline/tasks.py)
  The brief asked for a name of its own and for it to be reported as a convention.
  - [x] tasks.unordered_overlaps(tasks, rows) _(recommended, built)_
  - [ ] Rename the two-list helper and use tasks.overlaps(tasks) as the proposal does
  - [ ] Other:

- [ ] **A15. Which tasks does a widening order after the widened task: only draft and ready ones of its proposal, or blocked ones too?** — built (task tasks-cover-their-files/04 · plugins/discipline/src/discipline/build.py NOT_STARTED, widen)
  §3.6 names ready or draft tasks. A blocked task becomes ready later, and left unordered it would trip `discipline check`'s new unordered-overlap problem (task 03).
  - [x] Draft, ready and blocked tasks of the same proposal (any not started) _(recommended, built)_
  - [ ] Only draft and ready, as the proposal words it
  - [ ] Other:

- [ ] **A16. Should widening refuse docs/ and paths the task already owns, or skip them silently?** — built (task tasks-cover-their-files/04 · plugins/discipline/src/discipline/build.py widen_refusals)
  The spec lists four refusals. A request for docs/ or for an owned path means the agent misread its paths, and refusing stops the loop so a person sees it.
  - [x] Refuse with the reason (docs/ is open to every builder already; the task owns it already) _(recommended, built)_
  - [ ] Skip them and widen by the rest
  - [ ] Other:

- [ ] **A17. Is the file the gate command runs (e.g. the Makefile) part of 'the gate's own definition' that widening refuses?** — built (task tasks-cover-their-files/04 · plugins/discipline/src/discipline/build.py gate_definition)
  The brief cites SPEC §6.3 and `checks_from`, whose list doesn't include the Makefile. Here the Makefile is under the roots, so a task could be widened into it.
  - [x] No: only the checks SPEC §6.3 lists (units, profile, project configs, overlays, review context, project lens checklists) _(recommended, built)_
  - [ ] Yes: also refuse the files the gate command runs (Makefile, CI scripts), which is project-specific
  - [ ] Other:

- [ ] **A18. Does the build after a widening use up the task's one repair, and does it count among the run's `repairs`?** — built (task tasks-cover-their-files/04 · plugins/discipline/workflows/build-loop.js verifyTask)
  Recorded as decision docs/decisions/2026-12-30-the-build-after-a-widening-is-the-repairer-s-prompt-with-wha.md. A task gets at most three builds: the builder, the build after the widening, the repair.
  - [x] No: the repair still follows when its verification fails; it counts in `repairs` _(recommended, built)_
  - [ ] Yes: the build after the widening is the repair
  - [ ] Other:

- [ ] **A19. Does plugins/discipline/README.md need `review cover` and `build widen` added?** — built (task tasks-cover-their-files/05 · plugins/discipline/README.md, the line starting "`discipline help` lists the commands"; tests/test_plugin.py TasksCoverTheirFilesDocsTest.test_the_plugin_readme_lists_exactly_the_cli_s_commands)
  The brief says both READMEs' command tables gain the two subcommands, but the plugin README never listed subcommands.
  - [x] Leave it as is: it has no command table, only a list where `review …` and `build …` stand for their subcommands; a test pins that list to the CLI's commands _(recommended, built)_
  - [ ] Add a sentence or a table to it naming the two subcommands
  - [ ] Other:

- [ ] **A20. What date does the maintainer's product decision carry?** — built (task tasks-cover-their-files/05 · docs/decisions/2026-12-31-a-new-file-goes-to-the-unit-with-most-files-in-its-nearest-f.md)
  The answers were given on 2026-12-30 and recorded the next day.
  - [x] 2026-12-31, the day it was recorded (what `discipline decisions new` writes); the text says the maintainer answered on 2026-12-30 _(recommended, built)_
  - [ ] 2026-12-30, the day the maintainer answered
  - [ ] Other:

## Settled
