---
title: 'Hooks in both layouts; skills, agents, workflows, prompts, READMEs and SPEC on the new names; the claims test'
proposal: docs/proposals/agents-md-and-discipline-home.md
status: ready                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/hooks/, plugins/discipline/skills/answers/, plugins/discipline/skills/engineering/, plugins/discipline/skills/retro/, plugins/discipline/skills/stack/, plugins/discipline/skills/tasks/, plugins/discipline/skills/working/, plugins/discipline/agents/, plugins/discipline/workflows/, README.md, plugins/discipline/README.md, plugins/discipline/tests/test_guard.py, plugins/discipline/tests/test_plugin.py] # the paths this task changes; nobody else edits them meanwhile
depends-on: [agents-md-and-discipline-home/02, agents-md-and-discipline-home/03, agents-md-and-discipline-home/04] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [§5]                   # the docs/SPEC.md section(s)
acceptance: []               # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
---

## Brief

Proposal §3.2, §3.5, §6 step 5. The hooks (`readonly_guard.py`, `session_hooks.py`) read both layouts
through 0.9.x, through their own copy of the table, kept equal to `paths` by a test (as
`CONFIG_BASES` is kept equal to `config.CONFIGS`). Skills, agents, workflows, prompts, the READMEs and
SPEC say "the instruction file (`AGENTS.md`)" and the new `.discipline/` places; a claims test pins
that no text names `CLAUDE.md` or `.claude/review/` as the current place, except the migration note and
the fallback text. Prompts are code (E10): say in the change what behaviour each text change changes.
Done: guard and session-hook tests in both layouts, the claims test.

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
