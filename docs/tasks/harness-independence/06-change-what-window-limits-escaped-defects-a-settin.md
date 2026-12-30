---
title: 'Change: What window limits escaped defects → A setting of its own (e.g. `retro.escapedDays`) with a longer default such '
proposal: docs/proposals/harness-independence.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/src/discipline/signals.py, plugins/discipline/src/discipline/report.py, plugins/discipline/tests/test_signals.py, plugins/discipline/tests/test_report.py, docs/SPEC.md, README.md, CHANGELOG.md] # the paths this task changes; nobody else edits them meanwhile
depends-on: []               # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [6.1]                  # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_signals.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
from: 'docs/assumptions/harness-independence.md#a15' # the answered assumption it builds (docs/assumptions/…#aN): the answer approves it
started: '2026-12-30T14:50:22.435Z'
base: c04d583aebf08413522da5632234d38d9dd0578f
built: '2026-12-30T14:55:02.275Z'
built-tree: 3e2272deb63b6f1bfe14ab2b387e89af7a91b3e3
units: [cli, feedback, gate, method, records, review-loop]
blocked-by:
---

## Brief

What window limits escaped defects? Answer: A setting of its own (e.g. `retro.escapedDays`) with a longer default such as 90 days (Wille Faler, 2026-12-30; docs/decisions/2026-12-30-escaped-defects-have-their-own-window-retro-escapeddays-90-d.md; was docs/assumptions/harness-independence.md#a15). Where: — built (task harness-independence/04 · plugins/discipline/src/discipline/signals.py escaped_fixes / escaped_findings; docs/SPEC.md §6.1 (#a15)). The brief asks that a fix of lines from outside the window not count, but names no window. Defects found later than two weeks after the work are missed with the default.

Build it: escaped defects (`signals.escaped_fixes` and `signals.escaped_findings`, both kinds of event
in SPEC §6.1) take their window from a new setting, `retro.escapedDays` in `.claude/review/project.json`:
a whole number of days of at least 1, else the default, 90 (read like `rework_days`). `retro.reworkDays`
(14) keeps limiting rework only. `discipline retro --json` reports `escapedDays` beside `reworkDays`
(the module docstring's schema too), and `discipline report` names the window for the escaped-defect
chart. Update SPEC §6.1 (drop the "until task harness-independence/06 builds it" note), the README's
signals table row "Escaped defects" (it says the rework window today) and the CHANGELOG's Unreleased
entry for escaped defects. Done: tests show the default 90, a configured value, malformed values falling
back to 90, and a fix or finding 30 days after its review counting while `reworkDays` is 14.

## Tests

<!-- How this task proves it works: the acceptance tests (named in `acceptance:`, which must exist and
change with the task), and the kinds it needs: property or fuzz tests for parsers, conversions and
invariants; tests against the real service for code that talks to one (E5); a regression test that
fails without the fix. `discipline tasks built` refuses code changed without a test, unless waived
with the reason (`--no-tests "<reason>"`). -->

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->
- `signals.escaped_days` reads `retro.escapedDays` with the same rule as `rework_days` (one shared
  `_days_setting`); default `ESCAPED_DAYS = 90`. `retro()` passes it to `escaped_signal` only; rework keeps
  `reworkDays`. `retro --json` gains `escapedDays` (a new key, none renamed).
- `discipline report`: the escaped chart reads "Window: N days after the review (retro.escapedDays)"; the
  header names both windows, and leaves the escaped one out for retro data from before this key.
- Markdown (`discipline retro`) names the setting on the escaped section's window line too.
- Tests: `test_signals` (default, configured, malformed values, each setting apart from the other; an
  end-to-end retro where a fix and a finding 30 days after review count with reworkDays 14, and drop out
  with escapedDays 20); `test_report` (the chart and header name the window). The fresh-retro expectation
  for `escaped.days` changes 14 to 90, citing the decision.
