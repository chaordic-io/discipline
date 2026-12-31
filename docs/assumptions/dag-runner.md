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

## Settled
