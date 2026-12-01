---
title: Working method set up with discipline 0.6.0
date: 2026-12-01
kind: technical              # product | technical
decided-by: together         # agent | together | people
people: [maintainer]         # who decided (names or roles); empty when an agent decided alone
area: [method]               # one or two of the spec's areas, e.g. invoicing
spec: []                     # the docs/SPEC.md section(s)
tests: []                    # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
---

## Trigger

The maintainer asked to apply the plugin's own review loop to the 0.6.0 changes ("meta improvement",
2026-12-01) and agreed to set the repository up on discipline itself rather than run a one-off review.

## Decision

- **Profile:** kinds `cli`, `library`; English; interfaces `published-library` (users' repositories
  depend on the CLI and the file formats across versions); performance `minor`; no sensitive data of its
  own; no spec rules; `ai: []` with the **ai lens switched on by override** (the skills, checklists and
  workflow prompts drive agents).
- **Lenses on:** security, behaviour, tests, architecture, duplication, simplicity, supply-chain,
  contracts, ai. **Off:** performance (minor), localisation (no user interface).
- **Units:** review-loop, gate, records, cli, method (skills, README, CHANGELOG), packaging. The code
  units' contracts lens also goes stale when `CHANGELOG.md` changes (migration notes).
- **Stack:** unchanged (Python 3.10+ standard library, a JavaScript workflow, Markdown); E11 standard
  library only, E12 hooks never break a session, E13 formats are contracts (`.agents/ENGINEERING.md`).
- **Gate:** `make check` (compile and workflow parse, unit tests, `discipline check` from this checkout,
  `claude plugin validate` where available); CI runs it on every push and pull request
  (`.github/workflows/check.yml`, `actions/checkout` pinned by commit).
- **The plugin is loaded from the checkout** (`claude --plugin-dir plugins/discipline`), not the
  marketplace, so the review loop is always the code being changed.
- **Existing code:** baselined at the last commit (0.5.0, in use since 2026-11-16), taken from a
  temporary detached checkout so the uncommitted 0.6.0 changes are reviewed as changes.
- **Working:** agents commit as the user (no `Co-Authored-By`), the user pushes, never a commit that
  fails the gate; the review loop runs without asking (8 units per run, no usage stop).
- `CHANGELOG.md` stays the release log; `.agents/HISTORY.md` starts today.

## Alternatives turned down

- **A one-off review workflow** instead of setting up: reviews this change once and leaves nothing
  behind; this setup also tests 0.6.0 end to end. (Its one advantage, a reviewer independent of the
  changed workflow, is kept in mind when reading the first run.)
- **Enabling `discipline@chaordic` from the marketplace in `.claude/settings.json`:** the released
  version would review unreleased changes.
- **`ai: ["agentic"]`:** the gate would require an eval set for every prompt from day one.
- **Baselining the working tree:** would have accepted the 0.6.0 changes unreviewed.
