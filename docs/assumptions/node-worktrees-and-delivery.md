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

## Settled
