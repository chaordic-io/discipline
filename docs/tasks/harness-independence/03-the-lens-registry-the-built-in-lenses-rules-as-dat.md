---
title: 'The lens registry: the built-in lenses'' rules as data, extendable by the project'
proposal: docs/proposals/harness-independence.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/src/discipline/lenses.py, plugins/discipline/src/discipline/lenses.json, plugins/discipline/tests/test_lenses.py, plugins/discipline/skills/, .claude/review/units.json] # the paths this task changes; nobody else edits them meanwhile
depends-on: []               # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [§6]                   # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_lenses.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
started: '2026-12-28T15:11:16.069Z'
base: 1d33b0272d5fe2c4c8b0781383f3616e6303421c
built: '2026-12-28T15:23:29.446Z'
built-tree: 6e47dfe7b421b1e3541ba4e87ff51afef707467f
units: [method, review-loop]
blocked-by:
---

## Brief

<!-- What to build, precisely enough for an agent that knows nothing else: the proposal's build step,
the spec sections and decisions it rests on, and what done looks like (the acceptance tests). -->
Build step 3 of docs/proposals/harness-independence.md (§3.10 "Lenses fully configurable"). Today the
rules that turn the built-in lenses on or off are code: `decide` in
`plugins/discipline/src/discipline/lenses.py` (with `CORE`, `PERFORMANCE`, `UI_KINDS`,
`SECOND_OPINION` and the checklist file map at the top of the module). A project can already add its
own lenses (`customLenses`), change checklists (overlays) and turn lenses on or off (`overrides`).
- Move the built-in lenses into a registry shipped with the plugin,
  `plugins/discipline/src/discipline/lenses.json` (inside the package, so the wheel carries it; check
  `pyproject.toml`'s hatch settings include it, and say so in Built): per lens its name, checklist
  file, when the profile turns it on, the reason shown when on and when off, and whether its refuted
  critical or high findings get a second opinion. "When" is a small declarative rule over the profile's
  fields (`kinds`, `interfaces`, `languages`, `performance`, `ai`): always; a field non-empty; a field
  not equal to a value; a field intersecting a set; the number of entries above N; and all-of /
  first-matching for localisation's three cases. Keep the rule language as small as today's rules
  need, validate it on load, and record the format as a technical decision (alternatives turned down,
  e.g. Python expressions, which would be code again).
- `decide` interprets the registry; its output for every profile stays exactly what it is today,
  reasons word for word, in catalogue order, then the profile's own lenses, then `overrides`.
  `discipline lenses show` and `apply` are unchanged for users.
- Extendable by the project: a project's `customLenses` entry may carry a `when` rule in the same
  language (an entry without one stays on, as today), and a project may override a built-in lens's
  rule through the profile (pick the key; `overrides` keeps working and wins). `lenses.validate`
  refuses an unknown field, an unknown operator or a malformed rule with a message naming the lens.
- Update docs/SPEC.md §6 where lens selection is described, and the skill text that explains it under
  `plugins/discipline/skills/` (the profile's fields in the bootstrap or stack guide), only where it now
  says more than before. Add `tests/test_lenses.py` to the `review-loop` unit in
  `.claude/review/units.json`.

## Tests

<!-- How this task proves it works: the acceptance tests (named in `acceptance:`, which must exist and
change with the task), and the kinds it needs: property or fuzz tests for parsers, conversions and
invariants; tests against the real service for code that talks to one (E5); a regression test that
fails without the fix. `discipline tasks built` refuses code changed without a test, unless waived
with the reason (`--no-tests "<reason>"`). -->
- `tests/test_lenses.py` (new): an equivalence test that keeps a copy of today's `decide` logic in the
  test and compares it with the registry-driven `decide` over a generated set of profiles (every kind,
  interface, performance value, ai on and off, one and several languages, with and without UI kinds,
  custom lenses and overrides), seeded, standard library only; the registry parses and every built-in
  lens has a checklist file that exists; each refusal (unknown operator, unknown field, malformed rule,
  custom lens with a bad `when`); a custom lens with a `when` that is off; a project override of a
  built-in rule; and the registry rules round-trip (loaded, written, loaded again equal).
- The existing lens tests in `tests/test_review.py`, `tests/test_tasks.py`, `tests/test_plugin.py` and
  `tests/test_guard.py` pass unchanged.

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->

- The registry is `plugins/discipline/src/discipline/lenses.json`. `pyproject.toml`'s hatch wheel target
  packages `src/discipline` whole (`packages = ["src/discipline"]`), which includes non-Python files, so the
  wheel carries it without a change; `tests/test_lenses.py` pins that it sits in the package and that line.
- Format and rule language: decision
  docs/decisions/2026-12-28-the-lens-rules-are-a-small-json-rule-language-in-a-registry.md; spec §6.7.
- The project's override of a built-in rule is `overrides.rules` (so it is one of the profile's lens
  settings §6.3 already reads from before a change, without touching `review.py`) (assumed, reported to the
  workflow).
- Reasons: a custom lens off by its `when`: `custom: <why> (its rule does not hold)`; a project rule:
  `project rule: <why>`, off with the same suffix (assumed, reported to the workflow).
- `overrides.rules` takes built-in lenses only (assumed, reported to the workflow).
- `lenses.CORE` and `lenses.UI_KINDS` are gone (nothing outside the module used them); `CATALOGUE` and
  `SECOND_OPINION` are derived from the registry, unchanged.
