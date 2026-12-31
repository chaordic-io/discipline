---
title: 'init and upgrade: the pipeline files and the .gitignore lines for .discipline/runs/ and .discipline/worktrees/, the upgrade skill''s step; this repository''s own pipeline files'
proposal: docs/proposals/dag-runner.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/src/discipline/init.py, plugins/discipline/tests/test_init.py, plugins/discipline/tests/test_plugin.py, plugins/discipline/skills/bootstrap/, plugins/discipline/skills/upgrade/, .gitignore, .discipline/pipelines/, plugins/discipline/tests/test_runs.py, plugins/discipline/tests/test_run_build.py] # the paths this task changes; nobody else edits them meanwhile
depends-on: [dag-runner/05, dag-runner/06] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [5, 6.8]               # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_init.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
started: '2026-12-31T08:11:08.243Z'
base: 28b2d2b02e614113b6db1e81040e7e00d3399167
built: '2026-12-31T08:36:03.838Z'
built-tree: 2f46dbe6329e751748858b231f6cb33981188680
units: [cli, method, records]
blocked-by:
widened: [plugins/discipline/tests/test_runs.py, plugins/discipline/tests/test_run_build.py] # the paths the build loop added to `owns` (`discipline build widen`): once per task
---

## Brief

Build step 11 of docs/proposals/dag-runner.md (§3.7 "Generated", §3.6; CLAUDE.md "Users' repositories are
someone else's"): users' repositories get what the runner needs, and so does this one. It depends on task
06 because both touch `skills/bootstrap/` (task 06 its `reference/review-loop.md`).

- **`discipline init`** (`init.py`): runs the pipelines' `init` (task 05; never overwrites an existing
  pipeline file) and adds `.discipline/runs/` and `.discipline/worktrees/` to `.gitignore` under a new
  heading, adding only missing lines on a second run, as `GITIGNORE` does today. The pipeline files are
  committed, not ignored.
- **The upgrade skill** (`skills/upgrade/`): a step for an existing repository: run `discipline pipelines
  init` and add the two ignore lines; the gate cache's move (task 06) needs nothing (the old file is read
  until the new one exists, then may be deleted; say so). Keep `skills/bootstrap/` consistent where its
  pages describe init's output.
- **This repository:** add the two lines to `/.gitignore`, and generate `.discipline/pipelines/build.yaml`
  and `review.yaml` with `discipline pipelines init` from this checkout (they take `build.batch` 3 and the
  review settings from `.claude/review/project.yaml`); `discipline check` passes on them. New files are
  added to review units by `tasks built`.
- Test init's new behaviour in `tests/test_init.py` (new); change the existing init assertions in
  `tests/test_plugin.py` that pin the exact `.gitignore` text only as far as the new lines require, citing
  the proposal's §3.6 and §3.7 in the test.

All paths under `src/`, `tests/` and `skills/` are in `plugins/discipline/`. Standard library only, Python
3.10+, no third-party test libraries. Read the proposal's §3 in full before starting; the decision
docs/decisions/2026-12-31-runs-get-their-own-worktrees-in-phase-2-and-the-runner-needs.md and the boundary
in docs/SPEC.md §6.8 hold for every task of this proposal. Spec: describe what init now writes in
docs/SPEC.md §6.9 "The DAG runner" (and §5 if it lists init's files); task 12 makes §6.9 whole. Change
nothing in `workflows/`.

Done: the tests below pass and the fast gate is green.

## Tests

- `tests/test_init.py` (acceptance), in temporary repositories: init writes both pipeline files and the
  ignore lines; a second init adds nothing and keeps an edited pipeline file; an existing `.gitignore`
  keeps every line a person wrote.
- `tests/test_plugin.py`: the init assertions on `.gitignore` include the new lines.

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->

- Paths widened by the build loop: plugins/discipline/tests/test_runs.py, plugins/discipline/tests/test_run_build.py (plugins/discipline/tests/test_runs.py: test_a_linked_worktree_writes_to_the_primary_worktree should assert that `linked/.discipline/runs` is absent, not `linked/.discipline`: init now commits the pipeline files in .discipline/pipelines/ (docs/SPEC.md §6.9, proposal §3.7).; plugins/discipline/tests/test_run_build.py: RunRepo changes the settings after init, so it should rewrite the pipeline files from those settings (delete .discipline/pipelines/ and run pipelines.init, or remove them so the defaults filled from the settings apply). Otherwise the parallel test's build.concurrency 2 is ignored. The delivery-conflict test's mocked deliver should move main only on its first call: now that .discipline/runs/ is ignored, the second commit has nothing in it.); listed as docs/assumptions/dag-runner.md#a84; dag-runner/13 ordered after it.
