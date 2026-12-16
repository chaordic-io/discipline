---
title: The tasks guide and returning a thin proposal
proposal: docs/proposals/accept-to-build.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/skills/tasks/, plugins/discipline/skills/working/SKILL.md, plugins/discipline/src/discipline/doc.py, plugins/discipline/src/discipline/proposals.py, plugins/discipline/src/discipline/cli.py, plugins/discipline/tests/test_proposals.py, plugins/discipline/tests/test_plugin.py, README.md] # the paths this task changes; nobody else edits them meanwhile
depends-on: [accept-to-build/01] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [§6]                   # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_proposals.py, plugins/discipline/tests/test_plugin.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
started: '2026-12-16T20:29:24.063Z'
base: ce7c5dae29c77312928848ac646ced7c7f76acbd
built: '2026-12-16T20:45:58.082Z'
built-tree: 851f5b472e344c3bf1c27ab51db2ecc22e489366
units: [cli, method, records]
blocked-by:
---

## Brief

<!-- What to build, precisely enough for an agent that knows nothing else: the proposal's build step,
the spec sections and decisions it rests on, and what done looks like (the acceptance tests). -->
Build step 3 of docs/proposals/accept-to-build.md (§3.3, §3.5 "Substance", Q-a Q6 and Q8;
decision docs/decisions/2026-12-16-accept-to-build-a-recorded-committed-acceptance-the-build-lo.md).
- New guide `plugins/discipline/skills/tasks/SKILL.md` (`/discipline:tasks`; `discipline doc tasks`
  via doc.py). It is today's "From proposal to tasks" (skills/working/SKILL.md, "Tasks and the queue")
  in full, preceded by the substance check: the proposal says why (how it serves docs/SPEC.md §0) and,
  per build step, what to build, where (spec section, files or area) and what done looks like, precise
  enough for an acceptance test; what the spec, decisions and code settle counts as said. Fails as a
  whole: no task, return it (below). Fails for some steps only: `--draft` tasks with the reason for
  those, the rest sliced (Q6). It ends with `discipline tasks list --proposal <name>` and
  `discipline check`. Every command and flag it names must exist.
- `discipline proposals return <name> --reason "<text>" … --question "<text>" …` (proposals.py): sets
  `status: proposal`, `returned: <today>`, keeps `accepted-by`, and appends "## Returned (<date>)" with
  the check that failed, a bullet per reason (section or step, what is missing), then the numbered
  questions. Refuses unless the status is `accepted`. `proposals list` shows `returned` and the first
  reason. `proposals accept` (task 01) clears `returned` and keeps the section.
- skills/working/SKILL.md: "From proposal to tasks" shrinks to a pointer to /discipline:tasks, and
  step 2 says acceptance is recorded with `discipline proposals accept` on the person's word, committed
  on its own.
- README: the skill in the parts table and the layout (the tests require it); `proposals return` in the
  command table row.

## Tests

<!-- How this task proves it works: the acceptance tests (named in `acceptance:`, which must exist and
change with the task), and the kinds it needs: property or fuzz tests for parsers, conversions and
invariants; tests against the real service for code that talks to one (E5); a regression test that
fails without the fix. `discipline tasks built` refuses code changed without a test, unless waived
with the reason (`--no-tests "<reason>"`). -->
tests/test_proposals.py: return writes the field, the section (reasons before questions) and keeps
the rest; refusals; accept after return clears `returned` and keeps the section. tests/test_plugin.py:
the skill's frontmatter, size, `discipline doc tasks`, and the existing tests pinning guides to the CLI
pass.

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->
