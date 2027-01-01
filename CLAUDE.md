# discipline

**Starting a new session?** Read `.agents/README.md` first. It covers the shared status, your branch's
work file (`discipline work`: its continuation point), the team's preferences, how we work and
environment quirks. Keep the work file's continuation point current after every step, and
`.agents/STATUS.md` current when something shared changes. Before starting a step that edits files,
write it and the files it touches under "In progress" in the work file; set it back to "nothing" when
the step is done. (The discipline plugin shows a new session the continuation point and any
unfinished step, and asks for the work file to be updated when code changed after it.)

discipline is a Claude Code plugin, with a standard-library Python CLI, that gives coding agents a
dependable working method: spec first, one deterministic gate, an incremental multi-agent review loop,
tasks and assumptions, and handover files. It is for teams who let agents work unattended for long
stretches. **This repository is the master copy of the plugin, and it is developed with the plugin
itself**: the method you follow here is the one you are changing, so a change to a skill, a template or
the workflow applies to this repository too once it is in. Users' repositories depend on its file
formats and commands across versions: every breaking change needs a migration note in `CHANGELOG.md`.
Why it exists (the problem, the users, what success looks like, the non-goals) is section 0 of
`docs/SPEC.md`; read it before any judgement call no rule settles. The specification is in `docs/SPEC.md`. Read the relevant section before you change behaviour, and
update the spec when behaviour changes. When a change comes from user feedback or a product decision,
or settles a technical question someone could revisit (a dependency, a store, a boundary, a pattern, an
approach abandoned), also add a decision (`discipline decisions new "<title>" --kind product|technical
--by agent|together|people`, a file in `docs/decisions/`): what triggered it, who decided, the decision,
the alternatives turned down and what was tried and abandoned, and where it is in the spec. Before
designing, check what was turned down already (`discipline decisions list --area <area>`,
`discipline decisions search <words>`). New features start as a proposal in `docs/proposals/` (template:
`docs/proposals/TEMPLATE.md`) with the user's open questions. Accepting a proposal approves building
it: its build steps become tasks in `docs/tasks/` (`discipline tasks new`), built in the order
`discipline tasks plan` gives, each done once the review loop has reviewed what it changed.

## Layout
- `plugins/discipline/`: the plugin. `src/discipline/` the CLI (standard library only, Python 3.10+);
  `skills/` the guides and bootstrap templates (`skills/bootstrap/templates/` is what `discipline init`
  copies into users' repositories); `agents/` the lens checklists and the read-only reviewer;
  `workflows/review-loop.js` the review loop; `hooks/` the read-only guard and the session hooks;
  `tests/` the tests; `bin/discipline` runs the CLI from the checkout.
- `.claude-plugin/marketplace.json`: the `chaordic` marketplace that lists the plugin.
- `README.md` (the method, for users), `CHANGELOG.md` (each release with its migration notes),
  `Makefile` (the gate), `.github/workflows/check.yml` (CI runs the gate).
- `docs/`, `.agents/`, `.claude/review/`: this repository's own use of the method (its spec, decisions,
  proposals, tasks, assumptions, handover files and review state), not part of the plugin.
- The plugin is loaded from this checkout, never from the marketplace: start sessions with
  `claude --plugin-dir plugins/discipline`, so the hooks, reviewers and workflow are the code being
  changed. No `.claude/settings.json` enables `discipline@chaordic` here, on purpose.

## Commands
- `make check`: the full gate: `make lint` (every module compiles, the workflow scripts parse), `make
  test` (the unit tests), `make discipline` (`discipline check` from this checkout) and `make validate`
  (the plugin and marketplace manifests, where the `claude` CLI is installed). It must pass before any
  work is called done, and before every commit.
- `make test` runs the plugin's and bench/'s tests through `.github/run_tests.py`: one process per test
  module, at most min(cores, 8) at once, the slowest first; failing modules' output in full, then a
  summary. `make test-serial` runs them the old way, one `unittest discover` per suite, for debugging
  an interaction between tests (not part of the gate).
- One test module: `cd plugins/discipline && python3 -m unittest tests.test_tasks`, or
  `python3 .github/run_tests.py plugins/discipline/tests/test_tasks.py`.
- The CLI from the checkout: `plugins/discipline/bin/discipline <command>`.
- Releasing: `plugin.json`, `src/discipline/__init__.py`, `CHANGELOG.md` (a dated heading) and the
  README pin lines carry the same version as the tag. Pushing a `v*` tag runs
  `.github/workflows/release.yml`: `.github/release.py <tag>` checks all that and prints the
  CHANGELOG section, and a draft release with those notes waits for the maintainer to publish it
  (`check.yml` gates the tag, as every push).

## Non-negotiable rules
The short, binding form of how we build. The reasoning, and the engineering principles these come from
(E1–E10), are in /discipline:engineering (or `discipline doc engineering`), and this project's own in
`.agents/ENGINEERING.md`; cite the E-number when a decision or finding rests on one. How we work (the
request loop, verification, delegation, handover) is /discipline:working.
- **Check, then ask; never assume silently.** Before asking the user, look for an existing answer
  (`discipline decisions search <words>`, the spec, the proposals, STATUS.md) and apply it, citing it.
  Agents decide only technical, reversible choices invisible to users, and record them. The user decides
  anything user-visible, money, permissions, data, legal, cost, external commitments, and anything hard
  to undo. Deciding is theirs, but work doesn't wait for it: where an accepted proposal's build (or the
  review loop) meets a question the spec doesn't settle, build the recommended option and list it in
  `docs/assumptions/<proposal>.md` (`discipline assumptions add`), a checklist people answer by ticking;
  mark the spec text `(assumed <YYYY-MM-DD>, not confirmed; docs/assumptions/<proposal>.md#aN)`, never
  as settled. Only a question whose wrong answer would change the direction of the product or of a large
  piece of work, or destroy what can't be recovered, is `--blocking` (a very high bar; wording,
  defaults and anything that can be changed or removed later never are). Answers are processed into
  decisions, and into tasks when they ask for a change (`discipline assumptions settle`).
- **Never commit broken code.** Whoever commits, a commit compiles, lints clean and passes its tests (the
  gate, on exactly what is committed). Who may commit and push is in `.agents/WORKING.md`.
- **Tests for everything.** Every new function or endpoint gets tests in the same change.
  - Parsers (front matter, checklists, globs) get tests over the tricky inputs, and round-trip tests
    where something is written and read back; no third-party test libraries (the plugin has no
    dependencies).
  - Code that runs git is tested against real git repositories in temporary folders (`tests/test_team.py`
    `Repo`), never mocked, and never against this repository: a test that writes outside its temporary
    folder is a bug. (E5)
  - Every bug fix gets a regression test that fails without the fix.
  - Fix the code, not the tests: an existing test's expected value changes, or a test is loosened,
    skipped or deleted, only when the spec or a decision says the old expectation was wrong, cited in
    the test.
- **Every failure is ours.** A red gate, a flaky test, a stray error or warning is investigated to its
  root cause and fixed with a regression test, whether this change caused it or not. Re-running until
  green is not a fix; "unrelated" and "pre-existing" are not reasons.
- **Quiet, safe hooks.** The plugin's hooks run in users' sessions: they never break a session (any
  error lets the call through), print nothing unless they have something to say, and stay fast.
- **Prompts are code (E10).** The skills, lens checklists and workflow prompts drive agents in users'
  repositories. Change them as carefully as code: say in the change what behaviour it changes, keep the
  skills, templates, README and CHANGELOG consistent with each other and with the CLI, and never let a
  prompt claim a command or flag that doesn't exist. Eval sets for the prompts are planned work.
- **Strict lint.** Don't add lint suppressions without a specific reason in a trailing comment. Never
  weaken the lint configs to make code pass.
- **Claims match the code.** User-facing copy (marketing pages, docs, help texts) claims only what is
  built, and tests pin the claims to the code where they can.
- **Users' repositories are someone else's.** `discipline init` and every command never overwrite or
  delete what a user wrote; a change to a file format, a command or a template is either backward
  compatible or comes with a migration note in `CHANGELOG.md` that `/discipline:upgrade` can apply.
- **Generic in the plugin, specific in the project.** Nothing about one product, stack or team goes into
  the plugin; a lesson that holds in any project goes into `/discipline:working`.

## Build loop
`/discipline:build-loop` builds the tasks of accepted proposals unattended: plan, build each task with a
builder confined to its paths, verify (`discipline tasks built --strict`), list the builders'
assumptions, review, and commit (`commits.by` is `agent` here). Answered assumptions are processed before
each round (`/discipline:answers`). Agents commit, the maintainer pushes (`commits.push` is `user`).
- **Batches:** `build.batch` is 3 tasks here, to try batching before recommending it (docs/proposals/gate-speed.md
  §Q-a 3); in effect since 2026-12-17 with this repository's `affectedGate`, `.github/affected.py` (tests chosen from
  the import graph; the gate's own definition and the CLI's entry points run the full gate).
- **Standing permission:** agents start the build loop on their own, without asking, whenever tasks
  of accepted proposals are ready (given by the maintainer on 2026-12-16, towards bounded autonomy).
  The bounds stay: only accepted proposals are built, agents commit and the maintainer pushes, and the
  loop's stops (a failing gate after its repair, an incomplete review) wait for a person.

## Review loop
Run `/discipline:review-loop` at the end of each phase or sizeable feature, or as a periodic
sweep. It is incremental and cheap when little has changed:
- **Standing permission:** agents run the review loop on their own, without asking, at the end of each
  phase or sizeable feature, and run the full gate after it, with the default 8 units per run and no
  usage stop. Given by the user on 2026-12-01.
- **Who answers review questions and assumptions:** the maintainer (`.agents/USER.md`).
- **Branches:** review on the branch before its pull request; CI runs the gate on every pull request.
  The ledger, history, trees and runs log in `.claude/review/` are committed and merge by keeping both sides.
- **Units and lenses:** `.claude/review/units.yaml` splits the repo into units, each with the lenses
  that apply to it. Which lenses exist at all follows from `.agents/profile.yaml`
  (`discipline lenses show`); after changing the profile, run `discipline lenses apply` and add
  any new lens to the units where it applies. A unit's `context` lists files outside it that also make
  a lens stale (the API contract for the contracts lens).
- **Ledger:** `.claude/review/ledger.jsonl` records the content hashes each (unit, lens) pair was
  reviewed at, so only stale pairs are reviewed, never-reviewed ones first, up to `maxUnits` per run
  (default 8).
- **Diff reviews:** a changed unit is reviewed as a diff against the tree it was last marked at
  (pinned under `refs/review/trees/`, recovered from a matching commit if lost).
- **Questions become assumptions:** where the spec, `docs/decisions/` and the proposals don't settle a
  behaviour, a reviewer raises a question with options and a recommendation; the fixer builds the
  recommendation and the loop lists it in `docs/assumptions/<proposal>.md` for people to confirm or
  change by ticking. Only blocking questions (a very high bar) get nothing built. Answers are processed
  with `discipline assumptions settle`, which also closes the review question.
- **Each run:** one read-only reviewer per unit applies every pending lens; one skeptic per unit
  verifies its findings (a refuted critical or high security or supply-chain finding gets a second,
  independent verifier); a check confirms the read-only phases changed nothing; one fixer handles all
  confirmed findings and runs lint plus the affected tests; a reviewer then checks only the fixer's
  diff. Outcomes go to `.claude/review/history.jsonl`.
- **Why this changed:** reviewers, skeptics and the delta reviewer get the reason for each change in
  their units (`discipline review context <unit>`), and the checks that judge a change are read from
  before it (`docs/SPEC.md` §6.2, §6.3).
- **Run the full gate yourself after the loop.**
- **No repeats:** reviewers see every earlier finding in their unit (`discipline review show <unit>`); a
  finding is rejected only with a written reason.
- **Usage guard (opt-in):** `stopAt: <weekly %>` and/or `stopAt5h: <5-hour %>` stop gracefully at
  that usage.
- **Progress:** `discipline review status`. When you add a directory, add it to a unit;
  the gate fails on uncovered files, and on units that disagree with the profile.
