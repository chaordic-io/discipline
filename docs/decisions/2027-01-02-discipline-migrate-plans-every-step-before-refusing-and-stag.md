---
title: 'discipline migrate plans every step before refusing, and stages what it moves'
date: 2027-01-02
kind: technical              # product | technical
decided-by: agent            # agent | together | people
people: []                   # who decided (names or roles); empty when an agent decided alone
area: [method]               # one or two of the spec's areas, e.g. invoicing
spec: [§5]                   # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_migrate.py] # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: docs/proposals/agents-md-and-discipline-home.md # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

Building `discipline migrate` (task agents-md-and-discipline-home/04, proposal §3.4): the proposal gives
the steps and their order, but not how the refusal knows which files "it would move", how files git
doesn't track are moved, or what the command leaves in the index.

## Decision

- **A plan first.** `migrate.py` works out every move, the instruction-file step, the ignore and attribute
  lines and the glob rewrites without writing anything (`_plan`). The refusal for uncommitted changes
  checks exactly the files that plan names, plus the JSON configs `config migrate` would convert. So
  `--dry-run` and the real run print the same lines, changes elsewhere never refuse, and a second run
  (nothing planned) neither refuses nor changes anything. After `config migrate` converts for real, the
  plan is worked out again, so the YAML files it wrote are the ones that move.
- **Moves file by file:** `git mv` for each tracked file, a plain rename for untracked ones (the per-run
  scratch, the build scratch, a YAML file `config migrate` just wrote). The old folders it empties are
  removed, never one with a file in it. A new place counts as free when nothing is there or it is an
  empty folder (a fresh `init` leaves `.discipline/review/` empty).
- **Live means:** another run's claims (`worktrees.claims`), a DAG run whose process runs and hasn't
  finished, or a review run in progress (`review.plans_in_progress` on the records folder's `run.json`).
  The run named by `DISCIPLINE_RUN` is the one the command works for, and doesn't count.
- **It stages what it changed.** The `git mv`s stage themselves; the new `CLAUDE.md`, the edited
  `.gitignore`, `.gitattributes` and units file, and the converted configs are added. So the commit it
  prints is a plain commit with a message; changes staged before it are named, since that commit would
  take them along.
- **Globs:** only a glob that starts with an old place is rewritten, with a config's old path matched
  before the records folder's (`moved_glob`). Each changed list goes through one `yamlconf.set` (the
  checked edit), and a list it refuses is listed for a person.

## Alternatives turned down

- **Refuse on any uncommitted change in the repository:** simpler, but a person with unrelated work in
  progress couldn't migrate, and a second run right after the first (the move not committed yet) would
  refuse on its own output.
- **One `git mv` of the whole `.claude/review/` folder:** one command, but the configs inside it go to
  `.discipline/`, not `.discipline/review/`, and git refuses a destination that exists (the empty
  `.discipline/review/` init makes).
- **Leave the index alone and print the adds too:** `git mv` stages its renames anyway, so the index would
  be half staged; staging the rest keeps it consistent.
- **Print a commit limited to its paths:** a pathspec commit can't name an untracked file, and the YAML
  files `config migrate` writes are untracked until added.
- **Build the golden v0.8.1 repository from the `v0.8.1` tag's templates:** tests never read this
  repository, and CI's checkout may not have the tags. The old layout is what today's `init` writes with
  `layout_=init.OLD`, and v0.8.1's JSON configs are made from it with `test_team.as_json`.
