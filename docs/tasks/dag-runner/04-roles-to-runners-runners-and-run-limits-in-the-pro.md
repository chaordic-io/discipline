---
title: 'Roles to runners: runners and run limits in the project settings, plan-time refusal, discipline check on the mapping; discipline prompt answers'
proposal: docs/proposals/dag-runner.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/src/discipline/runners.py, plugins/discipline/src/discipline/prompt.py, plugins/discipline/src/discipline/check.py, plugins/discipline/src/discipline/config.py, plugins/discipline/tests/test_runners.py, plugins/discipline/tests/test_prompt.py, plugins/discipline/tests/test_check.py, plugins/discipline/tests/test_config.py, plugins/discipline/src/discipline/cli.py, README.md] # the paths this task changes; nobody else edits them meanwhile
depends-on: [dag-runner/03]  # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [5, 6.6, 6.8]          # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_runners.py, plugins/discipline/tests/test_prompt.py, plugins/discipline/tests/test_check.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
started: '2026-12-31T01:59:59.336Z'
base: adcacd199a0d44fe83ff5b2b5a9e478758e128c9
built: '2026-12-31T02:32:35.185Z'
built-tree: 4a5478a4c98c757217b653be0fc668196c661140
units: [cli, gate, method, records, review-loop]
blocked-by:
widened: [plugins/discipline/src/discipline/cli.py, README.md] # the paths the build loop added to `owns` (`discipline build widen`): once per task
---

## Brief

Build step 4 of docs/proposals/dag-runner.md (§3.3 "Mapping", "The answers role", and the "Liveness"
limits as settings): which runner and model each role uses, checked before a run starts; and a prompt
command for the one role that has none.

- **Settings** (`config.py`'s `PROJECT` schema; the project settings file `.claude/review/project.yaml`
  or the older `.json`, docs/SPEC.md §5): `runners: {default: {runner, model?, billing?}, roles: {<role>:
  {runner, model?, effort?}}}`, and `run: {idle, ceilingFactor, ceilingFallback}` (minutes, a factor,
  minutes; defaults task 02's). Role names are `prompt.ROLES` plus `answers`; runner names come from task
  02's registry; `billing` is one of `api`, `subscription`, `unknown`. Unknown keys and values are reported
  as the schema reports other settings. With no `runners:` every role runs on `claude-code` with its
  default model.
- **`runners.py`:** resolve a role to `(runner, model, effort)`; **plan-time refusal**: a role whose
  runner lacks a capability the role needs (schema enforcement for every role, read-only tools for the
  read-only roles) is refused with one line naming the role, the runner and the capability, before any
  node starts. `fake` stays refused outside tests (task 02).
- **`discipline check`** (`check.py`): a mapping naming an unknown runner or role, and a role its runner
  can't meet, are problems.
- **`discipline prompt answers`** (`prompt.py`): a new role whose prompt is built from `discipline doc
  answers` (the guide the build loop's answers step follows today), with what the workflow's answers step
  is given (read `workflows/build-loop.js`), so every agent node's prompt comes from one command. `--json`
  as for the other roles. Add it to docs/SPEC.md §6.6's list of roles.

All paths under `src/`, `tests/` and `skills/` are in `plugins/discipline/`. Standard library only, Python
3.10+, no third-party test libraries. Read the proposal's §3 in full before starting; the decision
docs/decisions/2026-12-31-runs-get-their-own-worktrees-in-phase-2-and-the-runner-needs.md and the boundary
in docs/SPEC.md §6.8 (discipline calls no model API and runs no tool loop) hold for every task of this
proposal. Spec: describe what this task builds in docs/SPEC.md §6.9 "The DAG runner" (create the section
after §6.8 if it is not there yet, one sub-heading per piece, marked as phase 2 in progress); task 12 makes
the section whole. The JS workflows stay the default: change nothing in `workflows/`.

Done: the tests below pass and the fast gate is green.

## Tests

- `tests/test_runners.py` (acceptance): resolution (the default, a role override, a model override); the
  plan-time refusal of a read-only role on a runner without read-only tools, and of a runner without
  schema enforcement (a test runner class declaring fewer capabilities).
- `tests/test_prompt.py` (acceptance): `discipline prompt answers` prints the answers guide with its
  inputs; `--json` gives `{role, prompt, hash}`; `answers` is in the unknown-role message's list.
- `tests/test_check.py` (acceptance): an unknown runner, an unknown role and an unmeetable role are each
  reported; a valid mapping and no mapping pass.
- `tests/test_config.py`: the new keys load from YAML and JSON settings; a wrong type is reported.

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->

- `prompt.ROLES` stays the workflows' nine roles (test_plugin pins the phase 1 CHANGELOG to it);
  `prompt.ALL_ROLES` adds `answers`, and is the runner's role list and the unknown-role message's.
- `runners:` also takes `<runner>: {billing}`, the key task 03's adapter reads; a runner's own billing
  wins over `default.billing` (assumption).
- A role entry without a model takes the default's only on the default's runner (assumption).
- The fake runner declares every capability (assumption); the refusal tests use weaker test runners.
- Decision: docs/decisions/2026-12-31-the-role-mapping-s-names-and-capabilities-are-checked-by-run.md.
- Blocked on two files outside the task's paths (`discipline prompt answers` must be named in
  `discipline --help`, `plugins/discipline/src/discipline/cli.py`, and in README.md's command table).

- Paths widened by the build loop: plugins/discipline/src/discipline/cli.py, README.md (cli.py: the help's prompt role list must name answers; README.md: the command table must name the answers role); listed as docs/assumptions/dag-runner.md#a31; dag-runner/09, dag-runner/12 ordered after it.
