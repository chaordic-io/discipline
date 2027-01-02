# Assumptions: AGENTS.md and .discipline/ - the method's home out of Claude Code's places, with the migration (harness-independence phase 6)

Proposal: [docs/proposals/agents-md-and-discipline-home.md](../proposals/agents-md-and-discipline-home.md) · its tasks: `discipline tasks list --proposal agents-md-and-discipline-home`

<!-- Questions the spec didn't settle while the proposal was built. Each was built on the recommended option
(ticked), unless it is marked blocking. To answer, tick the question: with the ticked option unchanged it
confirms what was built; tick another option instead (and untick the built one), or "Other:" with a few
words, to have it changed. Agents process answered questions into decisions and move them to Settled.
Reference: /discipline:working, "Deciding, assuming, asking". -->

## Open

- [ ] **A1. Which locations count as a problem when they are in both places?** — built (task agents-md-and-discipline-home/01 · plugins/discipline/src/discipline/paths.py BOTH_ALLOWED; docs/SPEC.md §5 'Where discipline's files are')
  After migrating, CLAUDE.md stays as the file that imports AGENTS.md (§3.2), so both files are the normal state; the build scratch is git-ignored and the next run recreates it.
  - [x] Only the configs (project, units) and the review records; CLAUDE.md beside AGENTS.md and the build scratch in both places are fine _(recommended, built)_
  - [ ] Every location, CLAUDE.md and the build scratch included
  - [ ] Other:

- [ ] **A2. Does an old `.claude/review/` that holds only the old project and units configs count as a second place for the review records?** — built (task agents-md-and-discipline-home/01 · plugins/discipline/src/discipline/paths.py in_both/_old_holds_more)
  The old configs live inside the old records folder, so a repository that has moved its records but not its configs would otherwise be flagged twice.
  - [x] No: only records or run files in it count _(recommended, built)_
  - [ ] Yes: the folder existing is enough
  - [ ] Other:

- [ ] **A3. How does `discipline check` report a location in both places?** — built (task agents-md-and-discipline-home/01 · plugins/discipline/src/discipline/config.py report())
  The proposal says 'a discipline check problem'. The readers still work because they read the new place.
  - [x] A problem in a 'layout' section: the check fails, the rest of it still runs, and the new place is the one read _(recommended, built)_
  - [ ] A config error that stops the rest of the check
  - [ ] Other:

- [ ] **A4. Where does a config go when it is in neither place, in a repository that otherwise uses the old layout?** — built (task agents-md-and-discipline-home/01 · plugins/discipline/src/discipline/paths.py rel(); tests/test_config.py test_neither_file_gives_the_default)
  Until step 3, init still writes the old layout, so a config created later in an old repository lands in .discipline/.
  - [x] The new place (.discipline/), as §3.1 says, even if that mixes layouts for now _(recommended, built)_
  - [ ] The place that matches the rest of the repository's layout
  - [ ] Other:

- [ ] **A5. What does config.CONFIGS hold while the hooks still have their own copy?** — built (task agents-md-and-discipline-home/01 · plugins/discipline/src/discipline/config.py CONFIGS/PLACES)
  test_guard pins readonly_guard.CONFIG_BASES equal to CONFIGS.values(), and the hooks only move in step 5.
  - [x] The pre-0.9 places, built from the table, with the new and old places in a separate config.PLACES _(recommended, built)_
  - [ ] The new places, changing the guard's copy and its test now
  - [ ] Other:

- [ ] **A6. Task agents-md-and-discipline-home/01 could not be finished inside its paths: the build loop widened them by plugins/discipline/tests/test_team.py. Does the widening stand?** — built (task agents-md-and-discipline-home/01 · plugins/discipline/tests/test_team.py)
  Why: plugins/discipline/tests/test_team.py: ConfigHelpersTest.test_a_missing_config_is_written_as_yaml (line 198) expects a config missing from both places to be written to `.claude/review/project.yaml`. Proposal §3.1 (accepted 2027-01-01) says a new file goes to the new place, so the expected value becomes `.discipline/project.yaml`, with a comment citing §3.1. It is the only failing test in the fast gate.
  - [x] Confirmed: the task needed these paths, and the widening stands _(recommended, built)_
  - [ ] It should have been a task of its own
  - [ ] Other:

## Settled
