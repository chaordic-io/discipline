---
title: Docs for accept to build
proposal: docs/proposals/accept-to-build.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [README.md, PRACTICE.md, CHANGELOG.md, plugins/discipline/README.md, plugins/discipline/skills/upgrade/, plugins/discipline/skills/working/SKILL.md, plugins/discipline/.claude-plugin/plugin.json, plugins/discipline/src/discipline/__init__.py, .agents/profile.json, plugins/discipline/tests/test_plugin.py] # the paths this task changes; nobody else edits them meanwhile
depends-on: [accept-to-build/04] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [§6]                   # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_plugin.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
started: '2026-12-16T21:45:39.092Z'
base: f27af48ce64ca8c74a83ecd3df01e055c2d46730
built: '2026-12-16T21:55:49.916Z'
built-tree: df79e3605966fe5e9ef5422f6aa3f2b733cb6a35
units: [cli, feedback, gate, method, packaging, records, review-loop]
blocked-by:
---

## Brief

<!-- What to build, precisely enough for an agent that knows nothing else: the proposal's build step,
the spec sections and decisions it rests on, and what done looks like (the acceptance tests). -->
Build step 5 of docs/proposals/accept-to-build.md (decision docs/decisions/2026-12-16-accept-to-build-a-recorded-committed-acceptance-the-build-lo.md).
- docs/SPEC.md §6: accepting a proposal (the fields, the command, its own commit), the loop slicing
  accepted proposals, thin proposals refused and returned. Link the decision.
- README: accepting a proposal and what the build loop does with it; `/loop` or `/schedule` to run it
  regularly; PRACTICE.md if it describes accepting.
- CHANGELOG: a "## 0.8.0 (unreleased)" section (above 0.7.2) with the feature and its Migration: an
  accepted proposal without tasks that is built gets `status: built`; one not built, accepted by a
  person, gets `discipline proposals accept`-style fields (accepted-by, accepted); the two template
  lines. /discipline:upgrade (skills/upgrade/SKILL.md) walks through it.
- CHANGELOG Migration, also: the new `skills/tasks/` makes `tasks` a plugin skill name, so a custom lens
  called `tasks` is now refused (`discipline check` fails, as in 0.7.0's "Reserved lens names"). Rename
  such a lens (its key in `.agents/profile.json` `customLenses` and `overrides`, its checklist, its
  entries in `.claude/review/units.json`, its `.agents/overlays/tasks.md`), the same steps as 0.7.0's;
  /discipline:upgrade checks the profile for one.
- Versions to 0.8.0: plugin.json, __init__.py, both READMEs' uvx pins, .agents/profile.json.

## Tests

<!-- How this task proves it works: the acceptance tests (named in `acceptance:`, which must exist and
change with the task), and the kinds it needs: property or fuzz tests for parsers, conversions and
invariants; tests against the real service for code that talks to one (E5); a regression test that
fails without the fix. `discipline tasks built` refuses code changed without a test, unless waived
with the reason (`--no-tests "<reason>"`). -->
tests/test_plugin.py: the 0.8.0 section exists with a Migration, every `discipline …` it names
exists (as the existing docs tests do), and the version agrees across the files.

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->

- CHANGELOG "## 0.8.0 (unreleased)" above 0.7.2: the feature, and a Migration for accepted proposals
  without tasks (built: `status: built`; not built: `accepted-by`/`accepted` by hand, since `proposals
  accept` refuses an accepted one), the template's two lines, and renaming a custom lens `tasks`.
- README: a new section "Accepting a proposal" (the command, what the loop does, returns, `/loop` and
  `/schedule`), linked from the contents and "How it works"; the build-loop diagram gains the slicing
  step. PRACTICE.md §3 and the working guide say the loop writes the tasks once the acceptance is
  committed. The plugin README's command list gains `proposals …`.
- `/discipline:upgrade`: reserved lens names (asks the user to move an overlay; it never moves one), and
  a step for accepted proposals without tasks that never records an acceptance on its own judgement.
- Versions to 0.8.0 (plugin.json, `__init__.py`, both READMEs' pins, `.agents/profile.json`).
- SPEC §6.5: build step 5, running it regularly, and a Migration bullet; §6.1 points to 0.8.0 for
  `tasks`. Two existing markers in §6.5 now name their items (#a20, #a21; #a15), which `discipline
  check` warned about.
- Tests: `tests/test_plugin.py` `AcceptToBuildDocsTest`.
- Assumed (reported to the loop): the README names `/schedule` beside `/loop` for recurring runs, as the
  brief asks; the upgrade guide asks the user per proposal rather than recording acceptances.
