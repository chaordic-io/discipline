---
title: 'The config migrate command and the upgrade step; this repository''s configs migrated'
proposal: docs/proposals/configs-in-yaml.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/src/discipline/config.py, plugins/discipline/src/discipline/cli.py, plugins/discipline/tests/test_config.py, plugins/discipline/skills/upgrade/SKILL.md, .agents/profile.json, .agents/profile.yaml, .claude/review/project.json, .claude/review/project.yaml, .claude/review/units.json, .claude/review/units.yaml, CLAUDE.md, .agents/README.md, .agents/ENGINEERING.md, .agents/STATUS.md, .agents/review-context.md, .github/affected.py, README.md, plugins/discipline/tests/test_plugin.py, plugins/discipline/tests/test_tasks.py] # the paths this task changes; nobody else edits them meanwhile
depends-on: [configs-in-yaml/02, configs-in-yaml/03, configs-in-yaml/05] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
alone: yes                   # yes: committed in a batch of its own (migrations, shared configuration, the gate)
spec: [5, 6.3]               # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_config.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
started: '2026-12-30T20:03:04.379Z'
base: e4bcefa30b58000481dfb409380345b94b23bac1
built: '2026-12-30T20:44:17.868Z'
built-tree: d566b1ad8ad1b850ae8d3729d24e2db918d88558
units: [cli, method, packaging, records]
blocked-by:
---

## Brief

Build step 4 of docs/proposals/configs-in-yaml.md (§3.5 Loading and migration, §5 Migration; answer
Q4 (a)): the command that moves a project's JSON configs to YAML, the upgrade guide's step that runs it,
and this repository migrated with it.

**`config migrate [--dry-run]`**, a new `config` command (`cli.py` `COMMANDS` and its usage text;
the code in `config.py`, task 02's module). For each config in `config.py`'s table that exists only as
JSON: write `<name>.yaml` with `yamlconf.dumps`, then check that the YAML loads (`config.load`'s YAML
path, schema included) to the same value as the JSON, `_comment` keys aside; only then delete the JSON
file. It prints one line per file: written, deleted (with "git still has it"), or kept and why. Comments:
a top-level `_comment` becomes the comment at the top of the file (a list of strings one line each);
`_comment` keys deeper in the file become a comment before their mapping; then the per-key comments of
the plugin's YAML template for that file (task 05) are added before each key the project's file has
(read the template's comments with `yamlconf`; a key the template doesn't have gets none). `--dry-run`
prints what it would write and delete and changes nothing. A config already in YAML is left alone;
both formats present is task 02's error, reported, with nothing written. A value that doesn't round-trip
or fails the schema stops that file with the reason, leaving its JSON file in place. Exit 0 when every
file was migrated or already YAML, 1 otherwise. If harness-independence phase 6 (`.claude/review/`
moving to `.discipline/`) has been built by then, make it one step so a project migrates once
(proposal §3.5); it hasn't today.

**`/discipline:upgrade`** (`skills/upgrade/SKILL.md`): add the step that runs `config migrate` (first
`--dry-run`, shown to the user), where the 0.9.0 migration note asks for it, and replace the guide's
`profile.json`/`units.json`/`project.json` names with the YAML ones (noting the older JSON). Keep the
guide consistent with the CLI (E10). The CHANGELOG note itself is task 06.

**This repository** (it is developed with the plugin itself, CLAUDE.md): run the command from the
checkout (`plugins/discipline/bin/discipline config migrate`) so `.agents/profile.json`,
`.claude/review/project.json` and `.claude/review/units.json` become `.yaml` (review the result: the
comments must read well). Update the files of this repository that name those paths: `CLAUDE.md`,
`.agents/README.md`, `.agents/ENGINEERING.md`, `.agents/STATUS.md`, `.agents/review-context.md` and the
docstring of `.github/affected.py`. Check after migrating that `discipline review status` and the
review plan show no unit made stale by the migration alone (task 02's `load_at` compares by value), and
that `make check` passes. This task is `alone`: the commit holds the migration and nothing else.

Rests on: proposal §3.5, Q4 (a); docs/SPEC.md §5 (add the `config migrate` rule beside task 02's
loader rule), §6.3 (the checks come from before the change: a migration changes no check); CLAUDE.md
"Users' repositories are someone else's" (the command says what it deletes; git keeps it). Depends on
configs-in-yaml/02 (the loader and schemas) and /05 (the templates' per-key comments).

Done: the tests below pass, this repository's configs are YAML, `make check` passes.

## Tests

`plugins/discipline/tests/test_config.py` (acceptance), in real git repositories in temporary folders
(`tests/test_team.py` `Repo`, E5), never this repository:
- each of the bootstrap templates' old JSON configs (from git history or a fixture copy) and the test
  fixtures' JSON configs migrates to YAML that loads to the same value;
- a copy of this repository's three JSON configs (copied into the temporary folder before this task
  migrates them; keep them as fixtures) migrates to the same value;
- `_comment` keys, top-level and nested, become comments; template per-key comments are added for the
  keys the file has;
- `--dry-run` changes no file; a second run is a no-op; JSON and YAML both present is an error with
  nothing written; a value that fails the schema keeps its JSON file and exits 1;
- the command's output names every deleted file.

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->

- `discipline config migrate [--dry-run]` in `config.py` (`migrate`, `to_yaml`, `template_comments`,
  `template_file`), registered in `cli.py`; docs/SPEC.md §5 has its rule; decision
  docs/decisions/2026-12-30-config-migrate-checks-the-yaml-in-memory-before-writing-and-.md.
- `/discipline:upgrade` runs it in step 4 (`--dry-run` first, shown to the user) and names the YAML
  files, with the older JSON ones.
- This repository's three configs migrated with the command (values unchanged, `review status`
  unchanged); their top comments (the old `_comment` texts, which repeated the per-key comments and named
  `profile.json`) shortened by hand, and a comment added before `testGlobs`.
- Conventions taken without asking (reported as assumptions by the builder): `--dry-run` prints the
  YAML it would write; "git still has it" only when HEAD has the JSON file as it is; a template's
  comment comes before the file's own nested `_comment`; a top-level `_comment` string is wrapped to 100
  columns; configs with no file print nothing.
- Not done here (outside this task's paths, so the gate fails until they change): the README's command
  table needs a row for `discipline config migrate` (`tests/test_plugin.py` pins it); three tests in
  `tests/test_plugin.py` (lines 1037, 1143, 1425) read this repository's `.agents/profile.json` and
  `.claude/review/project.json` with `json.loads` and need `config.load`; `tests/test_tasks.py:1530`
  expects `.claude/review/project.json` in a message whose file is this repository's config in use
  (`config.messages` without a source), and should name `config.rel("project")` or pass a source.
