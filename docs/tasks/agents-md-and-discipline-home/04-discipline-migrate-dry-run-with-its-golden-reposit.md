---
title: 'discipline migrate [--dry-run] with its golden repositories'
proposal: docs/proposals/agents-md-and-discipline-home.md
status: ready                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/src/discipline/migrate.py, plugins/discipline/src/discipline/cli.py, plugins/discipline/tests/test_migrate.py] # the paths this task changes; nobody else edits them meanwhile
depends-on: [agents-md-and-discipline-home/03] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [§5]                   # the docs/SPEC.md section(s)
acceptance: []               # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
---

## Brief

Proposal §3.4, §6 step 4. `discipline migrate [--dry-run]`, in the order §3.4 gives: refuse while a run
is live or the files to move have uncommitted changes (exit 2); `config migrate`; `git mv` of each
location whose new place is free; `CLAUDE.md` moved to `AGENTS.md` with `git mv` and a new importing
`CLAUDE.md` when there is no `AGENTS.md`, else neither touched and the merge printed (exit 1); the
discipline lines of `.gitignore`/`.gitattributes` moved to the new paths (only init's lines); the units'
globs naming old paths rewritten with `yamlconf`'s checked edits; the result read back and the commit
to make printed. Commits nothing. Exit 0 on the new layout. Done: golden repositories (v0.8.1's init
layout, a JSON one, one with AGENTS.md, one with a live run, one with uncommitted changes), each with
--dry-run (nothing changes) and for real (`git log --follow` finds old commits; the records still
merge by union after a two-branch merge); a second run does nothing.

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
