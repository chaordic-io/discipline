---
title: 'The run graph bounds growth along the chain of expansions, and logs each change as one event line'
date: 2026-12-31
kind: technical              # product | technical
decided-by: agent            # agent | together | people
people: []                   # who decided (names or roles); empty when an agent decided alone
area: [build]                # one or two of the spec's areas, e.g. invoicing
spec: ["6.9"]                # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_graph.py, plugins/discipline/tests/test_runs.py] # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: dag-runner/01          # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

Task dag-runner/01 builds the graph whose growth must stay bounded and acyclic (docs/proposals/dag-runner.md
§3.2) and the event log it is rebuilt from after a crash at any event. How a bound is counted, and how a
change is written so a crash can't leave half of it, were left to the build.

## Decision

- **A bound per expansion kind, counted along the chain.** The graph is given a bound for each expansion
  kind (`repair: 1`, `delta: 2`, ...); an expansion of a kind with no bound is refused. An expansion by a
  parent is refused when the parent's own expansions of that kind plus those of the kind along the chain
  of expansions that added the parent reach the bound. A repair therefore can't add a repair of its own,
  and a delta pass added by a delta pass counts towards `maxDelta`: every chain is at most the sum of the
  bounds long and every node makes a bounded number of expansions, so the graph is finite. An expansion
  counts once, however many nodes it adds (a slice adds a task's whole sub-graph).
- **Every change is checked whole, then made:** a refused change (a cycle, a bound, an unknown node)
  leaves the graph as it was, and the run records nothing for it.
- **One event line per change:** an expansion's nodes and edges are one `added` line; a node that grows
  as it ends (a failed verification adding its repair) writes its expansion inside its `finished` line,
  so a crash never records the end without the growth. A torn line is skipped and the next append starts
  on a fresh line.

## Alternatives turned down

- **Counting each parent's expansions only:** a repair could add a repair, and so on; growth would be
  bounded per node but not overall.
- **Counting against the original node at the root of a chain:** all repairs in every task a slicer added
  would count against the slicer.
- **Counting nodes instead of expansions:** a slice's bound would depend on how many nodes each task's
  sub-graph has.
- **One `added` line per node, and growth separate from `finished`:** a crash between lines leaves half an
  expansion, or a finished verification without its repair, which a resume can't tell from a decision
  not to repair.
