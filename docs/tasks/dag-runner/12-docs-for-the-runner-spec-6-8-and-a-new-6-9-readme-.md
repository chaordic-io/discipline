---
title: 'Docs for the runner: SPEC 6.8 and a new 6.9, README commands and permissions in plain words, CHANGELOG with migration, the working skill, STATUS'
proposal: docs/proposals/dag-runner.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [docs/SPEC.md, README.md, CHANGELOG.md, plugins/discipline/README.md, plugins/discipline/skills/working/, .agents/STATUS.md, plugins/discipline/tests/test_plugin.py, plugins/discipline/src/discipline/cli.py, plugins/discipline/src/discipline/pipelines.py] # the paths this task changes; nobody else edits them meanwhile
depends-on: [dag-runner/10, dag-runner/11, dag-runner/04, dag-runner/05, dag-runner/09] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [6.8]                  # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_plugin.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
started: '2026-12-31T09:15:37.020Z'
base: a4a2ac9030e53c0cbe13429c2c38fff2954c5126
built: '2026-12-31T09:37:23.692Z'
built-tree: 24bf0231e8f56080fbb3e6c9abb353086b939873
units: [cli, feedback, gate, method, records, review-loop]
blocked-by:
widened: [plugins/discipline/src/discipline/cli.py, plugins/discipline/src/discipline/pipelines.py] # the paths the build loop added to `owns` (`discipline build widen`): once per task
---

## Brief

Build step 12 of docs/proposals/dag-runner.md (§3.5 "Interactive sessions", §3.3 "Permissions", §3.9;
CLAUDE.md "Claims match the code", "Prompts are code (E10)", "Users' repositories are someone else's"):
the docs, once tasks 01 to 11 are in (it depends on 10 and 11, and through them on all).

- **docs/SPEC.md:** §6.8's "Where things stand" says phase 2 is built (the runner, the Claude Code
  adapter, run worktrees and delivery by merge, pipeline files, `run status`) and that the JS workflows
  stay the default until phase 3's benchmark (harness-independence §Q-a 3); §6.9 "The DAG runner", which
  tasks 01 to 11 began, becomes one coherent section: the commands, the graph, runners and roles,
  permissions, worktrees and delivery, pipeline files, progress and ETA, evidence. Link the decision
  docs/decisions/2026-12-31-runs-get-their-own-worktrees-in-phase-2-and-the-runner-needs.md, and add it to
  the proposal's `decisions:` list.
- **README.md** (and `plugins/discipline/README.md` where it lists commands): the `discipline run` and
  `discipline pipelines` commands; permissions in plain words: agents run with their harness's full
  permissions, discipline doesn't detect or require a sandbox, and on a machine with no sandbox an agent can
  do whatever the user running it can; the loops in a session stay on the workflows.
- **CHANGELOG.md**, Unreleased: the new commands and files, and the migration (the `.gitignore` lines,
  `discipline pipelines init`, the gate cache's new place with the old file read for one release), which
  `/discipline:upgrade` applies (task 11's step).
- **The working skill** (`skills/working/`): `discipline run` as the way to run the loops outside Claude
  Code or several at once, and `discipline run status` to follow them. Claim nothing that isn't built.
- **.agents/STATUS.md:** phase 2 built; next, the live run below, then phase 3.
- **Claim tests** in `tests/test_plugin.py`: every `discipline run ...` and `discipline pipelines ...` the
  README, `plugins/discipline/README.md` and the working skill name exists in the CLI.

The phase's live run (proposal §5, §Q-a 5: one `discipline run build --budget usd=3` on this repository,
or `run review` of one unit when no task is ready) comes after this task is committed and the full gate
passes; it is not part of this task, and the session that runs it reports its result, time and cost.

All paths under `src/`, `tests/` and `skills/` are in `plugins/discipline/`. Change nothing in
`workflows/`.

Done: the tests below pass and the full gate is green.

## Tests

- `tests/test_plugin.py` (acceptance): every `discipline run` and `discipline pipelines` subcommand that
  the README, `plugins/discipline/README.md` and the working skill name exists in the CLI's help; the README
  states the permissions sentence; §6.8 of the spec links the decision.

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->

- The claim tests' `cli_subcommands` now reads a metavar list (`build|review|...`), as `discipline run`
  gives its subcommands; before, no `discipline run ...` span had its subcommand or flags checked. That
  exposed `discipline --help` (cli.py) leaving out `run status` and calling phase 2 "in progress" (also
  `discipline pipelines --help`, pipelines.py): both files are outside this task's paths (needsPaths).
- The proposal's `decisions:` lists every decision tasks 01 to 11 recorded, not only the one the brief named.

- Paths widened by the build loop: plugins/discipline/src/discipline/cli.py, plugins/discipline/src/discipline/pipelines.py (plugins/discipline/src/discipline/cli.py: Its docstring (the text `discipline --help` prints) leaves out `discipline run status` and calls the runner and the pipeline files "phase 2, in progress". CliTest.test_the_help_names_every_subcommand and DagRunnerDocsTest.test_the_help_texts_no_longer_call_phase_2_in_progress fail until the help names `run status [RUN] [--watch] [--json]` and drops "in progress".; plugins/discipline/src/discipline/pipelines.py: Its module docstring, printed by `discipline pipelines --help`, says "what the DAG runner is to execute (phase 2, in progress)". Phase 2 is built (SPEC §6.8), and DagRunnerDocsTest.test_the_help_texts_no_longer_call_phase_2_in_progress fails until it is reworded.); listed as docs/assumptions/dag-runner.md#a89.
