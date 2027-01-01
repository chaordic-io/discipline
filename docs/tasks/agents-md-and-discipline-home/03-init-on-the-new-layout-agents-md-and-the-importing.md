---
title: 'init on the new layout: AGENTS.md and the importing CLAUDE.md, .discipline/ configs, ignore and attributes lines, the handover budget'
proposal: docs/proposals/agents-md-and-discipline-home.md
status: ready                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/src/discipline/init.py, plugins/discipline/src/discipline/handover.py, plugins/discipline/skills/bootstrap/, plugins/discipline/tests/test_init.py] # the paths this task changes; nobody else edits them meanwhile
depends-on: [agents-md-and-discipline-home/02] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [§5]                   # the docs/SPEC.md section(s)
acceptance: []               # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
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
