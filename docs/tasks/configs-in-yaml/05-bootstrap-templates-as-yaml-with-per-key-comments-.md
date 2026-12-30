---
title: 'Bootstrap templates as YAML with per-key comments; the plugin''s lens catalogue as YAML'
proposal: docs/proposals/configs-in-yaml.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/skills/bootstrap/templates/agents-folder/profile.json, plugins/discipline/skills/bootstrap/templates/agents-folder/profile.yaml, plugins/discipline/skills/bootstrap/templates/claude/review/, plugins/discipline/src/discipline/lenses.json, plugins/discipline/src/discipline/lenses.yaml, plugins/discipline/src/discipline/lenses.py, plugins/discipline/src/discipline/init.py, plugins/discipline/src/discipline/check.py, plugins/discipline/tests/test_lenses.py, plugins/discipline/tests/test_plugin.py, plugins/discipline/tests/test_check.py, plugins/discipline/tests/test_checks_from_base.py, plugins/discipline/tests/test_tasks.py, plugins/discipline/tests/test_team.py, plugins/discipline/tests/test_signals.py, plugins/discipline/tests/test_config.py, plugins/discipline/skills/bootstrap/templates/agents-folder/README.md, README.md, CHANGELOG.md, plugins/discipline/README.md, plugins/discipline/skills/bootstrap/reference/setup.md, .claude/review/units.json] # the paths this task changes; nobody else edits them meanwhile
depends-on: [configs-in-yaml/03, configs-in-yaml/07] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [5, 6.7]               # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_plugin.py, plugins/discipline/tests/test_lenses.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
started: '2026-12-30T18:09:54.227Z'
base: 56ad1b49a63c97d3c785d94b643d863fec426ddb
built: '2026-12-30T19:37:22.189Z'
built-tree: 50bbbc423103c3df4525bb2ebd637b37169517de
units: [cli, feedback, gate, method, records, review-loop]
blocked-by:
---

## Brief

Build step 5 of docs/proposals/configs-in-yaml.md (§3.1 the table, §3.4 "A new file"; answer Q1 (a)):
what `init` copies into a new project becomes YAML, and the plugin's lens catalogue too.

**Templates** (`skills/bootstrap/templates/`): replace `agents-folder/profile.json` with
`agents-folder/profile.yaml`, and `claude/review/project.json` and `units.json` with `project.yaml` and
`units.yaml`. Each loads (`config`'s schemas, task 02) to the same value as the JSON template it replaces
minus its `_comment` keys, and explains its settings with a comment before each key: what it does, the
allowed values, the default (take the text from today's `_comment` keys, `docs/SPEC.md` and the README;
never claim a setting the code doesn't read, E10). Keep the `discipline:` version key first in the
profile (task 03's stamp replaces it in place). The `ADAPT` placeholders that `check.py` uses to warn
"still the template" keep working: adjust `check.py`'s template detection (and `lenses.is_filled` if it
compares to the template) for the YAML profile.

**`init`** (`init.py`): it copies the YAML templates. In a project that still has the old JSON config
(`.agents/profile.json` etc.), it must not add the YAML file beside it (that would be task 02's "two
sources of truth" error): report it as kept, with the hint to run `config migrate`. The version stamp
goes into `profile.yaml` (task 03's `set`), and an older project's JSON profile is not stamped or
converted by init.

**The lens catalogue:** `src/discipline/lenses.json` becomes `src/discipline/lenses.yaml` (it travels
inside the wheel as package data, as the JSON did: check `pyproject.toml` needs no change, and say so),
read by `lenses.py` (`REGISTRY_FILE`, `parse_registry`) with `yamlconf.loads`, loading to the same
value; comments may explain the rule operators. It is the plugin's own file, so there is no JSON
fallback. Update the places that name `lenses.json`: the README's "The rules are data" paragraph (and
its line near "tests, and a row in the tables above"), `plugins/discipline/README.md`, the CHANGELOG's
Unreleased lens-registry entry, `skills/bootstrap/reference/setup.md`, docs/SPEC.md §6.7 and §6.8, and
the claim tests in `test_plugin.py` that pin them (`test_the_readme_lens_table_and_rules_are_the_registry_s`,
`test_the_spec_ties_phase_1_together_and_links_its_decision`): they change because this proposal renames
the file (cite docs/proposals/configs-in-yaml.md §3.1 in the test). The README's profile `overrides`
example stays JSON-or-YAML as task 06 decides; leave it unless the test forces it.

Rests on: proposal §3.1, §3.4, Q1 (a); docs/SPEC.md §6.7 (the registry); CLAUDE.md "Users' repositories
are someone else's" (init never overwrites, never adds a second source). Depends on configs-in-yaml/03.

Done: the tests below pass, `make check` passes.

## Tests

- `plugins/discipline/tests/test_plugin.py` (acceptance): init in a temporary repository writes the three
  YAML configs, the profile stamped with the version and its comments kept, and `discipline check` passes
  with only the template warning (the existing test, now on YAML); init in a repository with the JSON
  configs adds no YAML file beside them and says so; every template config loads through its schema;
  every top-level key of each template has a comment before it.
- `plugins/discipline/tests/test_lenses.py` (acceptance): the registry loads from `lenses.yaml` and
  equals the value the old `lenses.json` had (pin it: compare against a value built in the test or a
  fixture, so the conversion can't drift); the existing registry tests pass on it.
- `plugins/discipline/tests/test_check.py`: the "still the template" warning on the YAML template profile.

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->
