---
title: 'Docs for tasks covering their files: SPEC 6.1, the READMEs'' command tables, CHANGELOG, a decision'
proposal: docs/proposals/tasks-cover-their-files.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [README.md, plugins/discipline/README.md, CHANGELOG.md, plugins/discipline/tests/test_plugin.py] # the paths this task changes; nobody else edits them meanwhile
depends-on: [tasks-cover-their-files/04] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [6.1]                  # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_plugin.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
started: '2026-12-31T00:08:34.386Z'
base: 99dcbcd8baa9cd922856cf21c580801db5d5d807
built: '2026-12-31T00:15:28.825Z'
built-tree: 02ca781a2b2801b2877f9dbde29db0fc6d68ee9f
units: [cli, feedback, gate, method, records, review-loop]
blocked-by:
---

## Brief

Build step 5 of docs/proposals/tasks-cover-their-files.md (§6, step 5), after tasks 01-04.

- docs/SPEC.md §6.1, beside the "New files and units.json" rule: who covers new files (the rule of §3.1,
  `discipline review cover`, `tasks built` running it first), widening a task's paths (§3.6: `needsPaths`,
  `discipline build widen`, its refusals, once per task, the assumption), and tasks of one proposal
  sharing a path must be ordered (§3.7).
- README.md and plugins/discipline/README.md: the command tables gain `review cover` and `build widen`,
  worded as built.
- CHANGELOG.md, the unreleased section: the new commands, `tasks built` covering new files, the
  `needsPaths` result field, and the new `discipline check` problem, with a migration note: a repository
  with unfinished, unordered tasks of one proposal owning the same path fails `discipline check` until a
  `depends-on` is added.
- A product decision by people (the maintainer answered Q1 (a) and Q2 (b) on 2026-12-30) recording the
  answers and the options turned down in §4, listed in the proposal's `decisions:`.

Done: the claims tests in plugins/discipline/tests/test_plugin.py pin the README command tables to the
CLI's commands (extended where they don't yet cover `review cover` and `build widen`), and the gate passes.

## Tests

<!-- How this task proves it works: the acceptance tests (named in `acceptance:`, which must exist and
change with the task), and the kinds it needs: property or fuzz tests for parsers, conversions and
invariants; tests against the real service for code that talks to one (E5); a regression test that
fails without the fix. `discipline tasks built` refuses code changed without a test, unless waived
with the reason (`--no-tests "<reason>"`). -->

- plugins/discipline/tests/test_plugin.py: the README tables name only commands the CLI has, and name
  `review cover` and `build widen`.

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->
