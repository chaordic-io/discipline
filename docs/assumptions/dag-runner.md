# Assumptions: The DAG runner - discipline run, pipeline files, run worktrees and delivery by merge, run status with ETA, the Claude Code adapter

Proposal: [docs/proposals/dag-runner.md](../proposals/dag-runner.md) · its tasks: `discipline tasks list --proposal dag-runner`

<!-- Questions the spec didn't settle while the proposal was built. Each was built on the recommended option
(ticked), unless it is marked blocking. To answer, tick the question: with the ticked option unchanged it
confirms what was built; tick another option instead (and untick the built one), or "Other:" with a few
words, to have it changed. Agents process answered questions into decisions and move them to Settled.
Reference: /discipline:working, "Deciding, assuming, asking". -->

## Open

- [ ] **A1. How is the bound on an expansion kind counted?** — built (task dag-runner/01 · plugins/discipline/src/discipline/graph.py Graph._check_growth; docs/SPEC.md §6.9 'Growth')
  The brief says the bound applies 'per parent', but counting only per parent would let repairs chain without end; counting along the chain keeps the graph finite.
  - [x] Count the parent's own expansions of that kind plus those of the kind along the chain of expansions that added the parent; an expansion counts once however many nodes it adds _(recommended, built)_
  - [ ] Count each parent's own expansions only (a repair could then add a repair of its own)
  - [ ] Count nodes rather than expansions
  - [ ] Other:

- [ ] **A2. What happens to an expansion of a kind with no bound given?** — built (task dag-runner/01 · plugins/discipline/src/discipline/graph.py Graph._check_growth)
  The brief says every expansion is bounded; refusing an unknown kind is how that is enforced.
  - [x] Refused with an error _(recommended, built)_
  - [ ] Allowed without a limit
  - [ ] Other:

- [ ] **A3. What concurrency does a node kind get when none is given?** — built (task dag-runner/01 · plugins/discipline/src/discipline/graph.py DEFAULT_CONCURRENCY)
  The pipeline (task 05) will normally give a concurrency for every kind; this is only the fallback.
  - [x] 1 (one node of that kind at a time) _(recommended, built)_
  - [ ] Unlimited (only path locks apply)
  - [ ] Other:

- [ ] **A4. What does input-hash reuse cover?** — built (task dag-runner/01 · plugins/discipline/src/discipline/graph.py inputs_hash, Graph.reusable; runs.py Run.reuse)
  Including the kind avoids collisions between kinds; reuse across runs would need a cache shared between runs, like the gate cache's move in task 06.
  - [x] The hash covers the node's kind and inputs, and reuse is within one run's graph; only done nodes are reused _(recommended, built)_
  - [ ] Hash the inputs only, and reuse results across runs
  - [ ] Other:

- [ ] **A5. How is a node's growth written when it grows as it finishes (a failed verification adding its repair)?** — built (task dag-runner/01 · plugins/discipline/src/discipline/runs.py Run.finish; graph.py Graph.finish(expansion=...))
  With separate lines, a crash between them would leave a finished verification without its repair, which a resume can't tell apart from a decision not to repair.
  - [x] Inside the node's 'finished' event, as one line _(recommended, built)_
  - [ ] As a separate 'added' event after 'finished'
  - [ ] Other:

- [ ] **A6. Which event lines does a resume skip?** — built (task dag-runner/01 · plugins/discipline/src/discipline/runs.py read_events, replay)
  After a torn line the next append starts on a new line, so a torn line can end up in the middle of the file.
  - [x] Any line that doesn't parse, and any event that doesn't apply to the graph rebuilt so far _(recommended, built)_
  - [ ] Only a torn last line; anything else is an error
  - [ ] Other:

- [ ] **A7. What should run() return besides result, usage and events?** — built (task dag-runner/02 · plugins/discipline/src/discipline/runners.py Runner.run; docs/SPEC.md §6.9 'Runners' (The contract))
  The contract names three keys; whoever calls a node needs the ending without searching the events.
  - [x] It also returns the ending and its reason in a line _(recommended, built)_
  - [ ] Only {result, usage, events}, with the ending read from the last event
  - [ ] Other:

- [ ] **A8. In what order are an attempt's signals classified, and does a valid answer win over a failure the harness reports?** — built (task dag-runner/02 · plugins/discipline/src/discipline/runners.py classify; docs/SPEC.md §6.9 'Runners' (Endings))
  The brief says the exit code never decides and the checks after the node do. A limit or a denial still ends the node even when an answer exists.
  - [x] Limit, then permission denial, then a schema-valid answer (ok, even with an error flag), then a reported error, then no valid result _(recommended, built)_
  - [ ] An error the harness reports beats a valid answer
  - [ ] Other:

- [ ] **A9. What happens to a node with no valid result when its runner can't resume a session?** — built (task dag-runner/02 · plugins/discipline/src/discipline/runners.py Runner.run)
  Nudges are defined as going to the same session.
  - [x] It fails as a flake at once, with no nudge _(recommended, built)_
  - [ ] It retries in a fresh session with the nudge
  - [ ] Other:

- [ ] **A10. Is a node still nudged once its cost has reached the budget?** — built (task dag-runner/02 · plugins/discipline/src/discipline/runners.py Runner.run (Limits.budget_usd); docs/SPEC.md §6.9 'Runners' (Endings))
  Budget is listed as a limit ending; the brief doesn't say how a runner reaches it.
  - [x] No: it ends as `budget` _(recommended, built)_
  - [ ] It is nudged anyway and the budget is enforced elsewhere
  - [ ] Other:

- [ ] **A11. Which step lines in runs.jsonl give a node kind its ceiling, and how is p90 computed?** — built (task dag-runner/02 · plugins/discipline/src/discipline/runners.py ceiling; docs/SPEC.md §6.9 'Runners' (The ceiling))
  Step lines record a role, not a graph node kind.
  - [x] Step lines whose `role` is the kind, p90 by nearest rank over durations above zero; the fallback while fewer than 5 have a duration _(recommended, built)_
  - [ ] Steps grouped by graph node kind (agent, command, ...), or an interpolated percentile
  - [ ] Other:

- [ ] **A12. How is CPU time gained by the process tree measured?** — built (task dag-runner/02 · plugins/discipline/src/discipline/runners.py Liveness; docs/SPEC.md §6.9 'Runners' (Liveness))
  Linux ps counts whole seconds, so comparing consecutive samples would miss slow, steady work.
  - [x] Each process's time against what it had at the last activity; a process new since then counts all of its time _(recommended, built)_
  - [ ] Each sample against the previous sample
  - [ ] Other:

- [ ] **A13. Does the fake runner's `silent` step really wait past the idle limit?** — built (task dag-runner/02 · plugins/discipline/src/discipline/runners.py FakeRunner; docs/SPEC.md §6.9 'Runners' (The fake runner))
  Real stalls are tested with real child processes; the loop scenarios that use the fake runner should stay fast.
  - [x] No: it is simulated and ends as `idle` at once _(recommended, built)_
  - [ ] It really sleeps under supervise
  - [ ] Other:

- [ ] **A14. Where does the fake runner get its script, and what may its edits touch?** — built (task dag-runner/02 · plugins/discipline/src/discipline/runners.py FakeRunner, parse_script)
  Later tasks pick the runner from the registry by name, so a script needs a way in besides code.
  - [x] From code, or from the JSON file named by DISCIPLINE_FAKE_SCRIPT; edit paths must be relative and stay inside the node's directory _(recommended, built)_
  - [ ] From code only
  - [ ] Other:

- [ ] **A15. Which JSON Schema keywords does the validator check?** — built (task dag-runner/02 · plugins/discipline/src/discipline/runners.py validate)
  One review-loop schema uses pattern (the finding's kind slug).
  - [x] type (a name or a list), required, properties, items, enum, plus pattern _(recommended, built)_
  - [ ] Only the five the brief names
  - [ ] Other:

- [ ] **A16. What happens when a role is in neither of the adapter's role lists?** — built (task dag-runner/03 · plugins/discipline/src/discipline/runner_claude.py agent_for / ClaudeCodeRunner.attempt; docs/SPEC.md §6.9 "Roles and agents")
  Task 04 adds plan-time refusal. Until then, a misspelt read-only role would otherwise run with write tools.
  - [x] It ends as an `error` naming the role, before claude is started _(recommended, built)_
  - [ ] It runs as a writing role with no `--agent`
  - [ ] Other:

- [ ] **A17. Which model does usage report when `modelUsage` lists several?** — built (task dag-runner/03 · runner_claude.model_of; docs/SPEC.md §6.9 "Usage")
  The usage record has one model string, and usage is reported, never estimated.
  - [x] The entry that cost the most (the first of equal ones); null when there is none _(recommended, built)_
  - [ ] The model passed with `--model`
  - [ ] All of them, joined
  - [ ] Other:

- [ ] **A18. What counts as cache tokens?** — built (task dag-runner/03 · runner_claude.tokens)
  The contract has a single cache count, and claude reports the two separately.
  - [x] `cache_creation_input_tokens` plus `cache_read_input_tokens` _(recommended, built)_
  - [ ] Cache reads only
  - [ ] Other:

- [ ] **A19. When `structured_output` is null, what is classified?** — built (task dag-runner/03 · runner_claude.read_output; tests/runner_cases/claude-code/schema-failure.json)
  When claude's own schema check refuses every answer, it ends with subtype success and a prose `result`.
  - [x] The `result` text, so a prose question or an answer the harness's schema check refused is nudged as prose _(recommended, built)_
  - [ ] A schema-failure ending with no nudge
  - [ ] Other:

- [ ] **A20. How does claude's own budget stop map to an ending?** — built (task dag-runner/03 · runner_claude.read_output)
  The contract has a `budget` limit, and claude reports this stop with is_error true.
  - [x] Subtype `error_max_budget_usd` (or terminal_reason `budget_exhausted`) is the `budget` limit _(recommended, built)_
  - [ ] An `error` ending
  - [ ] Other:

- [ ] **A21. Where is the billing setting read from?** — built (task dag-runner/03 · runner_claude.setting_billing)
  Task 04 adds the `runners:` settings; the proposal says `runners.<name>.billing`.
  - [x] `runners.claude-code.billing` in the project settings (.claude/review/project), read without schema validation; an invalid value is ignored _(recommended, built)_
  - [ ] Only a constructor argument until task 04
  - [ ] Other:

- [ ] **A22. How does `claude-code` get into `runners.RUNNERS`?** — built (task dag-runner/03 · plugins/discipline/src/discipline/runner_claude.py (@register))
  This task does not own runners.py, so `get_runner('claude-code')` works only after `discipline.runner_claude` is imported.
  - [x] It registers itself when `runner_claude` is imported; task 04, which owns runners.py, imports it with the role mapping _(recommended, built)_
  - [ ] runners.py imports the adapter now
  - [ ] Other:

- [ ] **A23. What does a usage record's `seconds` measure?** — built (task dag-runner/03 · runner_claude.read_output)
  The runner times its own nodes (SPEC §6.8). `duration_ms` leaves out claude's start-up.
  - [x] The runner's own wall-clock time for the attempt _(recommended, built)_
  - [ ] claude's `duration_ms`
  - [ ] Other:

- [ ] **A24. `--plugin-dir` is worked out again as `__file__.parents[2]` and ignores plugin.root(), so outside a checkout it points at the wrong folder** — built (plugins/discipline/src/discipline/runner_claude.py:34)
  Review (behaviour): The spec says `--plugin-dir <this plugin's folder>` but not what happens when the folder found (DISCIPLINE_PLUGIN_ROOT, the checkout, or a wheel's bundled `_plugin/`, which carries only agents/ and skills/) is not a plugin Claude Code can load.
  - [x] End the attempt as an `error` naming the folder and DISCIPLINE_PLUGIN_ROOT before claude starts _(recommended, built)_
  - [ ] Run claude anyway with that folder (the agents and guard hooks silently missing)
  - [ ] Bundle hooks/ and .claude-plugin/ into the wheel so an installed CLI always has a loadable plugin
  - [ ] Other:
  <!-- review: {"file": "plugins/discipline/src/discipline/runner_claude.py", "lens": "behaviour", "title": "`--plugin-dir` is worked out again as `__file__.parents[2]` and ignores plugin.root(), so outside a checkout it points at the wrong folder", "unit": "records"} -->

- [ ] **A25. Where does a runner's billing setting live in `runners:`?** — built (task dag-runner/04 · plugins/discipline/src/discipline/runners.py resolve; config.py PROJECT['runners']; docs/SPEC.md §6.9 'Roles to runners')
  The brief puts billing in `default`, while the proposal §3.3 and task 03's adapter read `runners.<name>.billing`; supporting both keeps task 03 working.
  - [x] Both `runners.<runner>.billing` (the key task 03's adapter already reads) and `runners.default.billing`; the runner's own entry wins, and the default's applies only to roles on the default's runner _(recommended, built)_
  - [ ] Only `runners.default.billing` (as the brief writes it), dropping `runners.<runner>.billing`
  - [ ] Only `runners.<runner>.billing`
  - [ ] Other:

- [ ] **A26. Does a role's entry without a model take the default's model?** — built (task dag-runner/04 · plugins/discipline/src/discipline/runners.py resolve; docs/SPEC.md §6.9 'Roles to runners')
  Another harness's model name would mean nothing to a different runner.
  - [x] Yes when it names the default's runner, otherwise no model (the runner's default) _(recommended, built)_
  - [ ] Never: a role entry without a model always uses its runner's default model
  - [ ] Always, whatever runner it names
  - [ ] Other:

- [ ] **A27. What capabilities does the fake runner declare?** — built (task dag-runner/04 · plugins/discipline/src/discipline/runners.py FakeRunner.capabilities; docs/SPEC.md §6.9 'Runners')
  Task 02 declared schema=False and read_only=False, which the new plan-time refusal would turn into refusing the fake runner for every role, so task 07's scenarios couldn't run.
  - [x] Every capability (schema, read-only, resume, tokens, cost), so the loops' scenarios can map every role to it; tests needing fewer declare a subclass _(recommended, built)_
  - [ ] Only what it really does (no schema enforcement, no read-only tools), so plan-time refusal refuses it for every role
  - [ ] Other:

- [ ] **A28. Is `runner` required in `runners.default` and in each role's entry?** — built (task dag-runner/04 · plugins/discipline/src/discipline/config.py PROJECT['runners'])
  The brief marks only model, billing and effort as optional. Resolution still falls back to claude-code when it is missing.
  - [x] Required in both (a missing one is a check problem), as the brief's `{runner, model?, ...}` shows _(recommended, built)_
  - [ ] Optional, defaulting to the default's runner or `claude-code`
  - [ ] Other:

- [ ] **A29. How does `discipline prompt answers` get the number of answered assumptions?** — built (task dag-runner/04 · plugins/discipline/src/discipline/prompt.py answers_parts)
  §6.6 says what the repository holds is read there; the workflow's step is given the plan's count, which is the same number.
  - [x] It counts them when it runs (`assumptions.summary()['answered']`, as `build plan` counts them), with no flag _(recommended, built)_
  - [ ] A `--answered N` argument given by the caller
  - [ ] Other:

- [ ] **A30. How does the answers role join the role list without changing `prompt.ROLES`?** — built (task dag-runner/04 · plugins/discipline/src/discipline/prompt.py ROLES, ALL_ROLES)
  The brief says role names are `prompt.ROLES` plus `answers`.
  - [x] `prompt.ROLES` stays the workflows' nine roles; `prompt.ALL_ROLES` adds `answers`, used by the runner and the unknown-role message _(recommended, built)_
  - [ ] Add `answers` to `prompt.ROLES` (needs the phase 1 CHANGELOG notes changed, which test_plugin pins to ROLES)
  - [ ] Other:

- [ ] **A31. Task dag-runner/04 could not be finished inside its paths: the build loop widened them by plugins/discipline/src/discipline/cli.py, README.md. Does the widening stand?** — built (task dag-runner/04 · plugins/discipline/src/discipline/cli.py, README.md)
  Why: cli.py: the help's prompt role list must name answers; README.md: the command table must name the answers role Ordered after it: dag-runner/09, dag-runner/12 (their `depends-on`).
  - [x] Confirmed: the task needed these paths, and the widening stands _(recommended, built)_
  - [ ] It should have been a task of its own
  - [ ] Other:

- [ ] **A32. Which stages may a pipeline file drop?** — built (task dag-runner/05 · plugins/discipline/src/discipline/pipelines.py rules (OPTIONAL); docs/SPEC.md §6.9 'Pipeline files')
  The brief says a file 'may drop the optional stages', which implies the rest are required; dropping `touched` or `record` would silently lose a check or the records.
  - [x] Only the optional ones (`answers`, `push`); every other stage is required, once _(recommended, built)_
  - [ ] Only those the proposal names explicitly (`verify`, `review` before `commit`); any other stage may be dropped
  - [ ] Other:

- [ ] **A33. Can a file give a stage a different role?** — built (task dag-runner/05 · plugins/discipline/src/discipline/pipelines.py ROLE_OF)
  A builder's prompt on a review stage is never meaningful, and a free role would let a file turn a read-only step into a writing one.
  - [x] No: each stage kind has one fixed role (or none for the CLI's stages); another role is refused _(recommended, built)_
  - [ ] Yes: any known role, checked only for read-only agreement and a runner
  - [ ] Other:

- [ ] **A34. How could a pipeline file 'build an unaccepted proposal', and how is that refused?** — built (task dag-runner/05 · plugins/discipline/src/discipline/pipelines/build.yaml (slice, plan); pipelines.py ACCEPTED)
  The brief lists the rule but no field it applies to; an explicit `proposals: accepted` makes the rule visible and checkable.
  - [x] Through a `proposals` key on the `slice` and build `plan` stages, which must be `accepted` _(recommended, built)_
  - [ ] No key at all: the rule is left to the engine (task 07)
  - [ ] Other:

- [ ] **A35. Where do the review pipeline's limits come from when `init` fills the defaults?** — built (task dag-runner/05 · plugins/discipline/src/discipline/pipelines.py _fills; docs/SPEC.md §6.9)
  The brief says to fill from 'the review limits', but no such setting exists; maxUnits and maxDelta are only workflow arguments today.
  - [x] The review loop's defaults (maxUnits 8, maxDelta 2): the project settings have no review limits yet _(recommended, built)_
  - [ ] A new `review:` key in the project settings (config.py, not this task's path)
  - [ ] Other:

- [ ] **A36. What does `pipelines diff --default` compare the project's copy against?** — built (task dag-runner/05 · plugins/discipline/src/discipline/pipelines.py diff)
  Comparing against the filled default shows only what someone tuned by hand.
  - [x] The current default filled from the project's settings, so a fresh `init` copy shows no difference _(recommended, built)_
  - [ ] The plugin's raw default, so the settings' numbers show as differences
  - [ ] Other:

- [ ] **A37. What is the reviewers', skeptics' and second verifiers' default concurrency?** — built (task dag-runner/05 · plugins/discipline/src/discipline/pipelines/review.yaml)
  The workflow spawns them per unit at once; the default should match that.
  - [x] 8 (the default maxUnits), as the review loop runs one per unit in parallel _(recommended, built)_
  - [ ] 1
  - [ ] Other:

- [ ] **A38. What exit code does `pipelines diff --default` use?** — built (task dag-runner/05 · plugins/discipline/src/discipline/pipelines.py main)
  It is a query command; exit 0 keeps it out of the way of scripts that run it to look.
  - [x] 0 always (it prints the diff, or says the copy is the default) _(recommended, built)_
  - [ ] 1 when the copy differs, as diff(1) does
  - [ ] Other:

- [ ] **A39. Is a key a pipeline doesn't read a problem or a warning?** — built (task dag-runner/05 · plugins/discipline/src/discipline/pipelines.py rules)
  The brief's tricky inputs include an unknown key without saying how it is treated.
  - [x] A warning, as unknown keys are for the configs (SPEC §5); a key starting with `_` is a comment _(recommended, built)_
  - [ ] A problem that refuses the pipeline
  - [ ] Other:

- [ ] **A40. Task dag-runner/05 could not be finished inside its paths: the build loop widened them by README.md, plugins/discipline/README.md. Does the widening stand?** — built (task dag-runner/05 · README.md, plugins/discipline/README.md)
  Why: README.md: The README's command table must have a `discipline pipelines` row naming show, init and diff (tests/test_plugin.py test_the_command_table_names_every_command_and_subcommand), now that cli.py registers the command as the brief asks.; plugins/discipline/README.md: Its command list after '`discipline help` lists the commands:' must name exactly cli.COMMANDS (tests/test_plugin.py test_the_plugin_readme_lists_exactly_the_cli_s_commands), and `pipelines` is now one of them. Ordered after it: dag-runner/12 (their `depends-on`).
  - [x] Confirmed: the task needed these paths, and the widening stands _(recommended, built)_
  - [ ] It should have been a task of its own
  - [ ] Other:

- [ ] **A41. What happens to a new run worktree when `worktreeSetup` fails?** — built (task dag-runner/06 · plugins/discipline/src/discipline/worktrees.py create(); docs/SPEC.md §6.9 "Run worktrees, claims and delivery")
  The brief says a failing setup stops the run with its output, but not whether the half-made worktree stays.
  - [x] Remove the worktree and branch again (nothing was built there); the error carries the setup's output _(recommended, built)_
  - [ ] Keep the worktree and branch so a person can look at the failed setup
  - [ ] Other:

- [ ] **A42. How does a CLI command know which run it works for, so it doesn't leave out its own claims?** — built (task dag-runner/06 · worktrees.current_run(); tasks.claimed_elsewhere(); review.claimed_elsewhere())
  The brief says plans leave out what another live run claimed, but not how a plan identifies its own run.
  - [x] The environment variable DISCIPLINE_RUN, set by the runner; with none set (a person's command), every live run's claims are left out _(recommended, built)_
  - [ ] A --run flag on build plan, tasks plan and review plan
  - [ ] Other:

- [ ] **A43. Which plans leave out claims, and what does a claimed unit hold back?** — built (task dag-runner/06 · plugins/discipline/src/discipline/tasks.py plan(); build.py plan() reviewPending.reviewing; review.py cmd_plan)
  build plan calls tasks.plan, so changing it there covers both, and holding units another run reviews matches how a live review run is treated today.
  - [x] tasks plan and build plan (one shared queue) leave out claimed tasks and overlapping path locks, and hold back tasks in units another run reviews; review plan leaves out claimed units and lists them under `claimed` only when there are any _(recommended, built)_
  - [ ] Only build plan and review plan, as the brief names them, and only claimed tasks and units
  - [ ] Other:

- [ ] **A44. What does the delivery merge commit's Verified: line name, and does the smoke command run there?** — built (task dag-runner/06 · worktrees._merge(); docs/SPEC.md §6.9)
  The brief asks for a full gate on the merged tree and a Verified line worked out from the records as build commit does; it doesn't mention smoke.
  - [x] Only the gate that ran on the merged tree (`gate` or `gate (cached)`); the smoke command doesn't run at delivery _(recommended, built)_
  - [ ] Run the smoke command too and name it, as build commit does after its gate
  - [ ] Use `discipline build stamp` in the temporary worktree, which can also name the review
  - [ ] Other:

- [ ] **A45. After a merge delivery, does the run's branch move to the merge commit?** — built (task dag-runner/06 · worktrees._advance())
  The proposal doesn't say. Moving it also keeps the merge commit on a branch when fast-forwarding the target has to wait.
  - [x] Yes: fast-forward the run's worktree to the merge, so its next batch builds on it and its next delivery is a fast-forward _(recommended, built)_
  - [ ] No: leave the run's branch at its own commit; the next delivery merges again
  - [ ] Other:

- [ ] **A46. How long does a delivery wait for the delivery lock?** — built (task dag-runner/06 · worktrees.LOCK_TIMEOUT, deliver(lock_timeout=...))
  The brief says one delivery at a time; another run's delivery can take as long as a full gate.
  - [x] 30 minutes, then the delivery waits (recorded, for a later retry) _(recommended, built)_
  - [ ] Indefinitely
  - [ ] A run setting
  - [ ] Other:

- [ ] **A47. Is a delivered run's worktree removed when it still holds uncommitted changes?** — built (task dag-runner/06 · worktrees.finish())
  Removing it would destroy work that can't be recovered; the brief only says delivered runs are removed and undelivered ones kept.
  - [x] No: keep it, with the reason (its uncommitted files) in run.json as `kept` _(recommended, built)_
  - [ ] Yes: remove it whenever the branch is in the target
  - [ ] Other:

- [ ] **A48. How are run worktrees kept out of the person's `git status` before task 11 adds the .gitignore lines?** — built (task dag-runner/06 · worktrees._ignore_worktrees())
  Without it, the primary worktree sees the nested worktree as an embedded repository, which changes the code tree the gate cache keys a pass by (a test showed this).
  - [x] Write `.discipline/worktrees/.gitignore` containing `*` when the first run worktree is made _(recommended, built)_
  - [ ] Rely on task 11's .gitignore lines only
  - [ ] Other:

- [ ] **A49. Does an old .claude/review/gate.jsonl that git tracks still turn the gate cache off?** — built (task dag-runner/06 · gate._cache_lines(), gate_run(); tests/test_gate_cache.py test_an_old_cache_git_tracks_is_neither_trusted_nor_committed)
  The new file is outside every tree, so it can never hold other clones' rows; the old reason to turn the cache off no longer applies to it.
  - [x] No: it is not read (gate-speed.md#a16 still holds for it), but this machine's passes in the new file count, so `build commit` can reuse the verification's pass _(recommended, built)_
  - [ ] Yes: keep ignoring the whole cache while the old file is tracked
  - [ ] Other:

- [ ] **A50. How do command nodes run the CLI: as calls in the runner's process, or as subprocesses?** — built (task dag-runner/07 · plugins/discipline/src/discipline/run.py Executor.perform_command; docs/decisions/2026-12-31-the-runner-s-command-nodes-run-the-cli-in-the-run-s-worktree.md)
  The brief says in-process, but `review.ROOT` and about 15 module constants are fixed to the checkout they were imported in, so a call would act on the wrong checkout.
  - [x] `python -m discipline` subprocesses in the run's worktree (built; a recorded technical decision) _(recommended, built)_
  - [ ] Calls in the runner's process with the modules re-rooted
  - [ ] Reworking the modules to take their root as an argument
  - [ ] Other:

- [ ] **A51. Where does the run's record (the runs-log lines) end up?** — built (task dag-runner/07 · plugins/discipline/src/discipline/run_build.py call_record, call_record_commit; docs/SPEC.md §6.9 "The build pipeline")
  The spec doesn't say. One cost: a run that builds nothing still adds a records-only commit to the target.
  - [x] Written in the run's worktree; when agents commit and nothing else is uncommitted there, committed on its own as "Record run <id>" (`Verified: none (records only)`) and delivered; otherwise it stays beside the uncommitted work _(recommended, built)_
  - [ ] Appended to the person's checkout's runs log, as the workflow does today
  - [ ] Only in the run's events, never in git
  - [ ] Other:

- [ ] **A52. Where does `build push` run, and when?** — built (task dag-runner/07 · plugins/discipline/src/discipline/run_build.py close_batch (cwd "@target"))
  Commits land on the run branch; pushing means pushing the target after delivery.
  - [x] In the worktree that has the target checked out, only after a delivery that succeeded; skipped while the delivery waits _(recommended, built)_
  - [ ] In the run's worktree (its branch has no upstream, so the push is refused)
  - [ ] Never from the runner until task 09
  - [ ] Other:

- [ ] **A53. What does a delivery that stops (merge conflict, or the gate fails on the merge) do to the run?** — built (task dag-runner/07 · plugins/discipline/src/discipline/run_build.py Build.deliver)
  Proposal §3.6 says delivery stops for that run, but not whether building goes on.
  - [x] Stops the run, with the reason and the next step (`discipline run deliver`) _(recommended, built)_
  - [ ] The run keeps building on its branch and every delivery is retried
  - [ ] Other:

- [ ] **A54. Which steps get a `kind: step` line, and what does `tokens` count?** — built (task dag-runner/07 · plugins/discipline/src/discipline/run.py Executor.step_of; docs/SPEC.md §6.9 "The executor")
  The brief says each agent node writes its step line; the step line has a single `tokens` number.
  - [x] Agent nodes only; tokens = input + output (cache left out); command durations stay in the run's events _(recommended, built)_
  - [ ] Command nodes too, with role `command`, as the workflow logs its bookkeeping agents
  - [ ] Other:

- [ ] **A55. Does a failing step block anything?** — built (task dag-runner/07 · plugins/discipline/src/discipline/run.py; docs/decisions/2026-12-31-the-build-pipeline-is-a-program-of-steps-replayed-from-the-r.md)
  The build loop carries on beside a failed task (e.g. a failed builder next to a good one).
  - [x] The node ends `failed`, but nothing is added after it in advance, so it blocks nothing; the program reads the outcome and decides _(recommended, built)_
  - [ ] Successors are added up front and get blocked
  - [ ] Other:

- [ ] **A56. What is a run's last event?** — built (task dag-runner/07 · plugins/discipline/src/discipline/run_build.py _execute)
  runs.py only defines `run-stopped`; task 10's `run status` reads it.
  - [x] `run-stopped` with the reason, what a person does next and `done: true`, for every end _(recommended, built)_
  - [ ] A separate `run-finished` event for a normal end
  - [ ] Other:

- [ ] **A57. When the user commits (commits.by user), where does the work stay?** — built (task dag-runner/07 · plugins/discipline/src/discipline/run_build.py; worktrees.finish)
  The person's checkout is never built in, so the workflow's 'left in your tree' becomes 'left in the run's worktree'.
  - [x] Uncommitted in the run's worktree, which is kept with the reason _(recommended, built)_
  - [ ] Copied into the person's checkout
  - [ ] Other:

- [ ] **A58. What does the review run's `agents` count in the runs log?** — built (task dag-runner/08 · plugins/discipline/src/discipline/run_review.py (run_info); docs/SPEC.md §6.9 "The review pipeline", Evidence)
  The workflow counts every spawned agent, its bookkeeping agents included. The runner runs those as commands, so the counts differ by design.
  - [x] The review's agent nodes only; plan, touched, record and the input writes are command steps here and are not counted _(recommended, built)_
  - [ ] The workflow's count, with the bookkeeping steps as agents (spawned + 1)
  - [ ] Other:

- [ ] **A59. Where do a standalone review run's records and the fixer's changes go?** — built (task dag-runner/08 · plugins/discipline/src/discipline/run_review.py start/_execute; docs/SPEC.md §6.9)
  The spec says nothing about committing a review run's output. Task 09's `discipline run review` command may want to revisit this.
  - [x] They stay uncommitted in the run's worktree, which is kept with the reason, as the review loop leaves them uncommitted in the checkout _(recommended, built)_
  - [ ] Committed on the run branch and delivered to the target like a build commit
  - [ ] Other:

- [ ] **A60. How many of the build's review-stage agents run at once?** — built (task dag-runner/08 · plugins/discipline/src/discipline/run_build.py concurrency_of; docs/SPEC.md §6.9 "The build pipeline")
  The executor's concurrency is per node kind, and builders and reviewers are both `agent` nodes.
  - [x] The build stage's agent concurrency (concurrency is per node kind) _(recommended, built)_
  - [ ] The review pipeline's review-stage concurrency (8) for the read-only agents
  - [ ] Other:

- [ ] **A61. Does the review pipeline take the workflow's `reviewModel` argument?** — built (task dag-runner/08 · plugins/discipline/src/discipline/run_review.py Review options; docs/SPEC.md §6.9)
  Phase 2 puts each role's model in the runner mapping. A per-run override is not specified.
  - [x] No: models come from the runner mapping (`runners.roles.<role>.model`) _(recommended, built)_
  - [ ] Yes, as an option that overrides the reviewer's and delta reviewer's model
  - [ ] Other:

- [ ] **A62. What happens to a unit another run claims between `review plan` and this run's claim?** — built (task dag-runner/08 · plugins/discipline/src/discipline/run_review.py (claim-units step))
  The plan already leaves out claimed units. This only covers the race window after it.
  - [x] It is not reviewed and counts as a failed unit (stays unmarked, and the build's review is incomplete) _(recommended, built)_
  - [ ] It is dropped silently from the review
  - [ ] Other:

- [ ] **A63. What does a review record when its budget runs out partway through?** — built (task dag-runner/08 · plugins/discipline/src/discipline/run_review.py Review.__call__; docs/SPEC.md §6.9)
  The review loop has no budgets. Budgets are new with the runner.
  - [x] Nothing is recorded or marked: every unit is reviewed again later _(recommended, built)_
  - [ ] Record the outcomes found so far, without marking
  - [ ] Other:

- [ ] **A64. What does the review's own `kind: run` line in the runs log carry?** — built (task dag-runner/08 · plugins/discipline/src/discipline/run_review.py (record step); plugins/discipline/src/discipline/review.py run_row (not owned))
  The second option needs a change to review.py, which this task does not own.
  - [x] What `review record` writes today: no dagRun id, pipeline hash or runner mapping on the review's run line, though its step lines carry seconds, tokens and cost _(recommended, built)_
  - [ ] Extend `review record` to carry dagRun, pipeline and runners for review runs too
  - [ ] Other:

- [ ] **A65. What does a detached start print, given that `run status` doesn't exist until task 10?** — built (task dag-runner/09 · plugins/discipline/src/discipline/run.py detach(); docs/SPEC.md §6.9 "The run commands")
  The brief says to print `discipline run status <id>` and also says never to print a command that doesn't work. Task 10 should add the status line.
  - [x] The run id, its pid, the output log's path and `discipline run stop <id>` _(recommended, built)_
  - [ ] Only the run id
  - [ ] The run id and `discipline run status <id>` (a command that doesn't work yet)
  - [ ] Other:

- [ ] **A66. What exit code does a foreground run return?** — built (task dag-runner/09 · plugins/discipline/src/discipline/run.py foreground())
  The spec doesn't say. CI may want a non-zero exit when a gate fails after its repair.
  - [x] 0 for a run that ran to its end, whatever stopped it (a budget, nothing ready, a failed gate); 1 for a refusal, a failed run or a stop _(recommended, built)_
  - [ ] Non-zero whenever the run stopped for anything other than 'nothing left to build'
  - [ ] Other:

- [ ] **A67. How does `run stop` end a run's agents?** — built (task dag-runner/09 · run.py cmd_stop(), end_children(), on_stop_signals(); decision 2026-12-31-run-stop-signals-...)
  The agents run in groups of their own, so signalling the run's group wouldn't reach them, and it could cut off a delivery's git merge in the person's checkout.
  - [x] TERM to the run's process, which ends the process groups its children lead (TERM, then KILL); in-process git commands are left to finish; KILL after 60 s _(recommended, built)_
  - [ ] killpg on the run's own process group
  - [ ] Other:

- [ ] **A68. Where does a stopped run's `kind: run` line go, and what happens to it on resume?** — built (task dag-runner/09 · run.py write_stopped_lines(), drop_stopped_lines())
  call_record writes one line per run id, so keeping the stop's line would hide the resumed run's totals.
  - [x] Into the run's worktree's runs log with interrupted:true; a resume removes it so the resumed run's record is its only line _(recommended, built)_
  - [ ] Keep it and let the resumed record be skipped (call_record deduplicates by dagRun)
  - [ ] Other:

- [ ] **A69. Should a review run stopped by its budget also get a `kind: run` line?** — built (task dag-runner/09 · run.py close_stopped(); docs/SPEC.md §6.9 "The review pipeline")
  The brief's evidence line is the build's (task 07), which already writes it for a budget stop. The spec says a review stopped mid-way by its budget records and marks nothing.
  - [x] No: only stops by `run stop` or Ctrl-C get one; a budget-stopped review records nothing, as §6.9 already says _(recommended, built)_
  - [ ] Yes, written by the CLI after the run
  - [ ] Other:

- [ ] **A70. Does `run deliver` push?** — built (task dag-runner/09 · run.py cmd_deliver())
  A delivery that waited skipped the build pipeline's push step.
  - [x] Only when commits.push is agent: `build push` in the worktree that has the target checked out, never forcing _(recommended, built)_
  - [ ] Never
  - [ ] Other:

- [ ] **A71. What do `run doctor`'s probes ask, and what counts as passing?** — built (task dag-runner/09 · run.py probes(), doctor(), cmd_doctor())
  The brief names the four capabilities but not the prompts or the checks.
  - [x] A schema answer and a shell command (`git rev-parse HEAD`) with a writing role (else a read-only one); a write of a given word with a writing role; a read-only read that must not write (a permission denial of the write passes); a declared token or cost report that isn't given is a problem; exit 1 when anything is listed _(recommended, built)_
  - [ ] Fewer probes, or the same probes with each mapped role
  - [ ] Other:

- [ ] **A72. How is `--proposal` handled until a build run can be scoped to proposals?** — built (task dag-runner/09 · run.py cmd_start(); docs/SPEC.md §6.9)
  `build plan` has no proposal scope; scoping needs build.py and run_build.py (see needsPaths).
  - [x] The parser accepts it and the start refuses it in one line: 'not built yet' _(recommended, built)_
  - [ ] Leave the flag out
  - [ ] Other:

- [ ] **A73. Task dag-runner/09 could not be finished inside its paths: the build loop widened them by README.md, plugins/discipline/README.md. Does the widening stand?** — built (task dag-runner/09 · README.md, plugins/discipline/README.md)
  Why: README.md, plugins/discipline/README.md: the claims tests need both READMEs to name discipline run Ordered after it: dag-runner/12 (their `depends-on`).
  - [x] Confirmed: the task needed these paths, and the widening stands _(recommended, built)_
  - [ ] It should have been a task of its own
  - [ ] Other:

- [ ] **A74. Which way round should dag-runner/10 and dag-runner/13, which both own run.py, be ordered?** — built (task dag-runner/09 · docs/tasks/dag-runner/13-run-build-proposal-a-build-run-scoped-to-some-prop.md (depends-on))
  Task 13's brief says `run status` shows the run's scope, and `run status` is built by task 10, so 13 goes after 10.
  - [x] 13 depends on 10 _(recommended, built)_
  - [ ] 10 depends on 13
  - [ ] Other:

- [ ] **A75. How does `run status` tell a stall from a quiet node, given that the run's process records no heartbeats or CPU samples?** — built (task dag-runner/10 · plugins/discipline/src/discipline/runstatus.py `stalls`; docs/SPEC.md §6.9 "Run status and the ETA" (Stalls))
  The idle rule from task 02 needs output and CPU time, which only the run's own process sees. CPU anywhere in the run's tree counts for every node in it.
  - [x] A node past its idle limit since its last event, where the run's whole process tree gained no CPU over two process-table samples one second apart (taken only when some node is past its limit) _(recommended, built)_
  - [ ] Have the executor write heartbeats and CPU samples into the events (changes task 07's executor)
  - [ ] Use event times only (a long gate would look stalled)
  - [ ] Other:

- [ ] **A76. Which concurrency does the ETA schedule at?** — built (task dag-runner/10 · plugins/discipline/src/discipline/runstatus.py `concurrency`)
  run.json does not record the pipeline's concurrency.
  - [x] The most nodes of each kind seen running at once in the events, at least 1, and at least the run's `concurrency` option for agents _(recommended, built)_
  - [ ] Load the run's pipeline file from its worktree, which may be gone
  - [ ] Other:

- [ ] **A77. What does the ETA cover, when the build program adds nodes one step at a time and the graph never holds future rounds?** — built (task dag-runner/10 · plugins/discipline/src/discipline/eta.py `estimate`, runstatus.py `early`; docs/SPEC.md §6.9)
  The proposal's §3.8 assumes the remaining graph is known. In practice it holds little more than the running step.
  - [x] The unfinished nodes the graph knows, plus expected growth weighted by past frequency; labelled a lower bound before the first batch closes (build: no commit finished; review: reviewers not yet in the graph) and while a node has no history _(recommended, built)_
  - [ ] Also estimate the remaining rounds from `build plan` (tasks ready, the task limit)
  - [ ] Other:

- [ ] **A78. Where do the ETA's size buckets (a task's changed lines, a unit's files) come from?** — built (task dag-runner/10 · plugins/discipline/src/discipline/eta.py `size_of`)
  Step lines and node refs today carry a task id or a unit name, not a size.
  - [x] `lines` or `files` in a step's or node's inputs/refs, put into buckets; none of the pipelines record them yet, so for now steps are unsized and grouped by role and runner _(recommended, built)_
  - [ ] Compute a historical task's changed lines from git and its task file at status time
  - [ ] Other:

- [ ] **A79. Which node states does the one-run view show?** — built (task dag-runner/10 · plugins/discipline/src/discipline/runstatus.py NODE_STATES)
  The graph has a `failed` state, and hiding it would mislead a person.
  - [x] done, running, waiting (ready or not), failed, blocked, stopped: `failed` kept as its own state _(recommended, built)_
  - [ ] Only the five the brief names, with failed folded into blocked or done
  - [ ] Other:

- [ ] **A80. Where does the runs section go in `discipline report`, and where does its data come from?** — built (task dag-runner/10 · plugins/discipline/src/discipline/report.py `runs_section`, `main`)
  The run folders are git-ignored and local, but they are the only record that shows running and stopped runs.
  - [x] A last section after the signals, read from the checkout's `.discipline/runs/` folders; `--since` filters by the day a run was made _(recommended, built)_
  - [ ] Read the `kind: run` lines with `dagRun` from the runs log (committed, but missing runs that are still running or stopped)
  - [ ] Other:

- [ ] **A81. Should init write the pipeline files after copying the templates, so a new repository's pipelines are filled from the template project.yaml it just copied?** — built (task dag-runner/11 · plugins/discipline/src/discipline/init.py install/write_pipelines; docs/SPEC.md §6.9 "Pipeline files" (marked assumed))
  If the settings are changed later in bootstrap, the pipeline files don't follow; `discipline pipelines diff --default` shows the difference.
  - [x] After the templates: settings read from the project.yaml that is there once copying is done (built) _(recommended, built)_
  - [ ] Before the templates: the plugin's plain defaults
  - [ ] Only when a project.yaml already existed before init
  - [ ] Other:

- [ ] **A82. How should init report a pipeline file that already exists?** — built (task dag-runner/11 · plugins/discipline/src/discipline/init.py main)
  Only the wording and the result keys; can be changed later.
  - [x] Its own line: "kept (exists; `discipline pipelines diff --default <name>` shows how it differs)", in a separate `pipelines-kept` result key (built) _(recommended, built)_
  - [ ] Add it to the general `kept` list with "merge by hand"
  - [ ] Other:

- [ ] **A83. Is init's own copy of what `pipelines.init` does acceptable?** — built (task dag-runner/11 · plugins/discipline/src/discipline/init.py write_pipelines)
  About 15 lines repeated; pipelines.py belongs to task 05's paths.
  - [x] A `write_pipelines` in init.py that uses `pipelines.project_file`, `default_text` and `settings`, so it can do a dry run and return what it wrote (built) _(recommended, built)_
  - [ ] Change `pipelines.init` to take dry_run and return lists (pipelines.py is not in this task's paths)
  - [ ] Other:

- [ ] **A84. Task dag-runner/11 could not be finished inside its paths: the build loop widened them by plugins/discipline/tests/test_runs.py, plugins/discipline/tests/test_run_build.py. Does the widening stand?** — built (task dag-runner/11 · plugins/discipline/tests/test_runs.py, plugins/discipline/tests/test_run_build.py)
  Why: plugins/discipline/tests/test_runs.py: test_a_linked_worktree_writes_to_the_primary_worktree should assert that `linked/.discipline/runs` is absent, not `linked/.discipline`: init now commits the pipeline files in .discipline/pipelines/ (docs/SPEC.md §6.9, proposal §3.7).; plugins/discipline/tests/test_run_build.py: RunRepo changes the settings after init, so it should rewrite the pipeline files from those settings (delete .discipline/pipelines/ and run pipelines.init, or remove them so the defaults filled from the settings apply). Otherwise the parallel test's build.concurrency 2 is ignored. The delivery-conflict test's mocked deliver should move main only on its first call: now that .discipline/runs/ is ignored, the second commit has nothing in it. Ordered after it: dag-runner/13 (their `depends-on`).
  - [x] Confirmed: the task needed these paths, and the widening stands _(recommended, built)_
  - [ ] It should have been a task of its own
  - [ ] Other:

- [ ] **A85. init now freezes the template's build settings into pipeline copies, so later edits to project.yaml's build block no longer reach `discipline run`** — built (plugins/discipline/src/discipline/init.py:342)
  Review (behaviour): Before this change, a new repository had no `.discipline/pipelines/` copies. `run.load_pipeline` (run.py:528) then filled the default from the live settings on every start, so `build.maxTasks`, `build.batch` and `build.concurrency` in `.claude/review/project.yaml` always applied. Now `discipline init` writes the copies straight away, using the template's values (concurrency 1, maxTasks 8, batch.tasks 1). Two things change those settings afterwards: the bootstrap's later steps (batch 3 row 3 and step 11 fill project.yaml), and retro, which the template's own comment (project.yaml lines 59-60) says proposes a larger batch. After either, `pipelines.load` finds the project's copy and uses its frozen numbers, so the edit is silently ignored by the runner. `discipline check` reports nothing, because `rules()` does not compare the copy's values with the settings. `discipline pipelines diff --default` then shows a difference nobody tuned. Neither the spec (§6.9 'Pipeline files') nor the proposal's §3.7 nor any assumption a81-a84 says whether a generated copy should follow later settings changes. a81 only settles the order within init.
  - [x] Add a `discipline check` warning (not a failure) when a project pipeline copy's settings-filled values differ from project.yaml's build settings, naming `discipline pipelines diff --default <name>`. Also add one line to bootstrap step 11 saying to re-run the pipelines step after changing build settings. Both can be loosened or removed later. _(recommended, built)_
  - [ ] Current behaviour: the copies keep the values they were generated with, and later settings edits are ignored by `discipline run` without any warning
  - [ ] `discipline check` warns when a pipeline copy's settings-filled values (plan maxTasks/batch, build/verify/repair concurrency) differ from project.yaml's build block, and names `discipline pipelines diff --default`
  - [ ] Bootstrap (after step 11) and the retro skill say to regenerate the copies (delete them and run `discipline pipelines init`) when the build settings change
  - [ ] init writes no copies, and the runner keeps filling the defaults live until someone runs `discipline pipelines init` to tune them (this goes against the proposal's 'discipline init runs it')
  - [ ] Other:
  <!-- review: {"file": "plugins/discipline/src/discipline/init.py", "lens": "behaviour", "title": "init now freezes the template's build settings into pipeline copies, so later edits to project.yaml's build block no longer reach `discipline run`", "unit": "cli"} -->

- [ ] **A86. Should the proposal's `decisions:` list every decision its tasks recorded, or only the one the brief named?** — built (task dag-runner/12 · docs/proposals/dag-runner.md front matter, `decisions:`)
  The field is 'the docs/decisions/ files this proposal led to'; the brief named one; the others were recorded by its tasks.
  - [x] All 13 decisions of tasks 01-11 (from: dag-runner/... or the proposal) _(recommended, built)_
  - [ ] Only 2026-12-31-runs-get-their-own-worktrees-in-phase-2-and-the-runner-needs.md
  - [ ] Other:

- [ ] **A87. How far should the README's plain-words permissions paragraph go beyond the required sentence?** — built (task dag-runner/12 · README.md 'Permissions, in plain words.'; plugins/discipline/README.md 'Permissions.')
  Proposal §3.3 asks for the sentence in plain words; the advice is user-facing copy, not a behaviour.
  - [x] State the sentence, give examples (any file the user can, any command, the network) and suggest a sandbox, container, VM or limited user if that is too much _(recommended, built)_
  - [ ] State only the required sentence
  - [ ] Other:

- [ ] **A88. Should the working skill tell agents to start `discipline run` only where full permissions are acceptable?** — built (task dag-runner/12 · plugins/discipline/skills/working/SKILL.md, bullet 'The loops outside Claude Code, or several at once')
  The brief asks for the commands and to claim nothing not built; the caution is guidance to agents, a prompt change (E10).
  - [x] Yes, one clause in the new bullet _(recommended, built)_
  - [ ] No, only describe the commands
  - [ ] Other:

- [ ] **A89. Task dag-runner/12 could not be finished inside its paths: the build loop widened them by plugins/discipline/src/discipline/cli.py, plugins/discipline/src/discipline/pipelines.py. Does the widening stand?** — built (task dag-runner/12 · plugins/discipline/src/discipline/cli.py, plugins/discipline/src/discipline/pipelines.py)
  Why: plugins/discipline/src/discipline/cli.py: Its docstring (the text `discipline --help` prints) leaves out `discipline run status` and calls the runner and the pipeline files "phase 2, in progress". CliTest.test_the_help_names_every_subcommand and DagRunnerDocsTest.test_the_help_texts_no_longer_call_phase_2_in_progress fail until the help names `run status [RUN] [--watch] [--json]` and drops "in progress".; plugins/discipline/src/discipline/pipelines.py: Its module docstring, printed by `discipline pipelines --help`, says "what the DAG runner is to execute (phase 2, in progress)". Phase 2 is built (SPEC §6.8), and DagRunnerDocsTest.test_the_help_texts_no_longer_call_phase_2_in_progress fails until it is reworded.
  - [x] Confirmed: the task needed these paths, and the widening stands _(recommended, built)_
  - [ ] It should have been a task of its own
  - [ ] Other:

- [ ] **A90. Does a run scoped to some proposals also review and commit other proposals' built tasks that are waiting for review or approval?** — built (task dag-runner/13 · plugins/discipline/src/discipline/build.py plan (in_scope over reviewPending and approval); docs/SPEC.md §6.9 'The run commands', item 'Scoped to proposals')
  The brief says the plan covers only those proposals' tasks but doesn't say whether finishing other proposals' earlier work counts as building them.
  - [x] No: the scoped plan lists only its own proposals' pending-review and approval tasks, so it leaves the others to an unscoped run _(recommended, built)_
  - [ ] Yes: review and commit every pending built task, whatever the scope
  - [ ] Other:

- [ ] **A91. Which `--proposal` names does a start refuse?** — built (task dag-runner/13 · plugins/discipline/src/discipline/run.py proposals_on; build.py scope_of)
  The spec doesn't say. Checking only that the file exists keeps one rule for both the start and `build plan`, and the plan already explains why the tasks wait.
  - [x] Only a name that is no proposal file on the target branch; an unaccepted proposal is allowed and its tasks just wait 'not accepted' _(recommended, built)_
  - [ ] Also refuse a proposal that isn't accepted (or building)
  - [ ] Other:

- [ ] **A92. How does a scoped task that depends on another proposal's ready task show in the plan?** — built (task dag-runner/13 · plugins/discipline/src/discipline/build.py OUTSIDE_SCOPE)
  The run never builds outside its scope, so the dependent task can't start in that run.
  - [x] It waits, with the reason 'depends on X (ready, outside the plan's proposals)' _(recommended, built)_
  - [ ] Its dependency is treated as missing, or the other proposal's task is pulled into the run
  - [ ] Other:

- [ ] **A93. A permission denial during an agent's attempt: does it fail the node even when the agent then returns a schema-valid answer?** — built (task dag-runner/03 · plugins/discipline/src/discipline/runners.py classify)
  The adapter runs with --dangerously-skip-permissions, so a run's denials come only from the plugin's own guard, whose denies are guidance agents read and work around (as in the workflows). The first live run's builder of dag-runner/15 was denied a heredoc that named discipline run stop inside a Python string, finished the task with other tools, and the node was failed anyway.
  - [x] No: a denial followed by a schema-valid answer ends ok, the denials named in its reason; a denial without one ends permission-denied, never nudged _(recommended, built)_
  - [ ] Yes: any denial fails the node (the proposal's §3.3 text as written)
  - [ ] Other:

## Settled
