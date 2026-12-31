---
title: 'Pipeline files: the default build.yaml and review.yaml, loading, the fixed rules, discipline pipelines show, init and diff, discipline check on them'
proposal: docs/proposals/dag-runner.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/src/discipline/pipelines.py, plugins/discipline/src/discipline/pipelines/, plugins/discipline/tests/test_pipelines.py, plugins/discipline/src/discipline/check.py, plugins/discipline/src/discipline/cli.py, plugins/discipline/tests/test_check.py, README.md, plugins/discipline/README.md] # the paths this task changes; nobody else edits them meanwhile
depends-on: [dag-runner/01, dag-runner/04] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [5, 6.8]               # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_pipelines.py, plugins/discipline/tests/test_check.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
started: '2026-12-31T03:04:06.088Z'
base: c1a2ac0b134de4f336aaaebae761462e24456ebe
built: '2026-12-31T03:31:43.881Z'
built-tree: 146413ebe4c4a899393ed20129adb2d10a6c91e8
units: [cli, gate, method, records]
blocked-by:
widened: [README.md, plugins/discipline/README.md] # the paths the build loop added to `owns` (`discipline build widen`): once per task
---

## Brief

Build step 5 of docs/proposals/dag-runner.md (§3.7 "Pipeline files"; §3.4 for what the stages do): the
pipelines a run executes, as files anyone can read.

- **The defaults:** `src/discipline/pipelines/build.yaml` and `review.yaml` (package data: the wheel takes
  everything under `src/discipline/`; check `pyproject.toml` and say so), YAML read with the plugin's
  subset (`yamlconf`, docs/proposals/configs-in-yaml.md), comments explaining each stage. Each has
  `version: 1`, then `stages`, a list, each with `kind` from a fixed set (build: `answers, slice, pending,
  plan, build, verify, repair, review, commit, batch-repair, deliver, push, record`; review: `plan, review,
  verify, second-verify, touched, fix, delta, record`), its `role` where an agent does it, `concurrency`,
  `idle` and bounds (`repairs: 1`, `maxDelta: 2`), in §3.4's order.
- **`src/discipline/pipelines.py`:** load `.discipline/pipelines/<name>.yaml`, or the default when it is
  missing (saying so); the pipeline's hash (canonical JSON, for the run's evidence line). **The fixed
  rules**, each refused with one line: an unknown version or stage kind; `commit` before `verify` or before
  `review`; no `verify` (the full gate) before a commit; a writing role (builder, repairer, batch-repairer,
  fixer, slicer, answers) marked read-only, or a read-only role given write; anything that would build an
  unaccepted proposal; a role not mapped to a runner (task 04's resolution). A file may drop the optional
  stages (`answers`; `push`, which runs only when `commits.push` is `agent`), reorder independent stages
  and tune the numbers.
- **`discipline pipelines show [build|review]`** prints the pipeline in effect and where it came from;
  **`init`** writes the defaults into `.discipline/pipelines/`, filled from the project's settings
  (`build.batch`, `build.concurrency`, the review limits), never overwriting a file that exists (it says it
  kept it); **`diff --default`** prints a unified diff of the project's copy against the current default.
  Wire `pipelines` into `cli.py` and its help text.
- **`discipline check`** (`check.py`) runs the fixed rules on the project's pipeline files when they
  exist.

All paths under `src/`, `tests/` and `skills/` are in `plugins/discipline/`. Standard library only, Python
3.10+, no third-party test libraries. Read the proposal's §3 in full before starting; the decision
docs/decisions/2026-12-31-runs-get-their-own-worktrees-in-phase-2-and-the-runner-needs.md and the boundary
in docs/SPEC.md §6.8 (discipline calls no model API and runs no tool loop) hold for every task of this
proposal. Spec: describe what this task builds in docs/SPEC.md §6.9 "The DAG runner" (create the section
after §6.8 if it is not there yet, one sub-heading per piece, marked as phase 2 in progress); task 12 makes
the section whole. The JS workflows stay the default: change nothing in `workflows/`.

Done: the tests below pass and the fast gate is green.

## Tests

- `tests/test_pipelines.py` (acceptance): the defaults load and pass the fixed rules; **round trip**: `init`
  then load equals the defaults filled from the settings; every fixed rule refused by a crafted file;
  dropping `answers` allowed, dropping `verify` refused; `init` keeps an existing file; `diff --default` on
  an unchanged and on a tuned copy; `show` names the source; tricky inputs (comments, an unknown key, a
  wrong type, an empty `stages`).
- `tests/test_check.py` (acceptance): `discipline check` reports a pipeline that breaks a fixed rule and
  passes the defaults.

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->

- Paths widened by the build loop: README.md, plugins/discipline/README.md (README.md: The README's command table must have a `discipline pipelines` row naming show, init and diff (tests/test_plugin.py test_the_command_table_names_every_command_and_subcommand), now that cli.py registers the command as the brief asks.; plugins/discipline/README.md: Its command list after '`discipline help` lists the commands:' must name exactly cli.COMMANDS (tests/test_plugin.py test_the_plugin_readme_lists_exactly_the_cli_s_commands), and `pipelines` is now one of them.); listed as docs/assumptions/dag-runner.md#a40; dag-runner/12 ordered after it.

- `plugins/discipline/src/discipline/pipelines.py` added to review unit records as `plugins/discipline/src/discipline/pipelines.py` (15 of 32 covered files in plugins/discipline/src/discipline/ are in records; by `discipline tasks built`)
- `plugins/discipline/src/discipline/pipelines/build.yaml` added to review unit records as `plugins/discipline/src/discipline/pipelines/**` (15 of 32 covered files in plugins/discipline/src/discipline/ are in records; by `discipline tasks built`)
- `plugins/discipline/src/discipline/pipelines/review.yaml` added to review unit records as `plugins/discipline/src/discipline/pipelines/**` (15 of 32 covered files in plugins/discipline/src/discipline/ are in records; by `discipline tasks built`)
- `plugins/discipline/tests/test_pipelines.py` added to review unit records as `plugins/discipline/tests/test_pipelines.py` (14 of 28 covered files in plugins/discipline/tests/ are in records; by `discipline tasks built`)
