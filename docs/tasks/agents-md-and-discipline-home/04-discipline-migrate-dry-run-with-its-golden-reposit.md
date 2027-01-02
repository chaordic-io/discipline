---
title: 'discipline migrate [--dry-run] with its golden repositories'
proposal: docs/proposals/agents-md-and-discipline-home.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/src/discipline/migrate.py, plugins/discipline/src/discipline/cli.py, plugins/discipline/tests/test_migrate.py, README.md, plugins/discipline/README.md] # the paths this task changes; nobody else edits them meanwhile
depends-on: [agents-md-and-discipline-home/03] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [§5]                   # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_migrate.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
started: '2027-01-02T03:02:30.026Z'
base: 9a9ad431a6e69098472b4cd4ee9d15efdce9b448
built: '2027-01-02T03:33:17.943Z'
built-tree: f85a9bccd9168fff6b36b2dc68bd2e32ab1c1032
units: [cli, method, records]
blocked-by:
widened: [README.md, plugins/discipline/README.md] # the paths the build loop added to `owns` (`discipline build widen`): once per task
---

## Brief

Proposal §3.4, §6 step 4. `discipline migrate [--dry-run]`, in the order §3.4 gives: refuse while a run
is live or the files to move have uncommitted changes (exit 2); `config migrate`; `git mv` of each
location whose new place is free; `CLAUDE.md` moved to `AGENTS.md` with `git mv` and a new importing
`CLAUDE.md` when there is no `AGENTS.md`, else neither touched and the merge printed (exit 1); the
discipline lines of `.gitignore`/`.gitattributes` moved to the new paths (only init's lines); the units'
globs naming old paths rewritten with `yamlconf`'s checked edits; the result read back and the commit
to make printed. Commits nothing. Exit 0 on the new layout. Done: golden repositories (v0.8.1's init
layout, a JSON one, one with AGENTS.md, one with a live run, one with uncommitted changes), each with
--dry-run (nothing changes) and for real (`git log --follow` finds old commits; the records still
merge by union after a two-branch merge); a second run does nothing.

<!-- What to build, precisely enough for an agent that knows nothing else: the proposal's build step,
the spec sections and decisions it rests on, and what done looks like (the acceptance tests). -->

## Tests

<!-- How this task proves it works: the acceptance tests (named in `acceptance:`, which must exist and
change with the task), and the kinds it needs: property or fuzz tests for parsers, conversions and
invariants; tests against the real service for code that talks to one (E5); a regression test that
fails without the fix. `discipline tasks built` refuses code changed without a test, unless waived
with the reason (`--no-tests "<reason>"`). -->

## Built

- `plugins/discipline/src/discipline/migrate.py` (`discipline migrate [--dry-run]`, in `cli.COMMANDS`), SPEC §5
  "`discipline migrate`", decision 2027-01-02-discipline-migrate-plans-every-step-before-refusing-and-stag.
- Tests: `plugins/discipline/tests/test_migrate.py`: the golden repositories (init's old layout, v0.8.1's JSON
  configs, an AGENTS.md already there, a live run and a review in progress, uncommitted changes), each with
  `--dry-run` (the working tree and the index byte for byte unchanged) and for real (`git log --follow` on the
  ledger and AGENTS.md, a two-branch merge of the ledger by union), run twice; what is left for a person (a
  person's ignore line, a taken new place, a glob list with a comment); CRLF kept; `moved_glob`'s tricky inputs.
- Conventions and assumptions (listed by the loop): the golden v0.8.1 repository is made by today's init on the
  old layout, not from the tag; the build scratch is moved, not left; the uncommitted-changes refusal covers only
  the files it moves or edits; the run in `DISCIPLINE_RUN` doesn't count as live; it stages what it changed;
  `AGENTS.md` keeps all of the moved `CLAUDE.md`; an old init line whose new line is there is dropped.

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->

- Paths widened by the build loop: README.md, plugins/discipline/README.md (README.md: test_plugin.FeedbackLoopDocsTest.test_the_command_table_names_every_command_and_subcommand requires a row for `discipline migrate [--dry-run]` in the README's command table (beside `discipline config migrate`), now that `migrate` is in cli.COMMANDS.; plugins/discipline/README.md: test_plugin.TasksCoverTheirFilesDocsTest.test_the_plugin_readme_lists_exactly_the_cli_s_commands requires `migrate` in the list after "`discipline help` lists the commands:".); listed as docs/assumptions/agents-md-and-discipline-home.md#a19; agents-md-and-discipline-home/05 ordered after it.

- `plugins/discipline/src/discipline/migrate.py` added to review unit records as `plugins/discipline/src/discipline/migrate.py` (25 of 42 covered files in plugins/discipline/src/discipline/ are in records; by `discipline tasks built`)
- `plugins/discipline/tests/test_migrate.py` added to review unit records as `plugins/discipline/tests/test_migrate.py` (40 of 57 covered files in plugins/discipline/tests/ are in records; by `discipline tasks built`)
