# Changelog

Each release lists what changed and, under **Migration**, what a repository set up with the previous
version has to do (`/discipline:upgrade` walks through it). Versions follow semantic versioning:
a minor release adds without breaking, a major one needs migration steps.

## Unreleased

- **Proposals summarise the request** instead of quoting it whole. The template's "Request (verbatim)"
  becomes "Request": what was asked and why, who asked and when, quoting the user only where their
  words settle the scope or a choice; accepting the proposal confirms that reading. `discipline trace`
  reads either heading.
- **Fix: `discipline build commit` no longer commits other people's new files.** It staged everything
  (`git add -A`), so untracked files the task didn't make (a person's notes, another tool's files) went
  into the task's commit. It now stages changes to tracked files, and new files only under the tasks'
  paths, under the records (`docs/tasks/`, `docs/assumptions/`, `docs/decisions/`, `docs/proposals/`,
  `docs/DECISIONS.md`, `docs/SPEC.md`, `.claude/review/`, `.agents/`), or under `docs/` where the task's
  verification saw them (`discipline tasks built` records the tree it verified as `built-tree:` in the
  task file). It names the new files it left out, and the build workflow logs that line. It refuses to
  commit when a left-out new file is code, since the gate, which runs on the working tree, would pass on a
  tree that isn't the one committed.

### Migration

Nothing has to change: existing proposals keep their "Request (verbatim)" sections. To use the new
section in new proposals, replace it in your `docs/proposals/TEMPLATE.md` with the template's.
Tasks built before this release have no `built-tree:`; their commit keeps only new files under their
paths and the records above, so commit a new `docs/` file such a task wrote yourself.

## 0.6.0 (2026-12-01)

The release that lets agents build unattended: accepted proposals become tasks, a build workflow
builds, verifies and reviews them, open questions are built on and answered in checklists instead of
stopping the work, and every step is traceable from the request to the commit.

- **The build workflow, `/discipline:build-loop`.** Each round it processes answered assumptions,
  plans the tasks that can start (`discipline build plan`), builds each with a builder agent
  (`discipline:builder`) confined to the task's paths, verifies it with `discipline tasks built
  --strict` (one repair attempt), lists the builders' assumptions, runs the review loop over what was
  built, and commits when agents commit. It stops when nothing is ready, a task still fails
  verification, or at the usage or task limit. With `build.concurrency` above 1, tasks whose paths don't
  overlap are built in parallel git worktrees and brought back one at a time as patches.
- **`discipline build plan · prepare · integrate · commit · cleanup`**: the workflow's bookkeeping, also
  usable by hand. `commit` runs the gate first and writes `Task:` and `Proposal:` trailers; it refuses
  while another task's unverified changes are in the tree, and with `--reviewed` while a task's units
  await review. `prepare --resume` confines a repair to the task again. A worktree starts from the
  repository as it is, uncommitted records included.
- **The builder's guard.** The plugin's hook lets `discipline:builder` edit only the task's `owns` and
  `docs/` (from `.claude/build/task.json`), and denies commits, branch changes and the loops' state
  commands. Its shell commands are otherwise not checked, so `tasks built --strict` checks the tree
  afterwards: it refuses changes outside the task's paths, `docs/` and the branch work files, and
  review state for the task's own units; `build integrate` refuses a worktree task when the repository
  itself changed meanwhile.
- **Build-time verification.** `discipline tasks built` now checks a task before marking it built: its
  acceptance tests exist and changed, code didn't change without a test (`--no-tests "<reason>"`
  waives it, recorded in the task), with `--strict` nothing changed outside what it owns, and the
  project's gate passes (it runs `gate` from `.claude/review/project.json`). A failure leaves the task
  `building` and says why. The task template gains a **Tests** section.
- **Tasks: the build steps of accepted proposals, one file each** (`docs/tasks/<proposal>/<NN>-<slug>.md`,
  with `title`, `proposal`, `status`, `owns`, `depends-on`, `exclusive`, `spec`, `acceptance`,
  `tracker`, `from`). Accepting a proposal is the approval to build all of it.
  `discipline tasks new · list · plan · start · built · set`: `plan` names what can start, in queue
  order (proposals oldest first): its proposal is accepted (or the task builds an answer), every task
  it depends on is done, no blocking assumption holds it, no other task or branch owns its paths, and
  no review run is working on its units (the review loop now claims its units while it runs).
- **Done means reviewed.** A built task is done once every lens of every unit it changed has a review
  in the ledger since it was built (a baseline doesn't count; a requeue makes it due again).
- **Assumptions: build the recommendation, raise the question, answer it in a checklist.** Where the
  spec is silent, the builder, or the review loop's fixer, builds the option it recommends and the
  question goes into `docs/assumptions/<proposal>.md`, a Markdown checklist with the built option
  ticked. People answer by ticking whenever it suits them: the question to confirm, another option to
  change it (the agent's tick on the built one may stay), or "Other:" with words, a link to a longer
  answer, or "discuss in chat". `discipline assumptions [list] · add (--json for several) · settle`.
  Only **blocking** questions get nothing built and hold back their task, at a very high bar: the wrong
  answer would change the direction of the product or of a large piece of work, or destroy what can't
  be recovered.
- **One path from answer to work, for both loops.** `/discipline:answers` (also `discipline doc
  answers`) processes answers: a decision, the spec updated, and `settle`, which hands a change to the
  task the question held back or creates a task approved by the answer. The build loop runs it before
  each round; `/loop 30m /discipline:answers` runs it on a schedule. Unattended runs process only
  committed ticks, so git names who answered and a half-finished edit is never acted on.
- **Traceability.** Commits carry `Task:` and `Proposal:` trailers. Decisions record where they came
  from (`from:` a proposal, a task or an assumption; `decisions new --from`, filled in by `settle`), and
  the gate fails on a `from:` that names something that doesn't exist. **`discipline trace <proposal | task | assumption | file>`**
  walks from a file or a request to the decisions, tasks, commits, review outcomes and answers
  (Markdown, or `--json`). The commit settings live in `.claude/review/project.json` `commits`
  (`by`, `granularity`: per task, or per proposal on a branch squash-merged; `since`).
- **The review loop:** builds the recommendation of non-blocking questions and lists them; fixes a
  defect nobody refuted, including one no verifier could judge; asks a silent verifier once more and
  reports one that stays silent as a flake (`verifierFlakes`); records a question whose build was put
  off as `open`, so the next run builds it; claims its units while it runs.
- **Who commits.** Bootstrap offers three commit policies under one fixed rule, never commit code that
  fails the gate: the user commits; agents commit as the user and the user pushes (recommended); agents
  commit and push. Plus the granularity, per task or per proposal.
- **The gate** fails on inconsistent task files (unreadable, unknown status, missing proposal or
  dependency, a cycle, building tasks owning the same paths) and on a decision whose `from:` names
  nothing; it warns about blocked tasks, open and answered assumptions, spec markers that point
  nowhere, and commits since `commits.since` without trailers.
- **Session start** shows the queue and the assumptions waiting: to discuss, answered, open.
  `discipline decisions search` finds tasks too.
- `discipline decisions confirm <file> --people …` records that people agreed to a decision an agent
  recorded alone; `--supersedes <file>` on a new decision replaces one.
- `/discipline:working` gains "Tasks and the queue" (the build loop, commits with trailers, a team
  tracker: no field owned by both sides).

### Migration (from 0.5.x)

Nothing has to change: a repository without `docs/tasks/` works as before.

1. `discipline init` adds `docs/tasks/README.md`, `docs/assumptions/README.md` and `.claude/build/` to
   `.gitignore`. Merge the changed template text by hand where you kept your own: `CLAUDE.md`
   (proposals, the assumptions rule, "Never commit broken code"), `.agents/WORKING.md` "Git" (the fixed
   rule, trailers, then your policy and granularity, dated), the proposal template's "Build steps"
   note, and `docs/decisions/README.md` (who decided, `from:`).
2. `.claude/review/project.json`: `gate` must now be a runnable command (`discipline tasks built` runs
   it). Add `testGlobs` if your tests don't match the defaults, `build` (`concurrency`, `maxTasks`) to
   use the build loop, and `commits` (`by`, `granularity`, `since`) to have the build loop commit and
   the gate check trailers.
3. Existing `(assumed …)` markers in the spec keep working; the gate names each one that points at no
   checklist item: add one with `discipline assumptions add` and put its reference in the marker.
4. Open review questions recorded before 0.6 still hold back tasks in their units; answer them as before
   (`discipline review answer`), or list them in a checklist.
5. Pin `v0.6.0` in the gate and set `"discipline": "0.6.0"` in `.agents/profile.json`.

## 0.5.0 (2026-11-16)

- **Technical decisions are recorded like product ones, with who made them.** Each decision in
  `docs/decisions/` now has YAML front matter: its `title` (no longer repeated as a `# heading`; the
  file name's slug is made from it once and never changes), `kind` (product | technical), `decided-by` (agent alone |
  together, agents and people | people, without an agent), `people`, `area`, `spec`, `tests` and
  `superseded-by`. Its body has sections for the trigger, the decision, the **alternatives turned
  down** and the approaches **tried and abandoned**, each with the reason. `/discipline:working` says which
  technical choices get a decision of their own (a dependency, a store, a boundary, a pattern, a
  protocol, a trade-off, an abandoned approach) and that agents check what was turned down before
  designing. The index shows each decision's kind and who decided it.
- **`discipline decisions new "<title>" --kind K --by B [--people …] [--area …]`** fills the front matter
  in; **`discipline decisions list [--kind] [--by] [--area] [--spec] [--all]`** lists the decisions in force
  (reviewers and verifiers use it instead of grep); **`discipline decisions search`** also searches
  proposals, showing their status, so a dropped proposal is found too; **`discipline decisions
  migrate`** moves decisions and proposals written before 0.5 into front matter.
- **The gate** fails on a decision whose front matter has no `title`, whose `kind` or `decided-by` isn't
  one of the allowed values, whose front matter can't be read, or whose `superseded-by` names a missing file; it warns about a product
  decision made by an agent alone, a decision made with people who aren't named, decisions still in
  the old format, and proposals without a `status`.
- **Architecture lens:** a new checklist item, "decisions still hold": the code follows the technical
  decisions in force, and nothing they turned down or record as abandoned has come back without a new
  decision superseding them.
- **Front matter for records.** Proposals (`title`, `status`: proposal | accepted | building | built |
  dropped, `date`, `area`, `decisions`; the `> **Status:**` line is gone) and work files (`branch`, `started`, `who`, `roadmap`, `owns`) carry it
  too; `discipline work --list` reads it. Work files with the old `- **Who:**` header are still read.
  The front matter is read by a small standard-library parser (`discipline.frontmatter`).

### Migration (from 0.4.x)

1. `discipline decisions migrate` converts every decision and proposal without front matter (a
   decision's or proposal's `# heading` becomes its `title`, a proposal's `> **Status:**` line its
   `status` and `date`) and regenerates the index. Kinds that said "user …" become `product` / `people` with `people: [user]`: replace `user`
   with the names. Those that said "agent …" become `technical` / `agent`. Those it lists as needing it
   get `kind` and `decided-by` filled in by hand (the gate fails until they are).
2. Check each migrated proposal's `status` and fill in its `area`; the gate warns about proposals
   without a `title` and `status`.
3. Merge the template changes into the project's copies: `docs/decisions/README.md`,
   `docs/proposals/TEMPLATE.md`, `.agents/RESUME.md`, and the decision sentence of `CLAUDE.md`'s opening
   paragraph (technical decisions, who decided, check what was turned down before designing).
4. Optionally move each work file's `Who`, `Roadmap item` and `Owns` bullets into front matter (see a
   newly created work file); the old header still works.
5. Pin `v0.5.0` in the gate and set `"discipline": "0.5.0"` in `.agents/profile.json`.

## 0.4.1 (2026-11-09)

- **Version metadata corrected.** The v0.3.0 and v0.4.0 tags were cut with the package and plugin
  manifest still saying 0.2.0, so `discipline --version` reported 0.2.0, `discipline init` stamped
  profiles with 0.2.0 and `discipline check` never suggested an upgrade. Both now say 0.4.1; this
  changelog has the 0.3.0 and 0.4.0 entries (0.3.0's changes had been listed under 0.2.0), and the
  README pins the gate to `v0.4.1`. No code changes.

### Migration (from 0.4.0, or from 0.3.0 or 0.2.0 tags)

1. Apply the migration steps of every release after the version in `.agents/profile.json`'s
   `discipline` field (a profile set up from the v0.3.0 or v0.4.0 tag says 0.2.0; check which steps
   below are already done).
2. Pin `v0.4.1` in the gate and set `"discipline": "0.4.1"` in `.agents/profile.json`.

## 0.4.0 (2026-11-09)

- **Lenses of the project's own.** The profile's new `customLenses` field declares lenses next to the
  built-in ones, {name: {checklist, why, secondOpinion?}}, each with a checklist kept in the repository.
  `discipline lenses new NAME --why R [--checklist PATH] [--second-opinion]` creates one: a checklist
  from the template (by default `.claude/agents/<name>-reviewer.md`, so it also works by hand as a
  project agent), the profile entry and a review-context section. A custom lens runs like a built-in
  one; it is on while declared, and `overrides.remove` turns it off. `discipline review checklist`
  prints a custom lens's checklist; `discipline check` fails when one is missing and warns when a
  custom lens has no review-context section. `secondOpinion` gives its refuted critical/high findings
  a second verifier: the review plan now lists those lenses, and the workflow takes them from it.
- **`discipline review requeue --lens L --reason R [--unit ID ...]`** makes reviewed (unit, lens) pairs
  due again, in full, although their code didn't change, e.g. after a checklist's rules changed. The
  earlier reviews stay in the history; the pairs show as `stale` until reviewed.
- The read-only guard also blocks `discipline review requeue` and `discipline lenses new` for reviewers.

### Migration (from 0.3.0)

None required. Optionally add `"customLenses": {}` to `.agents/profile.json`, so the field is there to
fill in.

## 0.3.0 (2026-11-06)

- **Adopting discipline on an existing project:** bootstrap surveys first (`discipline init
  --survey`: agent instructions, specs, decision records, roadmap notes, the gate and CI, uncommitted
  changes, the size of the code) and asks a batch of adoption questions before copying anything, so
  nothing the team wrote is merged or moved without their answer. `discipline review baseline`
  accepts existing code without reviewing it (shown as `baseline`, never `ok`; naming a unit in a run
  reviews it in full). `decisionsElsewhere` in the profile keeps an existing decision folder where it
  is, linked from the index and searched. Gate checks the existing code fails are ratcheted, fixed as
  planned work or left out, each by the user's choice; never fixed as part of setup.
- **Resuming after a crash:** the work file has an "In progress" section, written before a step that
  edits files and cleared when it is done. A `SessionStart` hook shows every new session the
  continuation point, an unfinished step and the changes newer than the work file; a `Stop` hook asks
  the agent once to update the work file when code changed after it (`DISCIPLINE_STOP_CHECK=0` turns
  it off); `discipline work` and `discipline check` warn about a stale work file.
- **Team preferences start empty:** the `.agents/USER.md` template no longer suggests the plugin
  author's own preferences; it lists the kinds worth asking about, and bootstrap records only what
  the team says.

### Migration (from 0.2.0)

1. Add the "In progress" section to each work file (see the template in `discipline work`'s source
   or a newly created work file), and the "In progress" sentence to `CLAUDE.md`'s opening paragraph.

## 0.2.0 (2026-11-05)

- **New lens, simplicity (always on).** Its rule: don't express a rule, a case or anything else in a
  new way when an existing, adequate composition, abstraction or configuration achieves the same with
  little or no compromise. It looks for superfluous structure, such as pass-through layers,
  interfaces with one implementation, options nobody sets, special cases the general mechanism
  covers, re-built machinery and defensive code for impossible states. It isn't against
  abstraction: each finding must name the existing machinery or composition that expresses the same
  behaviour, and seams the spec, a decision, the roadmap or the review context ask for are left
  alone. Checklist `discipline:simplicity-reviewer`; review-context section `simplicity`.
- **E1** now covers the code as well as the system: "Few moving parts, in the system and in the code".
- **Duplication lens:** prefers an existing helper and proposes a new abstraction only when it
  removes more than it adds.
- **Fix:** the architecture checklist had lost items 1–3 (structure against the spec, layer
  violations, violated invariants) when its placeholders moved to the review context in 0.1.0; they
  are back, and the review context's architecture section now has two fields to fill in: layers, and
  invariants. A test keeps checklist numbering free of gaps.
- **Gate:** `discipline check` warns about a lens that is on but used by no unit.

### Migration (from 0.1.0)

1. `discipline lenses apply` (the gate fails until you do: the profile now turns `simplicity` on),
   then add `simplicity` to the units where code lives (usually every unit except dependency and
   contract-only units). `discipline check` warns until a unit uses it.
2. Add a `## simplicity` section to `.agents/review-context.md`: the seams the project keeps on
   purpose, and the shared machinery to use instead of re-building (see the template).
3. If your review context's `## architecture` section still holds the template's placeholder text,
   which includes the lost checklist items, replace it with your layers and invariants.
4. Pin `v0.2.0` in the gate and set `"discipline": "0.2.0"` in `.agents/profile.json`.

## 0.1.0 (2026-11-05)

First release as a Claude Code plugin (`discipline@chaordic`), replacing the copy-in bootstrap kit.

- **Plugin:** skills `/discipline:bootstrap`, `/discipline:upgrade`, `/discipline:working`,
  `/discipline:engineering`, `/discipline:stack`; the workflow `/discipline:review-loop`; ten reviewer
  agents and the read-only `discipline:review-reader`; a `PreToolUse` hook that blocks the reviewer's
  writes.
- **The `discipline` command** (standard-library Python): `init`, `check`, `review …`, `lenses …`,
  `spec-rules`, `ai-evals`, `handover`, `doc`. Runs from the plugin with no installation; CI runs it
  pinned with `uvx`.
- **Reviewers chosen by the project profile:** security, behaviour, tests, architecture, duplication
  and supply chain always; performance, contracts (API drift), AI and localisation when the profile
  calls for them.
- **Review loop:** incremental by content hash per unit and lens, with lens context (a contract change
  re-queues the contract review of every unit that uses it); second opinion on refuted serious
  security and supply-chain findings; questions for the user instead of guesses; a check that the
  read-only phases wrote nothing; usage guard for the weekly and 5-hour limits;
  the fixer never decides product behaviour (it hands such findings back as questions) and fixes the
  code, not the tests; the tests reviewer and the diff-only re-review flag tests written to pass.
- **Evidence:** every review outcome keeps its scenario, fix, verifier's reasoning and the snapshot of
  the code that was reviewed; `discipline review evidence` reports coverage and findings as Markdown.
- **Gate checks:** review-unit coverage, units ↔ profile, spec rules pinned by tests, AI eval sets with
  their facets per mode, and size budgets for the handover files (warnings).
- **Guides:** engineering principles E1–E10 and stack-selection criteria S1–S7, kept apart.
- **Teams and branches:** each branch keeps its continuation point in `.agents/work/<branch>.md`
  (`discipline work`), with STATUS.md holding only what is shared; one file per decision in
  `docs/decisions/` with a generated index (`discipline decisions`); append-only review state (ledger,
  history, trees) and HISTORY.md merged with git's union driver; spec rule IDs defined twice fail the
  gate; team roles, who answers review questions, and personal preferences in an uncommitted
  `USER.local.md`. `discipline work --list` shows every branch in flight from its own work file (no
  shared table to conflict over); pinned review snapshots are only ever added, so branches sharing a
  clone keep each other's; the working guide covers merges that break what git doesn't see.
- **Check, then ask; never assume silently:** a rule for what agents decide (technical, reversible,
  invisible to users) and what the user decides; `discipline decisions search` before asking anything,
  so settled questions aren't asked again; assumptions marked `(assumed <date>, not confirmed)` in the
  spec, listed by `discipline assumptions` and warned about by the gate; the behaviour reviewer flags
  behaviour nobody wrote down; delegated agents and proposals list their assumptions.
- **Purpose:** the spec opens with section 0 (problem, users, success measures, non-goals); bootstrap asks
  for it, proposals state how they fit it, and the behaviour reviewer raises a question when code works
  against it.

### Migration (from the copy-in kit)

1. Run `discipline init` (the copy step of `/discipline:bootstrap`): it adds the new files
   (`.agents/review-context.md`, `.claude/review/project.json`, `.claude/settings.json` entries) and
   keeps everything that exists.
2. Move `scripts/review/units.json` to `.claude/review/units.json` and turn its `lenses` map into a
   list of lens names; delete `scripts/review/`.
3. Move the workflow's `PROJECT` block into `.claude/review/project.json`, and the `ADAPT` parts of
   `.claude/agents/*.md` into the matching sections of `.agents/review-context.md`; then delete
   `.claude/agents/` (the checklists come from the plugin) and `.claude/workflows/review-loop.js`.
4. Reduce `.agents/ENGINEERING.md` and `.agents/WORKING.md` to the project's own parts (the generic
   text is now `/discipline:engineering` and `/discipline:working`).
5. Replace `python3 -m unittest discover -s scripts/review` in the gate with the pinned
   `discipline check`, and add `"discipline": "0.1.0"` to `.agents/profile.json`.
