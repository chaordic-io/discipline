---
title: 'Docs for configs in YAML: SPEC, README, skills and prompts naming the new paths, the claims test, the CHANGELOG migration note'
proposal: docs/proposals/configs-in-yaml.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [README.md, CHANGELOG.md, plugins/discipline/README.md, plugins/discipline/skills/, plugins/discipline/agents/, plugins/discipline/workflows/, plugins/discipline/src/discipline/prompt.py, plugins/discipline/src/discipline/cli.py, plugins/discipline/src/discipline/handover.py, plugins/discipline/tests/test_plugin.py, plugins/discipline/tests/test_prompt.py] # the paths this task changes; nobody else edits them meanwhile
depends-on: [configs-in-yaml/04, configs-in-yaml/05] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [5, 6.7, 6.8]          # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_plugin.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
started: '2026-12-30T21:07:48.240Z'
base: 1dabac0c92935396af2f2a86d2d5f0b50b2a29ba
built: '2026-12-30T21:21:15.215Z'
built-tree: 45f48d060852599e4df791ef1de5f984d6a3638a
units: [cli, feedback, gate, method, records, review-loop]
blocked-by:
---

## Brief

Build step 6 of docs/proposals/configs-in-yaml.md (§3.6 "The docs and prompts", §5 Claims; CLAUDE.md
"Prompts are code (E10)" and "Claims match the code"): every text a person or an agent reads names the
YAML configs, a test pins that, and the release says how to migrate.

- **docs/SPEC.md:** one place that describes the config files, building on the paragraphs tasks 01–04
  added to §5 (Conventions): which files are YAML and which stay JSON/JSONL (proposal §3.1), the subset
  and its typing, the schemas, edits in place, `config.load`'s fallback until 1.0 with the check warning,
  both formats present an error, and `config migrate`. Replace `.agents/profile.json`,
  `.claude/review/project.json` and `.claude/review/units.json` throughout the spec with the `.yaml`
  names (the files of the checks from before the change, §6.3, are by name, either format). Link the
  proposal and the decision below.
- **README.md, plugins/discipline/README.md:** the same renames, and the config examples written in YAML
  (the profile `overrides` example in "The rules are data" included; its test in `test_plugin.py` parses
  the example, so switch that parse to `yamlconf.loads`, citing this proposal); a short "Config files"
  note: YAML for what people edit, the subset, comments welcome, `config migrate`.
- **Skills, agents, workflows, prompts:** every `profile.json`/`project.json`/`units.json` in
  `plugins/discipline/skills/` (guides, references, the bootstrap templates' markdown such as
  `CLAUDE.template.md`, `agents-folder/README.md`, `WORKING.md`, `docs/SPEC.md`), `plugins/discipline/agents/`,
  the comments and `whenToUse` strings of `plugins/discipline/workflows/*.js`, `src/discipline/prompt.py`,
  and the help texts of `cli.py` and `handover.py` becomes the YAML name. Say in the change which prompt
  texts changed (E10); they change names only, no behaviour.
- **The claims test** (in `test_plugin.py`): every config path of the form `.agents/<x>.(json|yaml)` or
  `.claude/review/<x>.(json|yaml)` named in the skills, agents, workflows, prompts, README files and
  templates is one `config.py`'s table knows as a config (YAML name), or a machine-state file that stays
  JSON (the ledger, history, runs, trees, run state) by an explicit list in the test, and no text names a
  config by its old JSON name except where it says "older" / "old format" / migration.
- **CHANGELOG.md (Unreleased, 0.9.0):** the feature, and a migration note `/discipline:upgrade` can
  apply: run `discipline config migrate` (dry run first); JSON configs still read until 1.0 with a
  `discipline check` warning; both formats present is an error; a project's own copy of a workflow keeps
  working (the workflows read settings from the CLI).
- **A decision** (`discipline decisions new "<title>" --kind technical --by together`): configs people
  edit are YAML read by our own strict subset parser, with the alternatives turned down from proposal §4
  (stay JSON, TOML, vendoring PyYAML, JSONC/JSON5, full YAML, a split generated file) and Q1–Q5's
  answers; add it to the proposal's `decisions:` list.

Rests on: proposal §3.6, §5, Q1–Q5; docs/SPEC.md §5, §6.7, §6.8 (the lens registry and the harness
boundary, where they name config files). Depends on configs-in-yaml/04 and /05 (the paths must exist
before the docs name them).

Done: the claims test passes and fails when a skill names `units.json` as the config, `make check`
passes.

## Tests

- `plugins/discipline/tests/test_plugin.py` (acceptance): the claims test above, with a check that it
  catches a planted old name (run it on a string, not by editing a skill); the README example parse on
  YAML; the CHANGELOG's Unreleased section names `discipline config migrate`, and `cli.py` has the
  `config` command it names.
- `plugins/discipline/tests/test_prompt.py`: the roles' prompts name the YAML configs where they name
  configs.

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->

- Prompt texts changed (E10), names only, no behaviour: `prompt.py` comments; the review loop's
  `whenToUse`, schema descriptions and its abort and log messages (`units.yaml`, `project.yaml`); the
  build loop's comment; the agents' checklists `ai-reviewer.md` and `test-coverage-reviewer.md`; the
  skills and templates. JSON snippets of config values in the docs are written as YAML (`human: true`,
  `tasks: N` and `lines: M`, the profile `overrides` examples, the go-react-postgres project settings).
- Not renamed: the reviewer's "took in these files" text in `prompt.py` still says `units.json`, because
  `tests/test_review_context.py` (outside this task's paths) asserts it word for word; the claims test
  lists it under `PINNED_ELSEWHERE`. This repository's own `CLAUDE.md` and `.agents/` files also still
  name the JSON configs (outside the task's paths).
- Convention: the claims test treats an old JSON name as fine when "older", "old format", "before 0.9"
  or "migrat..." appears within 200 characters before it or 80 after.
