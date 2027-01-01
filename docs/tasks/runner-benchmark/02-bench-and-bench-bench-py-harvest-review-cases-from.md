---
title: 'bench/ and bench/bench.py harvest: review cases from history.jsonl and refs/review/trees/, known non-issues, the stratified seeded sample; bench/ tests in the gate'
proposal: docs/proposals/runner-benchmark.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [bench/, Makefile, .github/affected.py, .claude/review/project.yaml, .claude/review/units.yaml] # the paths this task changes; nobody else edits them meanwhile
depends-on: []               # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
alone: yes                   # yes: committed in a batch of its own (migrations, shared configuration, the gate)
spec: []                     # the docs/SPEC.md section(s)
acceptance: [bench/tests/]   # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
started: '2027-01-01T12:12:03.680Z'
base: 69d37416a73bac06a3aeb333adf2f043705a4998
built: '2027-01-01T12:35:11.167Z'
built-tree: dfe29bc6021b165171db8637ecc09621195d67c4
units: [bench, packaging]
blocked-by:
---

## Brief

docs/proposals/runner-benchmark.md §3.3 and build step 2. A new top-level `bench/` (this repository's
evidence, not the plugin; standard library only, Python 3.10+): `bench/bench.py harvest` reads
`.claude/review/history.jsonl` and the trees pinned under `refs/review/trees/`, and writes case files: a
fixed finding whose reviewed tree is reachable becomes a case (the tree before the fix, unit, lens,
file, line, kind); refuted findings become known non-issues; cases whose unit no longer exists are
skipped and counted. `harvest --sample N --seed S` draws a sample stratified by lens. Add `bench/`'s
tests to `make test` (and to `.github/affected.py` so a change in bench/ runs them), and cover
`bench/` in a review unit (`discipline review cover`).

## Tests

bench/tests/ against real git repositories in temporary folders with seeded review histories (the
`Repo` pattern of plugins/discipline/tests/test_team.py), never this repository: fixed → case, refuted →
non-issue, unreachable tree and missing unit skipped and counted, the sample's strata and its
determinism for one seed. The gate runs them.

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->

- `bench/bench.py harvest [--root] [--out] [--sample N --seed S] [--json]` writes `cases.jsonl`,
  `non-issues.jsonl`, `sample.jsonl` (with a sample) and `harvest.json` (counts, skips by why, the
  sample's strata) into `--out`, default `bench/cases/`; nothing is harvested into the repository by
  this task. Case ids are stable (a hash of unit, lens, file, title and tree).
- Findings are read through the plugin's library (decision
  docs/decisions/2027-01-01-bench-reads-the-review-records-through-the-plugin-s-library-.md); the tree is
  the first row's `run`, reachable only when pinned under `refs/review/trees/`.
- Assumed (reported to the loop): the sample gives every lens one case, then the rest in proportion
  (largest remainder); non-issues are skipped by the same rules as cases; a case whose unit lost its lens
  is skipped too (`missingLens`); a fixer's rejection (`fixer: …`) is neither a case nor a non-issue.
- `make test` runs `bench/`'s tests and `make lint` compiles `bench/`; `.github/affected.py` runs them
  when `bench/` or a CLI module it imports changes (`bench_affected`).
- Not done: covering `bench/` in a review unit. `discipline review cover` refuses it because `bench/` is
  outside the units' `roots`, and `.claude/review/units.yaml` is not among this task's paths.
