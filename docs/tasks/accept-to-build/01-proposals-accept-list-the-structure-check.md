---
title: 'Proposals: accept, list, the structure check'
proposal: docs/proposals/accept-to-build.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/src/discipline/proposals.py, plugins/discipline/src/discipline/cli.py, plugins/discipline/tests/test_proposals.py, plugins/discipline/skills/bootstrap/templates/docs/proposals/TEMPLATE.md, .claude/review/units.json, README.md] # the paths this task changes; nobody else edits them meanwhile
depends-on: []               # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [§6]                   # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_proposals.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
started: '2026-12-16T19:35:26.349Z'
base: 85223b655897a60bfe06e178f1fcb644fee25327
built: '2026-12-16T19:49:13.123Z'
built-tree: 277f32be38cc377d9627474d45d1553f29ea433a
units: [cli, method, records]
blocked-by:
---

## Brief

<!-- What to build, precisely enough for an agent that knows nothing else: the proposal's build step,
the spec sections and decisions it rests on, and what done looks like (the acceptance tests). -->
Build step 1 of docs/proposals/accept-to-build.md (§3.1, §3.5 "Structure"; decision docs/decisions/2026-12-16-accept-to-build-a-recorded-committed-acceptance-the-build-lo.md).
- New module `plugins/discipline/src/discipline/proposals.py` (standard library only), wired into
  `cli.py` as `discipline proposals list [--json]` and `discipline proposals accept <name> --by
  <person> [--by …]`. `<name>` is the file name under docs/proposals/ without `.md` (also accept the
  path). TEMPLATE.md is never a proposal.
- `list`: every proposal with status, `accepted-by`, `accepted`, `returned` (empty until task 03), task
  count (files under docs/tasks/<name>/) and whether the structure check passes. One function that
  task 02's plan and check reuse.
- `accept`: refuses unless `status: proposal` (each other status named in the refusal); refuses a
  proposal failing the structure check, naming the empty sections; otherwise sets `status: accepted`,
  `accepted-by` (a list), `accepted` (today, YYYY-MM-DD), removes `returned` if present, and adds a
  line under "## Q-a. Answers": "Accepted by <people>, <date>." plus " Recommendations accepted." when
  §Q has a numbered question whose number no Q-a line mentions (keep this simple and document the rule).
  The rest of the file stays byte for byte. It does not commit: it prints the commit to make (`git add
  <file> && git commit -m "Accept <name>"` with `Proposal: <name>` and `Accepted-by: <person>` trailers).
- Structure check: Request, Purpose fit, Design (a heading starting "## 3" or containing "Design") and
  Build steps (a heading containing "Build steps") must have content besides HTML comments and blank
  lines; Build steps needs at least one table row (or numbered item) whose step text is not empty.
- Template (`skills/bootstrap/templates/docs/proposals/TEMPLATE.md`): `accepted-by:` and `accepted:`
  front-matter lines, commented, empty. Mirror it in this repo's docs/proposals/TEMPLATE.md.
- Add `proposals.py` and `tests/test_proposals.py` to the `records` unit in .claude/review/units.json.
- README: a row for `discipline proposals list · accept` in the command table (the test that pins the
  table to the CLI requires it); the full docs are task 05.

## Tests

<!-- How this task proves it works: the acceptance tests (named in `acceptance:`, which must exist and
change with the task), and the kinds it needs: property or fuzz tests for parsers, conversions and
invariants; tests against the real service for code that talks to one (E5); a regression test that
fails without the fix. `discipline tasks built` refuses code changed without a test, unless waived
with the reason (`--no-tests "<reason>"`). -->
tests/test_proposals.py: front-matter edits round-trip (body unchanged byte for byte, other fields
kept, comments kept); each refusal (accepted, building, built, dropped, missing file, thin proposal);
several --by; the Q-a line with and without unanswered questions; the structure check over the empty
template, each required section empty in turn, a Build steps table with only an empty row, and a
filled proposal (this repository's built proposals pass).

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->
- `proposals.py` (`list`, `accept`, `structure`, `all_proposals` for task 02), wired into `cli.py`;
  SPEC §6.5; decision 2026-12-16-proposals-accept-edits-the-front-matter-line-by-line-keeping.md.
- Conventions: the Q-a line is a bullet (`- Accepted by …`), as this repository's answers are; a
  proposal without "Q-a." gets the section before "Built"; the printed commit uses `--trailer` and
  shell quoting; ranges `Qa to Qb` / `Qa-Qb` count as mentioning every number between; the
  template's new fields go after `date:`.
