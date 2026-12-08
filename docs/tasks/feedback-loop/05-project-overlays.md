---
title: Project overlays
proposal: docs/proposals/feedback-loop.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/src/discipline/overlays.py, plugins/discipline/src/discipline/review.py, plugins/discipline/src/discipline/build.py, plugins/discipline/src/discipline/check.py, plugins/discipline/src/discipline/cli.py, plugins/discipline/skills/, plugins/discipline/workflows/build-loop.js, plugins/discipline/tests/test_overlays.py, plugins/discipline/tests/test_review.py, plugins/discipline/tests/test_build.py, plugins/discipline/tests/test_check.py, plugins/discipline/tests/test_plugin.py, .claude/review/units.json] # the paths this task changes; nobody else edits them meanwhile
depends-on: [feedback-loop/01] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: []                     # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_overlays.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
started: '2026-12-08T17:42:39.965Z'
base: 98bb93df30a3311e78b64a6bfcbf9bcbb53af1a2
built: '2026-12-08T17:49:10.881Z'
built-tree: c1fa3238a90e1766aa269c87345af2405d09d3f3
units: [cli, feedback, gate, method, records, review-loop]
blocked-by:
---

## Brief

<!-- What to build, precisely enough for an agent that knows nothing else: the proposal's build step,
the spec sections and decisions it rests on, and what done looks like (the acceptance tests). -->
Build step 5 of docs/proposals/feedback-loop.md (§3 Design, §5 Tests, §Q-a Answers).
- `.agents/overlays/<name>.md`, `<name>` a lens, `builder`, or a skill name (`src/discipline/overlays.py`).
- `discipline review checklist <lens>` prints the built-in checklist, then the overlay under "## This
  project". `discipline build prepare` adds the `builder` overlay to the brief it hands the builder
  (and `workflows/build-loop.js` passes it on if needed). Every skill in `skills/` ends with one line:
  read `.agents/overlays/<skill>.md` if it exists and apply it on top; the fixed rules win over it.
- `discipline overlays` lists them. `discipline check` fails on an overlay whose name is no lens,
  `builder` or skill, and warns on one over 60 lines.
- Tests: checklist with and without an overlay; the builder brief carries it; the gate on an unknown
  name and an over-long one; every skill ends with the overlay line.

## Tests

<!-- How this task proves it works: the acceptance tests (named in `acceptance:`, which must exist and
change with the task), and the kinds it needs: property or fuzz tests for parsers, conversions and
invariants; tests against the real service for code that talks to one (E5); a regression test that
fails without the fix. `discipline tasks built` refuses code changed without a test, unless waived
with the reason (`--no-tests "<reason>"`). -->

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->
- `src/discipline/overlays.py`; `review checklist`, `build plan`/`prepare` (the `brief`), `discipline
  overlays [--json]`, the gate's "overlays" section; the overlay line ends every skill
  (`overlays.SKILL_LINE`). Tests: `tests/test_overlays.py`.
- Where the builder overlay enters the brief, and the conventions taken: decision
  `docs/decisions/2026-12-08-the-builder-overlay-rides-in-the-plan-s-brief.md`.
- `docs/SPEC.md` is left to feedback-loop/06, which owns the spec section for the feedback loop.
