---
title: 'discipline report: the visual HTML report'
proposal: docs/proposals/feedback-loop.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/src/discipline/report.py, plugins/discipline/src/discipline/cli.py, plugins/discipline/tests/test_report.py, .claude/review/units.json] # the paths this task changes; nobody else edits them meanwhile
depends-on: [feedback-loop/02] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: []                     # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_report.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
started: '2026-12-08T17:23:09.027Z'
base: 9beb75861f86da87dc028ea98e9349c42e81bb72
built: '2026-12-08T17:29:25.203Z'
built-tree: bbb1e1f81dcf070543c1f20df68451ca0aa7db86
units: [cli, feedback]
blocked-by:
---

## Brief

<!-- What to build, precisely enough for an agent that knows nothing else: the proposal's build step,
the spec sections and decisions it rests on, and what done looks like (the acceptance tests). -->
Build step 3 of docs/proposals/feedback-loop.md (§3 Design, §5 Tests, §Q-a Answers).
- `discipline report [--since DATE] [--out PATH]` (`src/discipline/report.py`, `cli.py`): one
  self-contained HTML file from `signals` (the same data as `retro --json`), default
  `.claude/report.html`. CSS and inline SVG drawn by the standard library: bar and line charts over
  weeks, the funnel, a units x lenses coverage grid. No JavaScript, no external URLs, nothing fetched.
  Each section: a title, the chart, one line on what it is computed from, one on the action it points
  at; an empty state when there is no data. Printable; legible in light and dark (prefers-color-scheme).
  Accessible: SVG titles, text values next to bars.
- Tests: the HTML parses (`html.parser`); no `<script`, no `http://`/`https://` URLs; a section per
  signal; a golden test on a small fixture; empty repository renders.

## Tests

<!-- How this task proves it works: the acceptance tests (named in `acceptance:`, which must exist and
change with the task), and the kinds it needs: property or fuzz tests for parsers, conversions and
invariants; tests against the real service for code that talks to one (E5); a regression test that
fails without the fix. `discipline tasks built` refuses code changed without a test, unless waived
with the reason (`--no-tests "<reason>"`). -->

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->
