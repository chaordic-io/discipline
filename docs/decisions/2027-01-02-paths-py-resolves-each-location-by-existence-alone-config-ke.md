---
title: paths.py resolves each location by existence alone; config keeps CONFIGS as the pre-0.9 bases beside PLACES
date: 2027-01-02
kind: technical              # product | technical
decided-by: agent            # agent | together | people
people: []                   # who decided (names or roles); empty when an agent decided alone
area: [build]                # one or two of the spec's areas, e.g. invoicing
spec: [§5]                   # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_paths.py]
superseded-by:               # set later: the file of the decision that replaced it
from: agents-md-and-discipline-home/01
---

## Trigger

Building step 1 of docs/proposals/agents-md-and-discipline-home.md (§3.1): one table of locations, the
new-then-old fallback, and `config.CONFIGS` built from it, while the hooks, `init` and the other readers
still name the old places until later steps.

## Decision

- `paths.LOCATIONS` maps each name to a `Location(new, old, kind)`, kind being `file`, `dir` or `config`
  (a config exists when its `.yaml` or `.json` file does). `paths.rel`/`paths.get` look at each location on
  its own: new if it exists, else old if it exists, else new. Nothing in `paths` parses, creates or moves.
- `config.PLACES` holds each config's (new, old) bases from the table; `config.names(name, root)` resolves
  through `paths.rel`, and `load_at` looks for the new place in the tree first, then the old one.
  `config.CONFIGS` stays a name-to-base dict holding the pre-0.9 bases, because the guard hook's copy
  (`readonly_guard.CONFIG_BASES`) is pinned equal to it and moves in step 5.
- `config.alike` keeps pairing a config's `.yaml` and `.json` names in the same place (as the guard's
  `config_alike` does); `config.of` knows both places.
- The both-places problem is a PROBLEM issue (section "layout") from `config.report`, so `discipline
  check` fails on it without `check.py` changing and the rest of the check still runs. It applies to the
  configs and the review records; an old `.claude/review/` holding only the old configs is not a second
  place for the records.

## Alternatives turned down

- **"Neither" following the repository's layout** (a missing config in an otherwise old repository written
  to the old place): keeps one repository on one layout, but the proposal says "else the new one", and
  a per-repository layout guess is a second rule to keep in step with the table (E2).
- **`CONFIGS` holding the new bases now:** the hook's pinned copy would disagree until step 5, and
  `CONFIGS` alone can't say which place is in use without a root.
- **Both places an error (`ConfigError`) that stops `discipline check`:** the readers can still work (they
  read the new place), so a problem that fails the check but lets the rest of it run says more.
- **`alike` returning all four names (both places):** a wider ownership change than this step needs, and
  it would disagree with the guard's copy.

## Conventions taken during the build

- `CLAUDE.md` beside `AGENTS.md` and the build scratch in both places are not problems (`BOTH_ALLOWED`).
