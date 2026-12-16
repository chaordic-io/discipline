---
title: Build plan lists proposals to slice; check warns
proposal: docs/proposals/accept-to-build.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/src/discipline/build.py, plugins/discipline/src/discipline/check.py, plugins/discipline/src/discipline/proposals.py, plugins/discipline/tests/test_build.py, plugins/discipline/tests/test_check.py, plugins/discipline/tests/test_proposals.py] # the paths this task changes; nobody else edits them meanwhile
depends-on: [accept-to-build/01] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [§6]                   # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_build.py, plugins/discipline/tests/test_check.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
started: '2026-12-16T20:04:38.804Z'
base: c5e8af8a9616eca0aa1aade11cd6624ceea347ff
built: '2026-12-16T20:14:45.619Z'
built-tree: 2b043294af169d829ada447dabf0725fba5644ac
units: [gate, records]
blocked-by:
---

## Brief

<!-- What to build, precisely enough for an agent that knows nothing else: the proposal's build step,
the spec sections and decisions it rests on, and what done looks like (the acceptance tests). -->
Build step 2 of docs/proposals/accept-to-build.md (§3.2, §3.4, §3.5; decision docs/decisions/2026-12-16-accept-to-build-a-recorded-committed-acceptance-the-build-lo.md).
- `discipline build plan` JSON gains `toSlice: [{proposal, file, acceptedBy}]` and `skipped:
  [{proposal, why}]`. A proposal is in `toSlice` when: status `accepted`; `accepted-by` non-empty; the
  file is committed (`git status --porcelain -- <file>` empty); no task files under
  docs/tasks/<name>/; the structure check passes; and no commit with a `Proposal: <name>` trailer (or
  `Proposal: docs/proposals/<name>.md`) changed a path outside `docs/`, `.agents/`, `.claude/`.
  Otherwise an accepted proposal without tasks goes to `skipped` with the first failing reason ("no
  accepted-by", "acceptance not committed", "incomplete: <sections>", "has commits").
- `discipline check`: warnings (never problems) for an accepted proposal without `accepted-by`, one in
  `toSlice` (accepted, waiting for its tasks), and a returned one (field `returned`, with the first line
  of its "## Returned" section). Reuse proposals.py from task 01.

## Tests

<!-- How this task proves it works: the acceptance tests (named in `acceptance:`, which must exist and
change with the task), and the kinds it needs: property or fuzz tests for parsers, conversions and
invariants; tests against the real service for code that talks to one (E5); a regression test that
fails without the fix. `discipline tasks built` refuses code changed without a test, unless waived
with the reason (`--no-tests "<reason>"`). -->
Against real git repositories in temporary folders (tests/test_team.py `Repo`), never this one:
toSlice for an accepted, committed proposal; skipped for each reason; a proposal whose only trailer
commits are records (acceptance, return, tasks) is still sliced; one with a code commit is skipped;
`check` warnings each, and none for this repository's built proposals.

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->

- Logic in `proposals.py` (`slicing`, `why_not`, `work_commits`, `committed`, `warnings`), read by `build
  plan` and `check`; one `git log --grep` pass over the trailer commits, then `git diff-tree` per matching
  commit, only when an accepted proposal without tasks could be sliced.
- Conventions: "has commits" carries the short SHAs (`has commits: <shas>`); the committed test also
  counts an ignored or untracked file as not committed (`--ignored --untracked-files=all`); the
  "no accepted-by" warning is only for accepted proposals without tasks (§5: none for proposals accepted
  before, with tasks); a merge commit's own changes aren't counted. Listed as assumptions by the loop.
