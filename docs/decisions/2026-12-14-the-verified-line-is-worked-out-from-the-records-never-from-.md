---
title: 'The Verified line is worked out from the records, never from what an agent says ran'
date: 2026-12-14
kind: technical              # product | technical
decided-by: agent            # agent | together | people
people: []                   # who decided (names or roles); empty when an agent decided alone
area: [build]                # one or two of the spec's areas, e.g. invoicing
spec: [6.1]                  # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_build.py, plugins/discipline/tests/test_check.py, plugins/discipline/tests/test_trace.py]                     # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: gate-speed/11          # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

Task gate-speed/11 (docs/proposals/gate-speed.md §3.8): "We stamp each commit with how it was
verified. The stamp even includes 'none'" (Osmani). The line must say what actually ran on the
committed tree.

## Decision

The `Verified:` line is computed by the CLI from what the tools themselves recorded, never passed in by
the build loop or an agent:
- `discipline build commit`: `gate` / `gate (cached)` from the gate it ran or reused in that same call;
  `review` only with `--reviewed` (which refuses unless every task's units were reviewed since it was
  built); `affected` when the latest passing `verify` gate line in `.claude/review/runs.jsonl` of any
  of its tasks, since the task started, has scope `affected`.
- `discipline build stamp`: the gate cache (`.claude/review/gate.jsonl`) keyed by the code tree of the
  working tree for `gate` and `affected`, and the review ledger at the current unit hashes for `review`.
  It runs nothing.
- Reading the line uses git's own trailer parsing (`%(trailers:key=Verified)`, case-insensitive key)
  and one parser for the value (`trace.parse_verified`), shared by `discipline check`, `trace` and
  `retro`.

## Alternatives turned down

- **A `--verified` flag on `build commit` that the loop fills in**: the loop (or an agent) could claim a
  check that didn't run; "claims match the code".
- **A field in each task's front matter recording how it was verified**: a new file-format field
  needing a migration note, when the runs log already records each verification's scope.
- **`stamp` running the gate itself**: the brief says it runs nothing; a person runs `discipline gate`
  first, and the stamp then reports that pass.
- **Parsing the line from the message body with a regex**: git already finds trailers (last paragraph,
  any key case, spaces around the separator); a second parser would disagree with it on edge cases.

## Conventions taken during the build

- With `--none "<reason>"` while the records show checks ran, `stamp` names the checks and notes on
  standard error that the reason wasn't used.
- A cached affected pass isn't logged in the runs log, so a task whose only affected verification was
  reused from the cache isn't seen as `affected`; its earlier run of the same check usually is.
