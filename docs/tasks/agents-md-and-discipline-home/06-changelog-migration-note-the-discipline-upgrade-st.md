---
title: 'CHANGELOG migration note, the /discipline:upgrade step, and this repository migrated'
proposal: docs/proposals/agents-md-and-discipline-home.md
status: ready                # draft | ready | building | built | blocked | dropped
owns: [CHANGELOG.md, plugins/discipline/skills/upgrade/, CLAUDE.md, AGENTS.md, .claude/review/, .discipline/, .gitignore, .gitattributes] # the paths this task changes; nobody else edits them meanwhile
depends-on: [agents-md-and-discipline-home/04, agents-md-and-discipline-home/05] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
alone: yes                   # yes: committed in a batch of its own (migrations, shared configuration, the gate)
spec: [§5]                   # the docs/SPEC.md section(s)
acceptance: []               # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
---

## Brief

Proposal §3.5, §3.6, §6 step 6, §Q-a 5 and 6. CHANGELOG.md: the 0.9.0 **Migration** note (what moved,
`discipline migrate`, old places read through 0.9.x with a warning and dropped in 0.10.0); the
`/discipline:upgrade` skill gains the step: run `discipline migrate --dry-run`, show it, run it, run the
gate, leave the commit as `commits.by` says. Then this repository migrates itself with `discipline
migrate`: `AGENTS.md` with today's `CLAUDE.md` text, `CLAUDE.md` as the import plus "load the plugin from
this checkout", `.discipline/project.yaml`, `units.yaml`, `.discipline/review/`. Alone: the gate's own
files move (SPEC §6.3). Done: `make check` passes, `discipline review status` unchanged, a build run and
a review run afterwards.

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
