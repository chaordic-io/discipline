---
title: 'Docs for the watcher: README''s after-an-acceptance section with systemd and launchd examples, SPEC §6.5 and §6.9'
proposal: docs/proposals/start-on-acceptance.md
status: ready                # draft | ready | building | built | blocked | dropped
owns: [README.md, plugins/discipline/README.md] # the paths this task changes; nobody else edits them meanwhile
depends-on: [start-on-acceptance/01] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [§6.5, §6.9]           # the docs/SPEC.md section(s)
acceptance: []               # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
---

## Brief

Proposal §3.4 without the CI job (§Q-a 3), §Q-a 6. README's section on what happens after an
acceptance: the watcher first (`discipline run watch`, its budgets being optional and the warning
without them, one run per branch, how to stop it), then `/loop` in a session; a systemd user unit and a
launchd agent to copy for a watcher that survives reboots, installed by the person (nothing installs
them); how code reaches production stays the project's existing configuration (`commits.by`,
`commits.push`, its CI; the maintainer's answer to §Q 3). The plugin README's command list gets `run
watch`. SPEC §6.5 says what happens after an acceptance is committed (a watcher, if one runs, starts a
build), §6.9 is done in task 01. Done: the claims test pins the README's statements about `run watch`
(its flags exist in `--help`).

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
