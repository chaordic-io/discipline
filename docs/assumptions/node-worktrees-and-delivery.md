# Assumptions: Node worktrees and delivery - rebase, squash, pull requests and merge queues, detect then ask (harness-independence phase 5)

Proposal: [docs/proposals/node-worktrees-and-delivery.md](../proposals/node-worktrees-and-delivery.md) · its tasks: `discipline tasks list --proposal node-worktrees-and-delivery`

<!-- Questions the spec didn't settle while the proposal was built. Each was built on the recommended option
(ticked), unless it is marked blocking. To answer, tick the question: with the ticked option unchanged it
confirms what was built; tick another option instead (and untick the built one), or "Other:" with a few
words, to have it changed. Agents process answered questions into decisions and move them to Settled.
Reference: /discipline:working, "Deciding, assuming, asking". -->

## Open

- [ ] **A1. How strict is the check on an unknown key or value under `delivery:`?** — built (task node-worktrees-and-delivery/01 · plugins/discipline/src/discipline/config.py (PROJECT["delivery"]); docs/SPEC.md §6.9 "The `delivery:` settings")
  The brief says the schema refuses unknown values but doesn't say how hard. A misspelt key like `vai: pr` would otherwise quietly deliver by merge.
  - [x] A `discipline check` problem (PROBLEM): check fails, but the settings still load and readers fall back on phase 2's value _(recommended, built)_
  - [ ] An ERROR: the project settings fail to load
  - [ ] A warning only, as unknown keys elsewhere in the project settings are
  - [ ] Other:

- [ ] **A2. When does the `delivery.unit` / `commits.granularity` warning fire?** — built (task node-worktrees-and-delivery/01 · config.delivery_issues; docs/SPEC.md §6.9)
  The brief says nothing should change for a project without the block, so a block with no `unit` doesn't warn either.
  - [x] Only when `delivery.unit` and `commits.granularity` are both set and disagree (proposal↔task or run↔proposal) _(recommended, built)_
  - [ ] Also when `unit` is left out (treated as run) and the granularity is proposal
  - [ ] Other:

- [ ] **A3. Is `via: pr` refused outside a git repository, or when `git` can't run?** — built (task node-worktrees-and-delivery/01 · config._remotes / delivery_issues)
  A pull request can't work without a remote, whatever the reason there isn't one.
  - [x] Yes: no remote is found, so it is refused _(recommended, built)_
  - [ ] No: the remote check is skipped
  - [ ] Other:

- [ ] **A4. Should the template and pipeline comments describe deliveries that aren't built yet?** — built (task node-worktrees-and-delivery/01 · skills/bootstrap/templates/claude/review/project.yaml; src/discipline/pipelines/build.yaml)
  The rule is that claims match the code; only phase 2's merge delivery exists yet (task 08 covers the docs).
  - [x] Yes, with a line saying the deliveries other than merge arrive in later releases _(recommended, built)_
  - [ ] Describe only the keys and values, with no note
  - [ ] Other:

- [ ] **A5. Does the default build.yaml gain comment lines about the delivery keys?** — built (task node-worktrees-and-delivery/01 · src/discipline/pipelines/build.yaml)
  Existing project copies, including this repo's .discipline/pipelines/build.yaml, now show comment-only differences in `discipline pipelines diff --default`.
  - [x] Yes: comments only, so the pipeline and its hash stay phase 2's _(recommended, built)_
  - [ ] No: leave the file byte-for-byte as it was
  - [ ] Other:

- [ ] **A6. With `delivery.unit: proposal`, what does a build run that doesn't name exactly one proposal do?** — built (task node-worktrees-and-delivery/02 · plugins/discipline/src/discipline/run_build.py Build.start_proposal; docs/SPEC.md §6.9 "Proposal branches and their landing" (#a6))
  The brief covers a run scoped to a proposal (or a task of one); an unscoped run could mix proposals in one batch, and delivering it to the target would let unfinished work reach it.
  - [x] It stops after its first plan, building nothing, and tells the person to start it with `--proposal <name>` _(recommended, built)_
  - [ ] It picks the first proposal the plan selects
  - [ ] It delivers to the target as in phase 2
  - [ ] Other:

- [ ] **A7. Does a run with `unit: proposal` start on the proposal branch instead of the target?** — built (task node-worktrees-and-delivery/02 · plugins/discipline/src/discipline/worktrees.py start_on_proposal; docs/SPEC.md §6.9 (#a7))
  The spec is silent. Starting from the target would make a later run's plan see the proposal's earlier tasks as ready and build them again.
  - [x] Yes: before its first plan, the run's branch is moved to the proposal branch's tip (fast-forward, or `git reset --keep` when the target moved on) _(recommended, built)_
  - [ ] No: the run starts from the target and the proposal branch is merged in at delivery
  - [ ] Change run.py so the run's worktree is made from the proposal branch
  - [ ] Other:

- [ ] **A8. What counts as "the proposal's last task is done" for the squash?** — built (task node-worktrees-and-delivery/02 · plugins/discipline/src/discipline/worktrees.py proposal_state; docs/SPEC.md §6.9 (#a8))
  A commit on the proposal branch is made only after review and any approval, so it can be read from git on a branch the person's checkout doesn't have.
  - [x] Every task file of the proposal on its branch is built with a commit carrying its Task: trailer between the target and the branch's tip, or dropped, or already built on the target _(recommended, built)_
  - [ ] Every task is done by the review ledger (tasks.is_done)
  - [ ] Every task is built, whether committed or not
  - [ ] Other:

- [ ] **A9. What happens with `delivery.integrate: rebase` and `unit: proposal` before rebase is built?** — built (task node-worktrees-and-delivery/02 · plugins/discipline/src/discipline/run_build.py Build.start_proposal; worktrees.land_proposal; docs/SPEC.md §6.9 (#a9))
  Rebase is task 03. Quietly landing another way would not be the integration the project chose.
  - [x] The run is refused after its first plan, saying rebase with unit: proposal isn't built yet (task 03 lifts it) _(recommended, built)_
  - [ ] The branch lands by squash instead
  - [ ] The branch lands by merge instead
  - [ ] Other:

- [ ] **A10. After a rebase delivery, does the run's branch follow to the rebased commits?** — built (task node-worktrees-and-delivery/03 · plugins/discipline/src/discipline/worktrees.py `_follow`; docs/SPEC.md §6.9 (#a10))
  The brief only says the branch is left as it was on failure. Following lets the next batch build on what landed, and lets `finish` see the run as delivered.
  - [x] Yes: `git reset --keep` in its worktree, elsewhere a compare-and-swap of its ref; `branchKept` says why when git refuses _(recommended, built)_
  - [ ] No: the branch keeps its old commits and the next delivery rebases again
  - [ ] Other:

- [ ] **A11. When is the rewrite map written?** — built (task node-worktrees-and-delivery/03 · plugins/discipline/src/discipline/worktrees.py `_rebase_deliver`)
  Rebased commits that never reach the target are thrown away, so mapping them would point readers at nothing.
  - [x] Only once the target has moved to the rebased commits _(recommended, built)_
  - [ ] Also for a rebase that stopped or waited
  - [ ] Other:

- [ ] **A12. With `unit: proposal` and `integrate: rebase`, how do the batches reach the proposal branch?** — built (task node-worktrees-and-delivery/03 · plugins/discipline/src/discipline/worktrees.py `deliver`, `land_proposal`; run_build.py `Build.integrate`)
  Proposal §3.2 says batches land there by merge delivery. This also lifts #a9.
  - [x] By merge, as phase 2 does; only the landing on the target rebases _(recommended, built)_
  - [ ] By rebase onto the proposal branch too
  - [ ] Other:

- [ ] **A13. What does `discipline run deliver` (no mode given) retry with?** — built (task node-worktrees-and-delivery/03 · plugins/discipline/src/discipline/worktrees.py `deliver`)
  run.py isn't owned here and calls `deliver` without a mode.
  - [x] The mode the run's run.json notes (`integrate`), else merge _(recommended, built)_
  - [ ] Always merge
  - [ ] The project's current `delivery.integrate` setting
  - [ ] Other:

- [ ] **A14. Which readers look a gone commit ID up in the map, and when?** — built (task node-worktrees-and-delivery/03 · plugins/discipline/src/discipline/tasks.py `rewritten_base`; trace.py `resolve_fix`, `task_view`)
  The proposal says "when it is gone". I read "evidence" in the brief as the commits trace shows: their Task: trailers survive a rebase.
  - [x] Only an ID that no longer resolves: task `base` (`tasks.load`), `Fixes:` values, `discipline trace` _(recommended, built)_
  - [ ] Also IDs that exist but aren't on the target's line
  - [ ] Other:

- [ ] **A15. Do the rebased commits keep their original `Verified:` trailer?** — built (task node-worktrees-and-delivery/03 · docs/SPEC.md §6.9 "Delivery by rebase")
  Rewriting messages would mean a second rewrite of every commit. The kept line still holds, since the gate ran again.
  - [x] Yes: messages are kept as git's rebase keeps them; each commit was gated again and the per-commit outcome is in the delivery result _(recommended, built)_
  - [ ] Rewrite each message with the new Verified: value
  - [ ] Other:

- [ ] **A16. Task node-worktrees-and-delivery/03 could not be finished inside its paths: the build loop widened them by plugins/discipline/src/discipline/runstatus.py, plugins/discipline/tests/test_runstatus.py. Does the widening stand?** — built (task node-worktrees-and-delivery/03 · plugins/discipline/src/discipline/runstatus.py, plugins/discipline/tests/test_runstatus.py)
  Why: plugins/discipline/src/discipline/runstatus.py: The brief asks for the per-commit gate time in `run status`. `view`, `run_text` and `list_text` only show deliveries that waited or stopped, so they must read `gates` and `gateSeconds` from run.json `delivery` and the deliver nodes' results.; plugins/discipline/tests/test_runstatus.py: The tests for that `run status` output (text and --json) go here.
  - [x] Confirmed: the task needed these paths, and the widening stands _(recommended, built)_
  - [ ] It should have been a task of its own
  - [ ] Other:

- [ ] **A17. `integrate: squash` with `unit: run` silently delivers by merge** — built (plugins/discipline/src/discipline/run_build.py:253)
  Review (behaviour): `Build.integrate` returns `rebase` only for rebase and `merge` for everything else. A project that sets `delivery: {integrate: squash}` and leaves `unit` as `run` gets no check problem, no warning and no log line, and its runs deliver by a merge commit. SPEC §6.9 describes squash only under proposal branches and doesn't say what squash means with `unit: run`. Someone who chose squash to keep their history linear gets merge commits without being told.
  - [x] Add a `discipline check` problem in `config.delivery_issues`: `delivery.integrate` is squash but `delivery.unit` is run, and squash lands a proposal's branch, so it needs `unit: proposal`. This is the restrictive option and can be loosened later. _(recommended, built)_
  - [ ] Current: silently deliver by merge
  - [ ] Make it a `discipline check` problem: `integrate: squash` needs `unit: proposal`
  - [ ] Make it a `discipline check` warning and keep delivering by merge
  - [ ] Other:
  <!-- review: {"file": "plugins/discipline/src/discipline/run_build.py", "lens": "behaviour", "title": "`integrate: squash` with `unit: run` silently delivers by merge", "unit": "records"} -->

- [ ] **A18. With unit: run and via: pr, is the request ready (and set to auto-merge) from the first batch, or a draft until the run ends?** — built (task node-worktrees-and-delivery/04 · plugins/discipline/src/discipline/run_build.py Build.close_batch / Build.request)
  §3.4 settles the draft only for proposal branches; each run batch is gated, finished work.
  - [x] Ready from the first batch; auto-merge set after each batch (a merged request gets a new one for later work) _(recommended, built)_
  - [ ] A draft until the run's end, then ready and auto-merged once
  - [ ] Other:

- [ ] **A19. Which branches may a request push?** — built (task node-worktrees-and-delivery/04 · plugins/discipline/src/discipline/forge.py push_refusal)
  §Q-a 3 refuses the default branch; the runner only ever makes discipline/run/* and discipline/proposal/*.
  - [x] Only discipline/ branches, never the target or the remote's default branch (refs/remotes/<remote>/HEAD) _(recommended, built)_
  - [ ] Any branch except the target and the default branch
  - [ ] Other:

- [ ] **A20. Which remote is pushed to and read for the forge host?** — built (task node-worktrees-and-delivery/04 · plugins/discipline/src/discipline/forge.py remote_of, deliver_request)
  Matches how the landing deletes a proposal branch on the target's remote.
  - [x] branch.<target>.remote, else origin, else the only remote; the host from remote.<name>.url as configured (not rewritten by insteadOf) _(recommended, built)_
  - [ ] Always origin
  - [ ] Other:

- [ ] **A21. Which review outcome goes in the body of a proposal's request that several runs added to?** — built (task node-worktrees-and-delivery/04 · plugins/discipline/src/discipline/forge.py gather/body (Review section))
  The records the run has at hand; each later run rewrites the body with its own.
  - [x] This run's reviews only (the counts of its review stages) _(recommended, built)_
  - [ ] Every review of the proposal's tasks, read from .claude/review/history.jsonl
  - [ ] Other:

- [ ] **A22. Does `run status` call the forge for every run in the list?** — built (task node-worktrees-and-delivery/04 · plugins/discipline/src/discipline/runstatus.py view(live=...), cmd_status)
  A network call per run would slow the list; the brief asks for the state in run status.
  - [x] Only for one run (`run status RUN`, and its --watch); the list and `discipline report` show the state saved when the request node ended _(recommended, built)_
  - [ ] For every listed run
  - [ ] Other:

- [ ] **A23. Does a run that committed no task (only its record) open a request?** — built (task node-worktrees-and-delivery/04 · plugins/discipline/src/discipline/run_build.py Build.close_request)
  A request holding only a 'Record run' commit says nothing to a reviewer.
  - [x] No: a run's own request needs a committed task or an existing request; a proposal's request is updated whenever its branch has commits _(recommended, built)_
  - [ ] Yes, whenever the branch has commits the target doesn't
  - [ ] Other:

- [ ] **A24. Task node-worktrees-and-delivery/04 could not be finished inside its paths: the build loop widened them by plugins/discipline/src/discipline/config.py, plugins/discipline/tests/test_config.py. Does the widening stand?** — built (task node-worktrees-and-delivery/04 · plugins/discipline/src/discipline/config.py, plugins/discipline/tests/test_config.py)
  Why: plugins/discipline/src/discipline/config.py: The `delivery:` schema (PROJECT['delivery'], unknown=PROBLEM) has to accept `forge: github | gitlab`, the override the brief asks for when the host is neither github.com nor gitlab.com. forge.py and run_build.call_request already read it, but `discipline check` refuses the key. The SPEC's '`delivery:` settings' bullet should name it in the same change.; plugins/discipline/tests/test_config.py: It likely pins the delivery schema's 'a mapping {target?, unit?, via?, integrate?, queue?, autoMerge?}' message and keys, so it needs the new key's cases (accepted values, an unknown value refused).
  - [x] Confirmed: the task needed these paths, and the widening stands _(recommended, built)_
  - [ ] It should have been a task of its own
  - [ ] Other:

- [ ] **A25. Does `delivery.integrate` apply when a GitHub pull request enters a merge queue?** — built (task node-worktrees-and-delivery/05 · plugins/discipline/src/discipline/forge.py auto_merge; docs/SPEC.md §6.9 "Merge queues")
  gh 2.108: 'When targeting a branch that requires a merge queue, no merge strategy is required'; GitHub's queue rules set the method.
  - [x] No: `gh pr merge --auto` without a method flag; the queue's own settings choose the method _(recommended, built)_
  - [ ] Yes: keep passing --merge/--squash/--rebase (gh's help doesn't say the flag is accepted on a queued branch)
  - [ ] Other:

- [ ] **A26. Where does the request node get `delivery.queue`?** — built (task node-worktrees-and-delivery/05 · plugins/discipline/src/discipline/forge.py deliver_request / project_queue)
  run_build.py and pipelines.py belong to other tasks; a pipeline input can be added later without breaking this.
  - [x] forge.deliver_request reads it from the project settings at its worktree when not given one (project_queue) _(recommended, built)_
  - [ ] A new `queue` input on the build pipeline's deliver stage, passed in by run_build.py
  - [ ] Other:

- [ ] **A27. When a builder stalls or hits its ceiling, should the run repair it from its checkpoint or stop at once as before?** — built (task node-worktrees-and-delivery/06 · plugins/discipline/src/discipline/run_build.py Build.stalled, build_again; docs/SPEC.md §6.9 'Node worktrees and checkpoints' (#a27))
  The brief says the repair can start from the checkpoint, and its done criterion is a checkpoint written on a stall and restored by the repair. This changes the existing silent-builder outcome.
  - [x] It is treated as not finished: integrated, verified, and repaired once starting from its checkpoint (restored into the run's worktree for an in-place build) _(recommended, built)_
  - [ ] The run stops with the task still building, as before; the checkpoint is only kept
  - [ ] Other:

- [ ] **A28. When is the checkpoint written for a node that a crash or `run stop` left running, and does a resumed node start from it?** — built (task node-worktrees-and-delivery/06 · plugins/discipline/src/discipline/run_review.py checkpoint_interrupted, resumer (#a28))
  `run stop`, crash handling and the resume reset are in run.py, which this task doesn't own. A run that is never resumed keeps its worktree and that work anyway.
  - [x] Written when the run is resumed, from the files the node left, before the executor resets its folder; the resumed node still starts from its start snapshot _(recommended, built)_
  - [ ] Written by `run stop` itself, and the resumed node starts from the checkpoint
  - [ ] Other:

- [ ] **A29. What happens to a read-only node whose worktree can't be made (for example, its `worktreeSetup` fails)?** — built (task node-worktrees-and-delivery/06 · plugins/discipline/src/discipline/run_review.py Review.pinned (#a29))
  Falling back would run a reader without its own worktree exactly when something is wrong.
  - [x] It doesn't run and counts as a reader that failed (its units stay unmarked) _(recommended, built)_
  - [ ] It runs in the run's worktree, as before
  - [ ] Other:

- [ ] **A30. A delta reviewer that edits files: what happens?** — built (task node-worktrees-and-delivery/06 · plugins/discipline/src/discipline/run_review.py Review.run, the delta loop (#a30))
  `review touched` only ran before the fix, so nothing checked a delta reviewer's writes until now.
  - [x] Its edit is discarded and the delta review counts as failed (units unmarked, as for a failed delta review) _(recommended, built)_
  - [ ] Its edit is discarded and its findings are still used
  - [ ] Other:

- [ ] **A31. Where does a checkpoint's age come from, and what happens to one whose age is unknown?** — built (task node-worktrees-and-delivery/06 · plugins/discipline/src/discipline/worktrees.py checkpoint, prune_checkpoints (#a31))
  A ref to a tree has no date, and keeping is the safe side for pruning.
  - [x] From a record beside it (<git common dir>/discipline/checkpoints/<run>/<node>.json); one whose record is gone is never pruned _(recommended, built)_
  - [ ] From the ref's reflog or the run id's timestamp; one of unknown age is pruned
  - [ ] Other:

- [ ] **A32. Does a workflow or job that runs on pushes to the target but deploys nothing detect recognises count as shipping every commit?** — built (task node-worktrees-and-delivery/07 · plugins/discipline/src/discipline/delivery.py (_deploys_github, _gitlab); docs/SPEC.md §6.9 "Detect, then ask")
  Otherwise every repository whose gate runs on push (this one's check.yml included) would read as push-to-deploy.
  - [x] No: it is listed as `ci` and not counted; only workflows with an environment, a known deploy action or command, or a deploy/release/publish/ship name count _(recommended, built)_
  - [ ] Yes: any workflow that runs on pushes to the target counts
  - [ ] Other:

- [ ] **A33. When a CI system detect doesn't read (CircleCI, Jenkins, Travis, ...) is present and the files it does read only release on tags, what does it say?** — built (task node-worktrees-and-delivery/07 · plugins/discipline/src/discipline/delivery.py (detect, UNREAD); docs/SPEC.md §6.9)
  "Releases on tags" leads to `unit: run`, `via: merge`, the less safe side if the unread CI deploys on push.
  - [x] "can't tell", naming the unread file, so the skills ask the person _(recommended, built)_
  - [ ] "releases on tags", from the files it read
  - [ ] Other:

- [ ] **A34. Every commit ships, but `via: pr` can't work (no `commits.push: agent`, or no git remote): what do bootstrap and upgrade offer?** — built (task node-worktrees-and-delivery/07 · plugins/discipline/skills/bootstrap/SKILL.md batch 3 question 1c; plugins/discipline/skills/upgrade/SKILL.md step 4 "Delivery"; docs/SPEC.md §6.9)
  §Q-a 3 says `via: pr` needs `commits.push: agent`, and check refuses `via: pr` with no remote.
  - [x] Say why and let the person choose: agents push, or `unit: proposal`, `via: merge` (unfinished work still stays off the target) _(recommended, built)_
  - [ ] Write `via: pr` anyway and let `discipline check` and the run refuse it
  - [ ] Other:

- [ ] **A35. When detection is clear, do the skills write the block straight away or ask the person to confirm it?** — built (task node-worktrees-and-delivery/07 · plugins/discipline/skills/bootstrap/SKILL.md question 1c; plugins/discipline/skills/upgrade/SKILL.md step 4)
  The brief says both "ask only when it can't tell" and "write the delivery: block only with the person's answer".
  - [x] Show the block detection gives and write it once the person confirms or corrects it; the question itself is asked only when it can't tell _(recommended, built)_
  - [ ] Write the detected block without asking
  - [ ] Other:

- [ ] **A36. Where does the target come from when `--target` isn't given?** — built (task node-worktrees-and-delivery/07 · plugins/discipline/src/discipline/delivery.py resolve_target)
  This is the same order `discipline run build` uses for its target.
  - [x] `delivery.target`, else the branch checked out in the primary worktree (an unborn branch included), else the default branch, else main _(recommended, built)_
  - [ ] The remote's default branch only
  - [ ] Other:

- [ ] **A37. Task node-worktrees-and-delivery/07 could not be finished inside its paths: the build loop widened them by README.md, plugins/discipline/README.md. Does the widening stand?** — built (task node-worktrees-and-delivery/07 · README.md, plugins/discipline/README.md)
  Why: README.md: Its `discipline` command table needs a row for `discipline delivery detect` (test_plugin FeedbackLoopDocsTest.test_the_command_table_names_every_command_and_subcommand requires one for every cli.COMMANDS entry).; plugins/discipline/README.md: It must list exactly the CLI's commands, so it needs `delivery` (test_plugin TasksCoverTheirFilesDocsTest.test_the_plugin_readme_lists_exactly_the_cli_s_commands).
  - [x] Confirmed: the task needed these paths, and the widening stands _(recommended, built)_
  - [ ] It should have been a task of its own
  - [ ] Other:

- [ ] **A38. Where does the '0.9.0 section' of CHANGELOG.md go, given there is no 0.9.0 heading yet?** — built (task node-worktrees-and-delivery/08 · CHANGELOG.md, Unreleased: the introduction, the 'Delivery' entry, and the Migration item 'Delivery.')
  A release heading carries a date and must match the tag (.github/release.py), so the section that is not yet released stays 'Unreleased' until the tag.
  - [x] Inside the existing 'Unreleased' section (which the configs-in-yaml entry already says ships in 0.9.0), with a 'What to run' note in its introduction and a Migration item; the release adds the dated 0.9.0 heading _(recommended, built)_
  - [ ] Add a separate '## 0.9.0' heading now
  - [ ] Other:

- [ ] **A39. How should SPEC §6.9 gain the delivery section, given tasks 01–07 already specified each part in detail?** — built (task node-worktrees-and-delivery/08 · docs/SPEC.md §6.9 'Delivery, in one view')
  The detailed rules are cited by path and by heading from the assumptions and tests; moving them would break those references with no change in behaviour.
  - [x] Add a plain-words overview, 'Delivery, in one view' (settings, a table of the modes, pushing, node worktrees, detect then ask), before 'Run worktrees, claims and delivery', and leave the detailed rules where they are _(recommended, built)_
  - [ ] Move the phase 5 rules out into a new top-level section of their own
  - [ ] Other:

## Settled
