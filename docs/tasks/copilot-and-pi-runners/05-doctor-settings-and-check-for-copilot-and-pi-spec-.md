---
title: 'Doctor, settings and check for copilot and pi; SPEC, READMEs, CHANGELOG, the template''s runners comment'
proposal: docs/proposals/copilot-and-pi-runners.md
status: ready                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/src/discipline/run.py, plugins/discipline/src/discipline/config.py, plugins/discipline/tests/test_run_cli.py, plugins/discipline/tests/test_config.py, README.md, plugins/discipline/README.md, CHANGELOG.md, plugins/discipline/skills/bootstrap/templates/claude/review/project.yaml] # the paths this task changes; nobody else edits them meanwhile
depends-on: [copilot-and-pi-runners/03, copilot-and-pi-runners/04] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [§6.9]                 # the docs/SPEC.md section(s)
acceptance: []               # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
---

## Brief

Proposal §3.6. `discipline run doctor` probes `copilot` and `pi` (version, login, a schema answer, a
read-only probe, a nudge); `config.py` knows `runners.copilot.*` and `runners.pi.provider|model|billing`,
and `discipline check` warns about an effort on `copilot` if it has no flag; SPEC §6.9 describes both
adapters; README.md and plugins/discipline/README.md name them as experimental; CHANGELOG.md's 0.9.0
section; the template project.yaml's `runners:` comment with an example mapping (Pi on the Copilot
provider, §Q-a 3). Done: doctor tests with fake executables, config tests, the README claims pinned by
the claims test.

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
