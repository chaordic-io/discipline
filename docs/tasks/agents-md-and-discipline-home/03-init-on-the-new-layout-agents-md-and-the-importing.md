---
title: 'init on the new layout: AGENTS.md and the importing CLAUDE.md, .discipline/ configs, ignore and attributes lines, the handover budget'
proposal: docs/proposals/agents-md-and-discipline-home.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/src/discipline/init.py, plugins/discipline/src/discipline/handover.py, plugins/discipline/skills/bootstrap/, plugins/discipline/tests/test_init.py, plugins/discipline/tests/test_team.py, plugins/discipline/tests/test_plugin.py, plugins/discipline/tests/test_config.py] # the paths this task changes; nobody else edits them meanwhile
depends-on: [agents-md-and-discipline-home/02] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [§5]                   # the docs/SPEC.md section(s)
acceptance: []               # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
started: '2027-01-02T02:19:32.386Z'
base: d25f6f8d86aeb0d47926cff28eaee6a242263dfe
built: '2027-01-02T03:02:26.715Z'
built-tree: b85fdd1f88889ff07f8c79a1c0c372d5375cbd09
units: [cli, gate, method, records]
blocked-by:
widened: [plugins/discipline/tests/test_team.py, plugins/discipline/tests/test_plugin.py, plugins/discipline/tests/test_config.py] # the paths the build loop added to `owns` (`discipline build widen`): once per task
---

## Brief

Proposal §3.2, §3.3, §6 step 3. `discipline init` in a new repository writes `AGENTS.md` from the
template (`CLAUDE.template.md` renamed `AGENTS.template.md`, its Claude Code-only lines moved into the
new `CLAUDE.md`), and a `CLAUDE.md` of `@AGENTS.md` plus a short "Claude Code" section (the plugin, its
hooks and workflows); the configs go to `.discipline/project.yaml` and `.discipline/units.yaml`; the
`.gitignore` and `.gitattributes` lines for `.discipline/review/` and `.discipline/build/` are
appended, never rewriting a person's line (as init does today). The handover budget counts `AGENTS.md`
(200 lines) and `CLAUDE.md` (20 once migrated). init in a repository on the old layout keeps writing
there (never a migration as a side effect). Done: init tests for a new repository, an old-layout one,
and one with an `AGENTS.md` already (kept).

<!-- What to build, precisely enough for an agent that knows nothing else: the proposal's build step,
the spec sections and decisions it rests on, and what done looks like (the acceptance tests). -->

## Tests

<!-- How this task proves it works: the acceptance tests (named in `acceptance:`, which must exist and
change with the task), and the kinds it needs: property or fuzz tests for parsers, conversions and
invariants; tests against the real service for code that talks to one (E5); a regression test that
fails without the fix. `discipline tasks built` refuses code changed without a test, unless waived
with the reason (`--no-tests "<reason>"`). -->

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->

- Templates: `CLAUDE.template.md` renamed `AGENTS.template.md` (the `.claude/settings.json` bullet and the
  hooks' parenthetical moved out, paths on `.discipline/`); a new `CLAUDE.template.md` (`@AGENTS.md` and a
  "Claude Code" section, 12 lines); `claude/review/` renamed `discipline-folder/`, the units template's
  `globalExclude` on `.discipline/review/**`.
- `init.layout(target)`: old when the configs or the review records are read from `.claude/review/`, else
  new (decision 2027-01-02-init-picks-the-layout-from-the-configs-and-records-and-write). On the old
  layout the templates are written through `init.render` (new places to old) and `CLAUDE.md` is the rules
  followed by the Claude Code section.
- `init.install(..., layout_=)` for an explicit layout; `GITIGNORE`/`GITATTRIBUTES` stay the old layout's
  lines, `GITIGNORE_NEW`/`GITATTRIBUTES_NEW` the new; a kept `CLAUDE.md` without `@AGENTS.md` is named
  (`no-import`) with the line to add (assumed, not confirmed).
- `handover.budgets(units, root)`: `AGENTS.md` 200, `CLAUDE.md` 20 where `AGENTS.md` exists, else 200.
- Tests: `tests/test_init.py` `InitLayoutTest` (new repository, old layout, older JSON config, a person's
  `CLAUDE.md`, an existing `AGENTS.md` kept, dry runs, the mapping, `render`) and `HandoverBudgetTest`.
- Widened paths, built: `test_team.Repo` asks `init.install(..., layout_=init.OLD)`; `InitTeamTest` checks
  `GITATTRIBUTES_NEW` and `.discipline/review/ledger.jsonl`; `test_config` and `test_plugin` read the
  templates from `discipline-folder/` and `AGENTS.template.md`; `test_plugin.InitTest` expects the new layout
  in a new repository (the `.discipline/` configs and lines, `AGENTS.md` to adapt), the 0.6.0 `.gitignore`
  upgrade on the old layout, and accepts a config the texts name in either place (`config.all_names`) until
  step 5.
- Left for the widened paths (first build): `tests/test_team.py` (`Repo` must ask `init.install` for the old layout),
  `tests/test_plugin.py` and `tests/test_config.py` (they name the old template files and lines).

- Paths widened by the build loop: plugins/discipline/tests/test_team.py, plugins/discipline/tests/test_plugin.py, plugins/discipline/tests/test_config.py (plugins/discipline/tests/test_team.py: `Repo.__init__` must call `init.install(self.root, layout_=init.OLD)`: it builds the OLD layout by running init in an empty folder, which now gives the new layout. This causes nearly all the failures across suites (build, tasks, run, review, gate_cache, lenses, …); with this one change they pass. Its `InitTeamTest` also expects `.claude/review/ledger.jsonl merge=union` in a fresh init and needs the `.discipline/review/` line (GITATTRIBUTES_NEW).; plugins/discipline/tests/test_plugin.py: `TEMPLATE_CONFIGS` names `claude/review/*.yaml`, which is now `discipline-folder/*.yaml`. Several tests read `templates/CLAUDE.template.md` for the rules text, which is now `AGENTS.template.md`. InitTest expects the old layout's lines and paths in a fresh repository (`copied: .claude/review/project.yaml`, the `.claude/review/` gitignore lines, CLAUDE.md in `adapt`). `test_every_installed_path_the_texts_mention_exists` must accept a config in either place until step 5 renames the texts.; plugins/discipline/tests/test_config.py: `SchemaTest.test_every_setting_the_templates_and_this_method_use_is_known` and `DeliveryTest.test_the_template_block_is_commented_and_valid_uncommented` read `templates/claude/review/{project,units}`, which is now `templates/discipline-folder/`.); listed as docs/assumptions/agents-md-and-discipline-home.md#a11.
