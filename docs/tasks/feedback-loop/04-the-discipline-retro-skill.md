---
title: 'The /discipline:retro skill'
proposal: docs/proposals/feedback-loop.md
status: ready                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/skills/retro/, plugins/discipline/src/discipline/doc.py, plugins/discipline/tests/test_plugin.py] # the paths this task changes; nobody else edits them meanwhile
depends-on: [feedback-loop/02] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: []                     # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_plugin.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
---

## Brief

<!-- What to build, precisely enough for an agent that knows nothing else: the proposal's build step,
the spec sections and decisions it rests on, and what done looks like (the acceptance tests). -->
Build step 4 of docs/proposals/feedback-loop.md (§3 Design, §5 Tests, §Q-a Answers).
- `skills/retro/SKILL.md` (and `discipline doc retro` in `doc.py`): run at the end of a proposal or on a
  `/loop`. Reads `discipline retro --json`, looks at the records behind signals worth acting on, writes
  `docs/proposals/retro-<date>.md` from the proposal template, each change citing its signal. Only the
  project's own files: review context, overlays (`.agents/overlays/`), project lenses, the gate,
  `.agents/ENGINEERING.md`, `.agents/WORKING.md`, templates in `docs/`. Never loosens the fixed rules (the
  gate rule, tests for everything, the bar for blocking questions). "Review finds, the gate enforces":
  repeated kinds become lint rules or tests. Lessons for any project: a drafted issue text in a section
  of the proposal, never sent by the skill. Accepting the proposal approves it (§Q-a 2).
- Tests: the existing claims tests in `test_plugin.py` cover commands and flags; add the skill to the
  doc-guides test.

## Tests

<!-- How this task proves it works: the acceptance tests (named in `acceptance:`, which must exist and
change with the task), and the kinds it needs: property or fuzz tests for parsers, conversions and
invariants; tests against the real service for code that talks to one (E5); a regression test that
fails without the fix. `discipline tasks built` refuses code changed without a test, unless waived
with the reason (`--no-tests "<reason>"`). -->

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->
