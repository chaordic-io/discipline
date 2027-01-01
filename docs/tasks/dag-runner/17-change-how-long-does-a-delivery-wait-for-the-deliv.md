---
title: 'Change: How long does a delivery wait for the delivery lock → A run setting'
proposal: docs/proposals/dag-runner.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/src/discipline/worktrees.py, plugins/discipline/src/discipline/run_build.py, plugins/discipline/src/discipline/config.py, plugins/discipline/skills/bootstrap/templates/claude/review/project.yaml, plugins/discipline/tests/test_worktrees.py, plugins/discipline/tests/test_run_build.py, plugins/discipline/tests/test_config.py] # the paths this task changes; nobody else edits them meanwhile
depends-on: [dag-runner/16]  # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [§6.9]                 # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_worktrees.py, plugins/discipline/tests/test_config.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
from: 'docs/assumptions/dag-runner.md#a46' # the answered assumption it builds (docs/assumptions/…#aN): the answer approves it
started: '2027-01-01T17:26:33.389Z'
base: 1d3e5a09955eb32302d9d42c4a7657eb457b68f9
built: '2027-01-01T17:30:29.797Z'
built-tree: dd9c22c168dad74fad1809150c592d34699fad8c
units: [method, records]
blocked-by:
---

## Brief

How long does a delivery wait for the delivery lock? Answer: A run setting (Wille Faler, 2027-01-01; docs/decisions/2027-01-01-the-delivery-lock-s-wait-is-a-build-setting-30-minutes-by-de.md; was docs/assumptions/dag-runner.md#a46). Where: — built (task dag-runner/06 · worktrees.LOCK_TIMEOUT, deliver(lock_timeout=...)). The brief says one delivery at a time; another run's delivery can take as long as a full gate.

Build the decision: the delivery lock's wait is the project setting `build.deliveryWait` in
`.claude/review/project.yaml`, in minutes, a positive number; unset, 30 minutes (today's
`worktrees.LOCK_TIMEOUT`). After it the delivery waits, recorded, as it does now. `config.py`'s schema
knows the key (a wrong type or a value of 0 or less is a `discipline check` problem, like the other
`build` keys); the template's project.yaml names it in a comment; `worktrees.deliver` reads it from
the project settings when no `lock_timeout` is passed, so both the build pipeline's delivery and
`discipline run deliver` use it without changes in run.py. SPEC §6.9 ("Delivery by merge") already
states it. Done: a test that a setting of 1 minute makes a delivery stop waiting after it (with a short
poll, against a real git repository and a held lock, as test_worktrees does), one that unset is 30
minutes, and the schema's refusal of 0 and of a string.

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

- `worktrees.delivery_wait(root)` reads `build.deliveryWait` (minutes, fractions allowed) from the primary
  worktree's project settings; a malformed or missing value falls back to `LOCK_TIMEOUT` (30 minutes).
  `deliver(lock_timeout=None)` uses it, so run.py and run_build.py are unchanged.
- The schema flags a wrong value at the `build` keys' level (a warning, as the reader falls back).
- Tests: DeliveryTest.test_the_delivery_wait_is_the_build_deliverywait_setting (1 minute, fake clock, real
  git and a held lock), test_an_unset_delivery_wait_is_30_minutes; SchemaTest
  test_the_delivery_wait_is_a_positive_number_of_minutes.
