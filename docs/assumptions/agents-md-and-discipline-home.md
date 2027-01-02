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

- [ ] **A7. Which repositories does init treat as being on the pre-0.9 layout?** — built (task agents-md-and-discipline-home/03 · plugins/discipline/src/discipline/init.py layout(); docs/SPEC.md §5 "The layout discipline init writes")
  The brief says init on the old layout keeps writing there, but not how to recognise one. A CLAUDE.md may be a person's own file from before discipline.
  - [x] Those whose configs (project, units) or review records are in .claude/review/; a CLAUDE.md alone doesn't count _(recommended, built)_
  - [ ] Also those with a CLAUDE.md but no AGENTS.md
  - [ ] Other:

- [ ] **A8. What does init do on the new layout when it keeps a person's CLAUDE.md that doesn't import AGENTS.md?** — built (task agents-md-and-discipline-home/03 · init.py install() result["no-import"] and main(); SPEC §5 (marked assumed 2027-01-02))
  init never overwrites a person's file, but without the import Claude Code wouldn't read the rules.
  - [x] Keep it untouched and name it, with the `@AGENTS.md` line to add _(recommended, built)_
  - [ ] Add the `@AGENTS.md` line at its top
  - [ ] Say nothing beyond "kept"
  - [ ] Other:

- [ ] **A9. What goes into CLAUDE.md when init writes it on the old layout?** — built (task agents-md-and-discipline-home/03 · init.py template_text() and claude_section(); plugins/discipline/skills/bootstrap/templates/)
  On the old layout the rules have always lived in CLAUDE.md; the brief says init keeps writing there.
  - [x] The rules (from AGENTS.template.md, with the old paths) followed by the Claude Code section _(recommended, built)_
  - [ ] AGENTS.md plus an importing CLAUDE.md, even on the old layout
  - [ ] Other:

- [ ] **A10. Which lines moved from the rules template into CLAUDE.md as Claude Code-only?** — built (task agents-md-and-discipline-home/03 · plugins/discipline/skills/bootstrap/templates/AGENTS.template.md and CLAUDE.template.md)
  The proposal says to move "its Claude Code-only lines" but doesn't list them.
  - [x] The `.claude/settings.json` plugin bullet and the sentence about what the hooks do; the /discipline:* skill names stay in AGENTS.md _(recommended, built)_
  - [ ] Also reword every /discipline:* mention for other harnesses
  - [ ] Other:

- [ ] **A11. Task agents-md-and-discipline-home/03 could not be finished inside its paths: the build loop widened them by plugins/discipline/tests/test_team.py, plugins/discipline/tests/test_plugin.py, plugins/discipline/tests/test_config.py. Does the widening stand?** — built (task agents-md-and-discipline-home/03 · plugins/discipline/tests/test_team.py, plugins/discipline/tests/test_plugin.py, plugins/discipline/tests/test_config.py)
  Why: plugins/discipline/tests/test_team.py: `Repo.__init__` must call `init.install(self.root, layout_=init.OLD)`: it builds the OLD layout by running init in an empty folder, which now gives the new layout. This causes nearly all the failures across suites (build, tasks, run, review, gate_cache, lenses, …); with this one change they pass. Its `InitTeamTest` also expects `.claude/review/ledger.jsonl merge=union` in a fresh init and needs the `.discipline/review/` line (GITATTRIBUTES_NEW).; plugins/discipline/tests/test_plugin.py: `TEMPLATE_CONFIGS` names `claude/review/*.yaml`, which is now `discipline-folder/*.yaml`. Several tests read `templates/CLAUDE.template.md` for the rules text, which is now `AGENTS.template.md`. InitTest expects the old layout's lines and paths in a fresh repository (`copied: .claude/review/project.yaml`, the `.claude/review/` gitignore lines, CLAUDE.md in `adapt`). `test_every_installed_path_the_texts_mention_exists` must accept a config in either place until step 5 renames the texts.; plugins/discipline/tests/test_config.py: `SchemaTest.test_every_setting_the_templates_and_this_method_use_is_known` and `DeliveryTest.test_the_template_block_is_commented_and_valid_uncommented` read `templates/claude/review/{project,units}`, which is now `templates/discipline-folder/`.
  - [x] Confirmed: the task needed these paths, and the widening stands _(recommended, built)_
  - [ ] It should have been a task of its own
  - [ ] Other:

- [ ] **A12. What counts as a live run that makes `discipline migrate` refuse?** — built (task agents-md-and-discipline-home/04 · plugins/discipline/src/discipline/migrate.py live_runs; docs/SPEC.md §5 `discipline migrate` step 1)
  §3.4 says "a claim held, `run status`". Excluding the run's own claims lets the last step (this repository migrating itself under the build loop) run it.
  - [x] Another run's live claims, a DAG run whose process runs and hasn't finished, or a review run in progress (its run.json); the run named in DISCIPLINE_RUN doesn't count _(recommended, built)_
  - [ ] Any claim at all, the run's own included
  - [ ] Only claims
  - [ ] Other:

- [ ] **A13. Which uncommitted changes make it refuse?** — built (task agents-md-and-discipline-home/04 · migrate.py uncommitted/Plan.touched; SPEC §5 step 1)
  Refusing on any change would also refuse a second run right after the first, before the person has committed.
  - [x] Only those in the files it would move or edit (configs, review records, CLAUDE.md, .gitignore, .gitattributes, the units file), untracked files that aren't ignored included _(recommended, built)_
  - [ ] Any uncommitted change in the repository
  - [ ] Other:

- [ ] **A14. What happens to the build scratch (the old build folder)?** — built (task agents-md-and-discipline-home/04 · migrate.py _plan_moves; SPEC §5 step 3)
  §3.4 allows either. Once the ignore line moves, a folder left behind would show up as untracked files.
  - [x] Moved to .discipline/build/ as plain files (it isn't tracked); left for a person when the new folder already has files _(recommended, built)_
  - [ ] Left for the next run to recreate
  - [ ] Other:

- [ ] **A15. Does migrate stage its changes?** — built (task agents-md-and-discipline-home/04 · migrate.py _stage; SPEC §5 step 7)
  "Commits nothing" holds either way; staging keeps the half that `git mv` stages consistent with the rest.
  - [x] Yes: it stages what it changed (git mv stages anyway), prints `git commit -m "..."`, and names changes that were already staged _(recommended, built)_
  - [ ] No: it leaves the index alone and prints the `git add` lines too
  - [ ] Other:

- [ ] **A16. Does AGENTS.md keep the Claude Code section that old-layout init folded into CLAUDE.md?** — built (task agents-md-and-discipline-home/04 · migrate.py step 4; SPEC §5 step 4)
  Nothing a person wrote is edited. A repository set up by old-layout init then has that section in both files.
  - [x] Yes: AGENTS.md gets the moved CLAUDE.md unchanged, and the new CLAUDE.md is the template verbatim _(recommended, built)_
  - [ ] Strip init's Claude Code section out of AGENTS.md when its text matches
  - [ ] Other:

- [ ] **A17. What happens to an init line for an old place when the new line is already in the file?** — built (task agents-md-and-discipline-home/04 · migrate.py _plan_lines/_rewrite_lines)
  Both lines are init's own text, not a person's.
  - [x] The old line is dropped _(recommended, built)_
  - [ ] The old line is also changed, leaving a duplicate
  - [ ] The old line is listed for a person
  - [ ] Other:

- [ ] **A18. Where does the golden "v0.8.1 layout" repository come from?** — built (task agents-md-and-discipline-home/04 · plugins/discipline/tests/test_migrate.py Golden)
  Tests never read this repository, and CI's checkout may not have the tags.
  - [x] Today's init on the old layout (init.OLD), with v0.8.1's JSON configs made from it via test_team.as_json _(recommended, built)_
  - [ ] The v0.8.1 tag's templates
  - [ ] Other:

- [ ] **A19. Task agents-md-and-discipline-home/04 could not be finished inside its paths: the build loop widened them by README.md, plugins/discipline/README.md. Does the widening stand?** — built (task agents-md-and-discipline-home/04 · README.md, plugins/discipline/README.md)
  Why: README.md: test_plugin.FeedbackLoopDocsTest.test_the_command_table_names_every_command_and_subcommand requires a row for `discipline migrate [--dry-run]` in the README's command table (beside `discipline config migrate`), now that `migrate` is in cli.COMMANDS.; plugins/discipline/README.md: test_plugin.TasksCoverTheirFilesDocsTest.test_the_plugin_readme_lists_exactly_the_cli_s_commands requires `migrate` in the list after "`discipline help` lists the commands:". Ordered after it: agents-md-and-discipline-home/05 (their `depends-on`).
  - [x] Confirmed: the task needed these paths, and the widening stands _(recommended, built)_
  - [ ] It should have been a task of its own
  - [ ] Other:

## Settled
