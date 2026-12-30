---
title: 'Test helpers read and write the configs by name, whatever format init wrote'
proposal: docs/proposals/configs-in-yaml.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/tests/test_team.py, plugins/discipline/tests/test_tasks.py, plugins/discipline/tests/test_build.py, plugins/discipline/tests/test_build_loop.py, plugins/discipline/tests/test_checks_from_base.py, plugins/discipline/tests/test_gate_cache.py, plugins/discipline/tests/test_guard.py, plugins/discipline/tests/test_overlays.py, plugins/discipline/tests/test_prompt.py, plugins/discipline/tests/test_review.py, plugins/discipline/tests/test_review_context.py, plugins/discipline/tests/test_signals.py] # the paths this task changes; nobody else edits them meanwhile
depends-on: [configs-in-yaml/02] # task ids (<proposal>/<NN>) that must be done first
exclusive: yes               # yes: runs alone (renames across the code, dependency upgrades)
spec: [6.3]                  # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_team.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
started: '2026-12-30T17:58:11.460Z'
base: 8de69eb67008a14dd571b86dceaa15e08a513ea2
built: '2026-12-30T18:09:00.455Z'
built-tree: 2fa495a7c6b75390b2c41f886133925524d8e069
units: [feedback, records, review-loop]
blocked-by:
---

## Brief

Prepares task configs-in-yaml/05, which makes `discipline init` write the bootstrap configs as YAML
(docs/proposals/configs-in-yaml.md §3.1, §3.5). Today the test helpers assume JSON: `Repo` in
tests/test_team.py runs `json.loads` on `.agents/profile.json` and `.claude/review/units.json` right after
`init.install`, `TaskRepo` in tests/test_tasks.py does the same, and the modules this task owns read or
write `.agents/profile.json` and `.claude/review/{units,project}.json` in init'd repositories. Once init
writes YAML, those reads fail, or a JSON file written beside init's YAML one trips `config.load`'s
"two sources of truth" error (§3.5).

Build: one helper in tests/test_team.py (beside `Repo`) to read a config by name and one to write it,
going through `config` (task 02: `config.load`, the path it resolved) and `yamlconf`'s writer
(task 01), so a test works whichever format init produced and never leaves both files. Switch every
read and write of those three configs in the owned test modules to the helpers. No test's expected
value changes; tests that pin the JSON format on purpose (the JSON fallback, migration) stay as they
are.

Done: the gate passes with init still writing JSON (as now), and a test in tests/test_team.py shows the
helpers read and rewrite a YAML profile and units file in a temporary repository, leaving no JSON file
beside them.

## Tests

<!-- How this task proves it works: the acceptance tests (named in `acceptance:`, which must exist and
change with the task), and the kinds it needs: property or fuzz tests for parsers, conversions and
invariants; tests against the real service for code that talks to one (E5); a regression test that
fails without the fix. `discipline tasks built` refuses code changed without a test, unless waived
with the reason (`--no-tests "<reason>"`). -->

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->

- `read_config(root, name)` / `write_config(root, name, value)` in tests/test_team.py (and `Repo.read_config`,
  `Repo.write_config`): read through `config.load` (unvalidated), write to `config.path` in that file's
  format (JSON compact as before, YAML through `yamlconf.dumps`); a missing config is written as YAML.
  `write_config_file(file, value)` writes a file a test already chose (NewFilesInUnitsTest, which removes it).
- Left as they are on purpose: the two-files fallback in test_signals, the JSON-text refusals in
  NewFilesInUnitsTest, test_review's tree blobs, test_guard's ownership paths, test_overlays (a
  non-init'd `test_check.Repo`), and expected messages naming `units.json`/`project.json` (task 05).
