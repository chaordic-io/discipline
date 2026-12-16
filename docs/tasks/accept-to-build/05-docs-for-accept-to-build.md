---
title: Docs for accept to build
proposal: docs/proposals/accept-to-build.md
status: ready                # draft | ready | building | built | blocked | dropped
owns: [README.md, PRACTICE.md, CHANGELOG.md, plugins/discipline/README.md, plugins/discipline/skills/upgrade/, plugins/discipline/skills/working/SKILL.md, plugins/discipline/.claude-plugin/plugin.json, plugins/discipline/src/discipline/__init__.py, .agents/profile.json, plugins/discipline/tests/test_plugin.py] # the paths this task changes; nobody else edits them meanwhile
depends-on: [accept-to-build/04] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [§6]                   # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_plugin.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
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
