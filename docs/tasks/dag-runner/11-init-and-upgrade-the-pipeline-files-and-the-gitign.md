---
title: 'init and upgrade: the pipeline files and the .gitignore lines for .discipline/runs/ and .discipline/worktrees/, the upgrade skill''s step; this repository''s own pipeline files'
proposal: docs/proposals/dag-runner.md
status: ready                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/src/discipline/init.py, plugins/discipline/tests/test_init.py, plugins/discipline/tests/test_plugin.py, plugins/discipline/skills/bootstrap/, plugins/discipline/skills/upgrade/, .gitignore, .discipline/pipelines/] # the paths this task changes; nobody else edits them meanwhile
depends-on: [dag-runner/05, dag-runner/06] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [5, 6.8]               # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_init.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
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
