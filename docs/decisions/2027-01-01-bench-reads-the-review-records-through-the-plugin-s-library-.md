---
title: 'bench/ reads the review records through the plugin''s library from the checkout'
date: 2027-01-01
kind: technical              # product | technical
decided-by: agent            # agent | together | people
people: []                   # who decided (names or roles); empty when an agent decided alone
area: [review]               # one or two of the spec's areas, e.g. invoicing
spec: []                     # the docs/SPEC.md section(s)
tests: [bench/tests/test_harvest.py]  # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: runner-benchmark/02    # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

Task runner-benchmark/02 (docs/proposals/runner-benchmark.md §3.3): `bench/bench.py harvest` has to say
which findings in `.claude/review/history.jsonl` were fixed and which were refuted, and of what kind.
The plugin already answers those questions for `discipline retro` (`signals.outcomes`, `signals.category`,
`review.is_question`, `review.finding_kind`), and reads `units.yaml` (`config.load`).

## Decision

`bench/bench.py` imports `discipline` from `plugins/discipline/src` of the same checkout (a `sys.path`
entry) and uses those functions and `config.load("units", root)`, so the benchmark and `discipline
retro` agree on what a finding is (one per unit, file and title), what was fixed and what was refuted
(a rejection whose reason starts `fixer:` is neither). The tree a case is at is its first row's `run`
(the tree it was raised on), as `signals.escaped_findings` places a finding; a tree counts as reachable
only when it is pinned under `refs/review/trees/`. `.github/affected.py` runs `bench/`'s tests when a
file under `bench/` or a CLI module it imports (transitively) changes (`bench_affected`).

## Alternatives turned down

- **Re-implementing the history's semantics in `bench/`:** a second copy of "fixed", "refuted" and
  "kind" that can drift from the plugin's, and a YAML reader of its own; turned down (duplication).
- **Calling the CLI (`discipline review show`, `retro --json`) and parsing its output:** those print
  counts and summaries, not each finding's first row and tree; would need a new plugin command for this
  repository's evidence, which the proposal keeps out of the plugin.
- **Counting any tree object that still exists as reachable:** an unpinned tree is an unreferenced
  object `git gc` may prune at any time, so a harvest would not be repeatable; only pinned trees count.
