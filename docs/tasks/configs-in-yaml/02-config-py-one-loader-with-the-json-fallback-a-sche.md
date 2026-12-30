---
title: 'config.py: one loader with the JSON fallback, a schema per file, every reader switched to it'
proposal: docs/proposals/configs-in-yaml.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/src/discipline/config.py, plugins/discipline/tests/test_config.py, plugins/discipline/src/discipline/review.py, plugins/discipline/src/discipline/build.py, plugins/discipline/src/discipline/lenses.py, plugins/discipline/src/discipline/check.py, plugins/discipline/src/discipline/init.py, plugins/discipline/src/discipline/signals.py, plugins/discipline/src/discipline/tasks.py, plugins/discipline/src/discipline/gate.py, plugins/discipline/src/discipline/decisions.py, plugins/discipline/src/discipline/spec_rules.py, plugins/discipline/src/discipline/ai_evals.py, plugins/discipline/src/discipline/work.py, plugins/discipline/hooks/session_hooks.py, plugins/discipline/tests/test_review.py, plugins/discipline/tests/test_build.py, plugins/discipline/tests/test_check.py, plugins/discipline/tests/test_lenses.py, plugins/discipline/tests/test_checks_from_base.py, plugins/discipline/tests/test_signals.py, plugins/discipline/tests/test_tasks.py, plugins/discipline/tests/test_guard.py] # the paths this task changes; nobody else edits them meanwhile
depends-on: [configs-in-yaml/01, harness-independence/06] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
alone: yes                   # yes: committed in a batch of its own (migrations, shared configuration, the gate)
spec: [5, 6.3, 6.7]          # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_config.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
started: '2026-12-30T16:03:23.272Z'
base: 5b3110e5f27f2c402cf9998e3ef34509f0afca1c
built: '2026-12-30T16:40:01.120Z'
built-tree: e531d726b18bf8ac2d7ec2886db50ee826c70809
units: [cli, feedback, gate, records, review-loop]
blocked-by:
---

## Brief

Build step 2 of docs/proposals/configs-in-yaml.md (§3.3 Schemas, §3.5 Loading, §3.6 What reads the
configs; answers Q1 (a), Q4 (a)): one loader for the three configs people edit, and every reader of
them switched to it (E2: one place for the name, the format and the old-format fallback). Writing YAML
into an existing file is task 03; `config migrate` is task 04; the templates are task 05.

**`plugins/discipline/src/discipline/config.py`:**
- A table of the configs by name: `profile` -> `.agents/profile`, `project` -> `.claude/review/project`,
  `units` -> `.claude/review/units` (relative to the repository root, `review.ROOT`). Leave room for
  project-owned-lenses' `.agents/lenses` and harness-independence's pipelines, but add no entry for them.
- `load(name, root=None, default=MISSING)`: reads `<path>.yaml` with `yamlconf.loads` (task 01); when
  it is missing, `<path>.json` with `json.loads`; when both exist, a `ConfigError` ("two sources of
  truth: `<a>` and `<b>`; keep one (`discipline config migrate` keeps the YAML)"); when neither,
  `default` if given, else `ConfigError`. Then checks the value against the file's schema. `path(name)`
  returns the file in use (YAML, else JSON, else the YAML path a new file would get), so messages name
  the file the person actually has.
- `load_at(tree, name)`: the same at a git tree (`git cat-file` as `review.json_at` does today): YAML at
  that tree, else JSON there. This is what the "checks come from before the change" rules use (SPEC §6.3):
  a base tree from before a project migrated has `units.json` while the working tree has `units.yaml`,
  and the two must compare by value, so a migration alone makes no unit stale and no check change.
- `old_format(root)`: the configs still read from JSON, for the `discipline check` warning
  "`.agents/profile.json` is the old format: run `discipline config migrate`" (a warning, not a problem:
  JSON is read until 1.0, Q4 (a)).
- **Schemas** (§3.3), one small schema per file in code (keys, types, required keys, allowed values,
  nested shapes), checked on load and by `discipline check`. Unknown keys starting with `_` are comments
  in old JSON files and are allowed. A wrong type is a `ConfigError` naming the file, the line (when the
  value came from YAML, from task 01's `yamlconf.loads_with_lines`; if that API is missing or not enough,
  stop and report it, as `yamlconf.py` is outside this task's paths), the key, what was expected and
  what to write, e.g. "`plugin` must be a string: write `'0.10'`". Values are never coerced (a bare
  `0.10` where a string is wanted is that error). Move the checks that exist today into the schemas
  rather than duplicating them: `build.py` `policy_problems`' type checks of `commits.*` (around
  line 990), `gate.py`'s `affectedGate` type check, the profile checks `lenses.py`/`check.py` do (the
  template placeholders stay a check.py warning; types move), and every setting the code reads today
  (`gate`, `affectedGate`, `smoke`, `build.*`, `commits.*`, `retro.reworkDays`, `retro.escapedDays`
  from task harness-independence/06, the units' `roots`, `globalExclude`, `units[].id/include/exclude/
  lenses/context/human`, the handover budgets, the profile's kinds, languages, interfaces, overrides,
  customLenses, decisionsElsewhere, aiEvals, discipline). Read each module for its keys; a key the code
  reads that the schema doesn't know is a bug in this task. A setting whose current reader already
  falls back on a malformed value (e.g. `retro.reworkDays`) keeps falling back, so existing projects
  don't start failing: the schema reports it as a `discipline check` warning there, not a load error
  (record this as an assumption if you judge otherwise).

**Readers switched** to `config.load` / `config.load_at` / `config.path` (no module keeps its own
`json.loads` of these files or its own path constant): `review.py` (`UNITS` at import becomes lazy, e.g.
a function or a cached accessor, so a broken file is reported by the command, not by an import
traceback; `UNITS_FILE`, `PROJECT_FILE`, `UNITS_REL`, `PROJECT_REL`, `PROFILE_REL`, `json_at` and
`config_at` for configs, `project_settings`, `checks_changed`), `build.py`, `tasks.py` (`project()`, and
`UNITS_REL` in the units-change rule of SPEC §6.1 "New files and units.json": it must accept the change
in whichever of `units.yaml`/`units.json` the project has, comparing loaded values, and a task's paths
check must treat the YAML and JSON names alike), `lenses.py` (`PROFILE`, `load_profile`,
`project_profile`, `UNITS_FILE`; the writes stay as they are until task 03), `check.py`, `init.py`
(reading only), `signals.py`, `gate.py`, `decisions.py`, `spec_rules.py`, `ai_evals.py`, `work.py`, and
`hooks/session_hooks.py`, which only tests that `profile.yaml` or `profile.json` exists (no parsing:
the hook stays fast and quiet, CLAUDE.md "Quiet, safe hooks"). Update these modules' docstrings and help
texts that name the files to say `.yaml` (with "or the older .json" where it helps), so the help claims
what the code reads (E10).

Rests on: docs/SPEC.md §6.3 (the checks come from before the change), §6.7 (the lens registry and the
profile), §6.1 (New files and units.json), §5 (this task adds the loader rule: YAML first, JSON until
1.0 with a warning, both present an error); decisions in force for the area (`discipline decisions list
--area method`). Depends on configs-in-yaml/01 (the parser) and harness-independence/06 (it adds
`retro.escapedDays` to `signals.py`, which this task also switches).

Done: every existing test passes unchanged in meaning (fixtures that write `units.json` etc. keep
working through the fallback; add YAML variants rather than rewriting them), `make check` passes, and
the tests below exist.

## Tests

`plugins/discipline/tests/test_config.py` (acceptance), with real git repositories in temporary folders
(`tests/test_team.py` `Repo`, E5), never this repository:
- YAML read; JSON fallback when YAML is missing; both present is a `ConfigError` naming both; neither
  gives the default.
- `old_format` and the `discipline check` warning for a JSON config; no warning for YAML.
- Schema errors name the file, line, key and fix (a bare `0.10` for a string key; a list where a mapping
  is wanted; an unknown `commits.by` value); `_comment` keys in JSON allowed.
- `load_at`: a base tree with `units.json` and a working tree with the same value as `units.yaml` gives
  no changed checks (`review.checks_changed` or its equivalent) and no stale unit from that alone;
  a real change in the YAML does.
- Errors are reported by the command, not at import: importing `discipline.review` in a repo with a
  broken `units.yaml` succeeds, and `discipline check` reports the error with its line.
- The units-change rule (SPEC §6.1) with `units.yaml`: an added path accepted, a changed lens refused.
- The session hook acts when only `profile.yaml` exists (in `test_guard.py` or wherever the hook is
  tested today).

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->

- `plugins/discipline/src/discipline/config.py`: the table, `load`, `load_at`, `load_file`, `path`/`rel`,
  `exists`, `alike`, `old_format`, the three schemas and `report` for `discipline check`. Decision:
  docs/decisions/2026-12-30-config-schema-issues-have-three-levels-load-error-check-prob.md.
- Readers switched: review.py (`units_config()`, `review.UNITS` read on first use, `value_at`,
  `config_at(tree, name)`), tasks.py (`project()`, the units-change rule by value, `owned` treating a
  config's two names alike), build.py, lenses.py, check.py, gate.py, signals.py, decisions.py,
  spec_rules.py, ai_evals.py, work.py (the hook's file test), init.py (keeps an existing YAML config).
- Assumptions (listed by the build loop): today's check problems stay check problems, not load errors;
  unknown keys are warnings; `discipline lenses` refuses to rewrite a YAML file until the in-place edits
  (step 3); the fix text ("write ...") is given for YAML sources only, so JSON messages stay as they were.
