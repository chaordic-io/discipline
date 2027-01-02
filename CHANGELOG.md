# Changelog

Each release lists what changed and, under **Migration**, what a repository set up with the previous
version has to do (`/discipline:upgrade` walks through it). Versions follow semantic versioning:
before 1.0, a minor release may need migration steps, listed under **Migration**; from 1.0 on, a minor
release adds without breaking and only a major one needs migration steps.

## Unreleased

Harness independence, phase 1 (docs/proposals/harness-independence.md, tasks harness-independence/01
to 05): the groundwork for running the loops with other agent harnesses, built into the CLI and its
records. discipline orchestrates and verifies, and the harness acts: it calls no model API and runs no
agent's tool loop (docs/SPEC.md §0 and §6.8). In a Claude Code session the loops still run on its
workflow runtime; phase 2, below, adds the DAG runner in the CLI, with Claude Code as its one harness,
and phase 5 the choice of how its work is delivered (squash, rebase, pull and merge requests, merge
queues). The Codex, Copilot and Pi adapters are later phases, each a proposal of its own.

**What to run:** `/discipline:upgrade`, to choose how runs deliver your work (the `delivery:` block).
Nothing changes without it: a project with no `delivery:` block delivers exactly as the DAG runner did
before phase 5, merging each gated batch into its target.

- **`discipline prompt <role>`.** Every role's agent prompt in both loops is built by the CLI: `builder`,
  `repairer`, `batch-repairer`, `slicer` (build loop); `reviewer`, `skeptic`, `second-verifier`, `fixer`,
  `delta-reviewer` (review loop). The text is the workflows' former templates' wording, unchanged, with
  the `builder` overlay, the loop's settings and, for the review roles, the run's plan (each unit's review
  context and its checks from before the change). What only the loop has goes in a JSON file under
  `.claude/build/prompts/`, read with `--input FILE`; `--json` adds the text's SHA-256. Each role's
  agent prompt is now a pointer: run the command first and follow what it prints; the bookkeeping steps
  run their commands as before (docs/SPEC.md §6.6). A read-only agent
  (skeptic, second verifier, delta reviewer) gets one more low-effort step before it, `input:<step>`,
  that writes its input file. `discipline review plan` saves the project's settings with the run and
  prints the run's start as `run` (docs/SPEC.md §6.6).
- **Evidence per agent step.** Each loop run logs a line per agent step in `.claude/review/runs.jsonl`,
  `kind: step`, with its run, role, label, model, the hash of its prompt (`promptHash`), its inputs as
  references, its result and its time, tokens, cost and billing. `discipline build record` takes them as
  `steps`, `discipline review record` as `run.steps`. `discipline retro` shows them as `cost.steps` (per
  role: steps, seconds, median and 90th percentile, failed, tokens, cost), and `discipline report` draws
  them in the cost section. Under Claude Code's workflow runtime a step has no time, tokens or cost: they
  are logged as unknown (`null`, `billing: "unknown"`), never estimated (docs/SPEC.md §6.1).
- **The lens registry.** The built-in lenses' rules are data, `lenses.yaml` in the CLI's package, in a
  small rule language over the profile (`"always"`, `nonEmpty`, `notEqual`, `intersects`, `countAbove`,
  `allOf`). The profile can give a custom lens a `when` rule (on only while it holds) and replace a
  built-in lens's rule with `overrides.rules` (`{lens: {when, why}}`). `discipline lenses show` explains
  each lens as before; a malformed rule is refused, naming the lens (docs/SPEC.md §6.7).
  `overrides.rules` may still be replaced before this release by docs/proposals/project-owned-lenses.md,
  a proposal not yet accepted.
- **The `Fixes:` trailer and escaped defects.** A commit that fixes earlier work names it in a
  `Fixes: <commit | task id>` trailer. `discipline build commit` writes it for a fix task (one with
  `fixes:` in its front matter, `discipline tasks new --fixes <ref>`, or one building an answer that
  changed what was built); `discipline trace` shows it per commit, flagging a value that is neither a
  commit nor a task id. `discipline retro` gains the `escaped` signal (fixes whose changed lines blame to
  reviewed commits, and confirmed findings in code the same lens passed before, within a window of its
  own, `retro.escapedDays` in `.claude/review/project.json`, 90 days by default; `retro.reworkDays`
  keeps limiting rework only), `retro --json` gains `escapedDays` beside `reworkDays`, and
  `discipline report` draws it, naming the window. The working guide and the `.agents/WORKING.md`
  template ask for the trailer on a fix committed by hand (docs/SPEC.md §6.1).
- **Configs in YAML** (docs/proposals/configs-in-yaml.md, to ship in 0.9.0; docs/SPEC.md §5 "Config
  files"). The files people edit are YAML: `.agents/profile.yaml`, `.claude/review/project.yaml` and
  `.claude/review/units.yaml`, read by `yamlconf.py`, a strict subset of YAML 1.2 with no dependency
  (block mappings and lists, one-line flow lists, `|` and `>` blocks, comments, core typing so `no` and
  `on` stay strings; anchors, tags, merge keys and the like are refused with the line number), each
  checked against a schema of its own that names the key and what to write. Every reader goes through
  one loader (`config.py`). Commands that change a config (`discipline lenses apply`, `lenses new`,
  `init`'s version stamp) edit the value in place and keep the person's comments and layout, or refuse
  naming the line. `discipline config migrate [--dry-run]` converts the older JSON configs. Machine
  state stays JSON or JSONL (the ledger, history, runs and trees logs, `run.json`, `task.json`, every
  `--json` output). The skills, the agents' checklists, the workflows' comments, the prompts, the help
  texts, the READMEs and the templates name the YAML files (names only: no prompt's behaviour changes).
- **YAML templates and lens catalogue** (docs/proposals/configs-in-yaml.md §3.1, task configs-in-yaml/05).
  `discipline init` copies `.agents/profile.yaml`, `.claude/review/project.yaml` and `units.yaml`, each
  setting explained by a comment before its key, in place of the JSON templates; the version stamp is an
  edit in place that keeps the comments. A config already there as JSON is kept as it is (neither
  stamped nor converted), and init adds no YAML file beside it. The plugin's lens catalogue is
  `lenses.yaml` (the same value as `lenses.json` had; it still travels inside the wheel).
- **The guides.** The retro guide reads the escaped defects and the per-step figures; the README says
  which harness runs the loops and what is harness-neutral already.
- **`discipline assumptions settle --via-proposal NAME`** (docs/proposals/settle-via-proposal.md): a
  changed answer whose change is a proposal of its own is settled with no task; its Settled line ends
  `(via docs/proposals/<name>.md)`, and the proposal's acceptance approves the work. Refused for a
  confirmed answer, with `--owns`, or when the proposal doesn't exist. Backward compatible: nothing to do.
- **Tasks cover their own files** (docs/proposals/tasks-cover-their-files.md; docs/SPEC.md §6.1). Three
  stops that only a person could clear no longer stop the build loop:
  - **`discipline review cover [FILE ...] [--unit ID] [--dry-run] [--json]`** puts files that no unit
    covers into a unit (with no files, every uncovered one): the unit covering most files in the
    file's nearest folder that has any. It appends the exact path, or `<folder>/**` for a new folder,
    to the unit's `include` in place, every other line kept. It exits 1 when a file is left open (a
    tie, no unit found, or the chosen unit's `exclude` leaves it out), naming the command to run with
    `--unit`. It refuses with exit 2, writing nothing: a file already covered, outside the roots, left
    out by `globalExclude`, missing or ignored by git, and an unknown `--unit`.
  - **`discipline tasks built` covers the task's new files** with it before its checks and the gate,
    and prints and records what it added (`covered` in `--json`). Where the rule can't choose, it fails
    naming `discipline review cover <file> --unit <id>`, which the guard lets builders and repairers
    run.
  - **`needsPaths` and `discipline build widen`.** The builder's and repairer's results may name
    `needsPaths` (`[{path, why}]`), the files the task must change and doesn't own. The build loop then
    runs `discipline build widen <id> --why=TEXT -- <path>...`, once per task, and builds the task
    again. The widening adds the paths to the task's `owns` (`widened:` records them) and orders the
    proposal's tasks not started yet that own them after it. Each widening is listed as an assumption
    in `docs/assumptions/<proposal>.md`. It refuses, stopping the loop: the gate's own definition,
    the loop's state, `docs/`, a path outside the roots, a path a task being built or awaiting review
    owns, a second widening, and an order that would make a cycle.
  - **A new `discipline check` problem:** two unfinished tasks of one proposal that own the same path
    (or one a folder of the other's path) with no `depends-on` between them, directly or through other
    tasks. The build loop refuses a slicing that leaves such a pair.
- **The DAG runner** (harness independence, phase 2: docs/proposals/dag-runner.md, tasks dag-runner/01 to
  11 and 13; docs/SPEC.md §6.9; decision
  docs/decisions/2026-12-31-runs-get-their-own-worktrees-in-phase-2-and-the-runner-needs.md). The build
  and review loops can run as a graph in the CLI, outside a Claude Code session or several at once. The
  workflows stay the default in a session (`/discipline:build-loop`, `/discipline:review-loop`) until
  phase 3's benchmark.
  - **`discipline run build [--proposal P ...] [--max N]` and `discipline run review [--units U ...] [--lenses L ...]
    [--max-units N]`** start a run, detached unless `--foreground` (`--json` for its result), with
    `--budget steps=N,minutes=M,usd=X`, `--target BRANCH` and the usage guard (`--stop-at`,
    `--stop-at-5h`, Claude Code only). `discipline run status [RUN] [--watch] [--json]` lists the runs,
    or one run's nodes, with progress, cost, tokens, stalls and an ETA range from earlier runs;
    `discipline run stop` ends a run's agents and leaves it resumable; `discipline run resume` continues
    a stopped or crashed run from its events; `discipline run deliver` retries a delivery that waited;
    `discipline run doctor [--runner R]` probes each mapped runner headless. `discipline report` gains a
    section of the runs.
  - **A foreground run's exit** (tasks dag-runner/16 and dag-runner/18; decisions
    docs/decisions/2027-01-01-a-foreground-run-exits-3-when-it-stopped-with-work-left.md,
    docs/decisions/2027-01-01-a-build-run-s-result-says-nothingleft-when-its-plan-had-noth.md and
    docs/decisions/2027-01-01-a-foreground-build-whose-remaining-tasks-all-wait-exits-3.md): 0 when the run
    ended with nothing left to do (a build whose last plan had nothing ready and nothing waiting, whatever its
    task limit), 3 when it stopped with work left (a budget, the task limit, a failing gate after its repair,
    an incomplete review, a delivery that waits, a task waiting for approval, a task still waiting on a
    dependency or a question), 1 for a refusal, a failed run or a stop. Scripts and CI that ran
    `discipline run ... --foreground` and expected 0 after a stop with work left, or after a build that
    stopped with every remaining task waiting, now get 3.
  - **Build runs scoped to proposals** (task dag-runner/13): `discipline run build --proposal P ...` builds
    and slices only those proposals' tasks; a name that is no proposal on the target branch is refused at
    start, and the scope goes into `run.json` and `run status`. `discipline build plan --proposal P ...`
    does the same for the plan: it picks, lists (waiting, blocked, pending review, approval) and slices
    only their tasks and names the scope in a new `proposals` key (`[]` without one). Other proposals'
    tasks still claim their paths and hold back the scope's tasks that depend on them; their ready tasks
    are never picked and their built ones are left to an unscoped run (decision
    docs/decisions/2026-12-31-a-scoped-build-plan-holds-other-proposals-ready-tasks-back-k.md). Without
    `--proposal` nothing changes.
  - **A worktree and branch per run:** `.discipline/worktrees/<run>/` on `discipline/run/<run>`, with an
    optional `worktreeSetup` command in the project settings; runs claim their tasks, units and paths in
    git's common directory, so plans leave out what another run holds, and deliver each gated commit to
    the target by merge (a fast-forward, or a merge commit gated on its own tree), one delivery at a
    time (waiting for the delivery lock up to `build.deliveryWait` minutes, 30 when unset, a positive number
    checked by `discipline check`, after which the delivery waits, recorded, for `discipline run deliver`: task
    dag-runner/17, decision docs/decisions/2027-01-01-the-delivery-lock-s-wait-is-a-build-setting-30-minutes-by-de.md),
    never pushing unless `commits.push` is `agent`, never forcing. Run state is in
    `.discipline/runs/<run>/` (`run.json`, `events.jsonl`, the prompts, `output.log`).
  - **Runners:** the Claude Code adapter (`claude -p --output-format json --json-schema ...`), which
    reports each step's time, tokens, cost and billing into its `kind: step` line; `runners:` (roles to
    runners and models) and `run:` (the idle and ceiling limits) in `.claude/review/project.yaml`, both
    checked by `discipline check`; `discipline prompt answers` for the answers role.
  - **Permissions:** agents run with their harness's full permissions (Claude Code's permission prompts
    skipped). discipline doesn't detect or require a sandbox: on a machine with no sandbox, an agent can
    do whatever the user running it can. The read-only roles keep their tool limits and the checks after.
  - **Pipeline files:** `.discipline/pipelines/build.yaml` and `review.yaml`, a full copy of what a run
    executes, with fixed rules `discipline check` and every run enforce; `discipline pipelines show
    [build|review]`, `discipline pipelines init` and `discipline pipelines diff --default`.
  - **The gate cache moved** from `.claude/review/gate.jsonl` to `discipline/gate.jsonl` in git's common
    directory, so a pass counts in every worktree.
- **Delivery** (harness independence, phase 5: docs/proposals/node-worktrees-and-delivery.md, tasks
  node-worktrees-and-delivery/01 to 08; docs/SPEC.md §6.9 "Delivery, in one view"). How a run's gated work
  reaches the target, chosen in `delivery: {target, unit, via, integrate, queue, autoMerge, forge}` in
  `.claude/review/project.yaml`, each key checked by `discipline check` (unknown values refused; combinations
  that can't work refused one line each: `queue: merge-queue` without `via: pr`, `integrate: squash` without
  `unit: proposal`, `via: pr` with no git remote; a warning when `delivery.unit` and `commits.granularity`
  disagree, and when `queue: merge-queue` with `via: pr` has `autoMerge` off: a person then enqueues the
  request). The build pipeline's `deliver` stage is filled from it.
  - **Proposal branches and squash** (`unit: proposal`, `integrate: squash`): a run builds one proposal
    (`discipline run build --proposal P`) on `discipline/proposal/<name>`; when its last task is done the
    branch lands on the target, squashed into one gated commit with every task's `Task:`, `Fixes:` and
    `Approved-by:` trailers, `Proposal:` and `Verified:`, each task's tree pinned under
    `refs/discipline/tasks/<proposal>/<NN>` so `discipline trace` still shows its own diff.
  - **Rebase, gated per commit** (`integrate: rebase`, never a default): each rebased commit passes the full
    gate on its new tree before the target moves; the old-to-new map goes to `discipline/rewrites.jsonl` in
    git's common directory, and task `base` fields, `Fixes:` values and `discipline trace` follow it.
    `discipline run status` shows the time the per-commit gates took.
  - **Pull and merge requests** (`via: pr`): the run pushes its own branch and opens or updates a pull request
    with `gh` (GitHub) or a merge request with `glab` (GitLab; `delivery.forge` for a host that is neither
    github.com nor gitlab.com), its title and body written from the records; with `unit: proposal` it stays a
    draft until the last task is done. A person merges it unless `autoMerge: true`; `queue: merge-queue` with
    `autoMerge` enters GitHub's merge queue or GitLab's merge train. The run doesn't wait for CI and never moves
    the target; `discipline run status` shows the request's state. `via: pr` needs `commits.push: agent`.
  - **Node worktrees and checkpoints:** read-only nodes (reviewer, skeptic, second verifier, delta reviewer)
    run in a worktree of their own pinned at what they review; a writing node that doesn't finish leaves its
    files as a tree under `refs/discipline/checkpoints/<run>/<node>`, never a commit, which its repair or a
    resume starts from; `discipline build cleanup` and a run's removal prune checkpoints older than 14 days.
  - **`discipline delivery detect [--target BRANCH] [--json]`** reads the CI files (GitHub Actions, then
    GitLab CI) and says whether they deploy on every push to the target, release on tags, or can't tell, each
    finding with its file and line, and the `delivery:` block that follows. It writes nothing. Bootstrap and
    `/discipline:upgrade` show it and ask "Does every commit on <target> reach users?" only when it can't tell.

### Migration

- **The runs log.** Nothing to do. Older logs read as before: the loop-run and gate readers skip the
  new step lines, and a run recorded without `steps` logs none. The retro's per-step figures start with
  the first run of this release. The other way round does not hold: 0.8.1 and earlier count each step
  line of a log this release wrote as a loop run of its own, so their `discipline retro` and
  `discipline report` come out wrong on it. Since the log is committed and merged, everyone who reads it
  (the session plugin and the gate's pinned version alike) upgrades together.
- **The lens registry.** Nothing to do: profiles are unchanged and select the same lenses, and
  `discipline lenses check` passes on an existing `units.json` as before. The `when` key of
  `customLenses` and `overrides.rules` are optional, so a JSON profile needs nothing. The comments before
  `customLenses` and `overrides` in the profile template (`agents-folder/profile.yaml`) describe them; a
  YAML profile can take those comments by hand if you want the note (a JSON one can't hold comments).
- **The `Fixes:` trailer.** New commits only: nothing rewrites history. An older commit counts as a fix
  only when its `Task:` trailer names a fix task (one building an answer that changed what was built).
  Merge the new lines of the `.agents/WORKING.md` template (the trailer on a fix committed by hand) into
  the project's own; `/discipline:upgrade` does this in its template step, keeping the project's text.
- **The prompts.** Nothing to do for a project that runs the plugin's workflows: the wording is the
  same, and the `builder` overlay and the lens overlays apply as before, now through
  `discipline prompt`. A project that runs a copy of a workflow of its own keeps working: the commands
  it calls take what they took before. Its agents keep the copy's prompts and its runs log no steps; to
  get the CLI's prompts and the step evidence, take the plugin's new workflow and re-apply the project's
  changes to it. The input files are written under `.claude/build/prompts/`, git-ignored by the `.claude/build/`
  line `discipline init` has added to `.gitignore` since 0.6.0 (running it again adds the line where it
  is missing).
- **Configs in YAML.** Run `discipline config migrate --dry-run`, read what it would write and delete,
  then `discipline config migrate`: it writes `.agents/profile.yaml`, `.claude/review/project.yaml` and
  `.claude/review/units.yaml` from their JSON files, checks each loads to the same value, then deletes
  the JSON file and names it (git keeps a committed one; commit uncommitted changes first). `_comment`
  keys become comments, with the template's comment before each key. Nothing breaks meanwhile: until
  1.0 a JSON config is still read while its YAML file is missing, and `discipline check` warns that it
  is the old format. Both formats present for one config is an error (two sources of truth): delete the
  one you don't want. A project's own copy of a workflow keeps working: the workflows get the settings
  from the CLI (`discipline review plan`, `discipline build plan`), never from the files. Since the
  checks compare configs by value, the migration alone makes no unit stale.
- **Tasks that share a path.** A repository with unfinished tasks of one proposal (draft, ready,
  building, built and not yet reviewed, or blocked) that own the same path with no order between them
  fails `discipline check` until a `depends-on` orders them. The problem names both tasks, the path and
  the line to add (`depends-on: [<id>]` in the later task's file). Order them in the order they should
  be built. Done and dropped tasks, and tasks of different proposals, are not compared. Nothing else
  to do: `review cover`, the covering in `tasks built` and the widening need no setting.
- **The DAG runner's files.** Run `discipline init` once (it never overwrites): it writes
  `.discipline/pipelines/build.yaml` and `review.yaml`, filled from the project's settings (commit
  them), and adds `.discipline/runs/` and `.discipline/worktrees/` to `.gitignore` under a heading of
  their own, keeping every line already there. Without `init`: `discipline pipelines init` writes the
  same files, keeping one that exists (`discipline pipelines diff --default` shows how it differs), and
  the two lines go into `.gitignore` by hand. Nothing else changes until you start a run: the workflows
  are still what `/discipline:build-loop` and `/discipline:review-loop` run.
- **The gate cache's new place.** Nothing to do. For this release the old `.claude/review/gate.jsonl` is
  still read while `discipline/gate.jsonl` in git's common directory (`git rev-parse --git-common-dir`)
  is missing, unless git tracks it (a committed cache is never read, so the first gate runs in full);
  once the new one exists the old one may be deleted, as it only saves time. A tracked old file is
  removed with `git rm .claude/review/gate.jsonl`, and the removal committed.
- **Delivery.** Run `/discipline:upgrade`: its step 4 runs `discipline delivery detect`, shows what your CI
  says, asks "Does every commit on <target> reach users?" only when it can't tell, and writes the `delivery:`
  block in `.claude/review/project.yaml` with your answer (every commit ships: `unit: proposal`, `via: pr`;
  tags ship (or releases by hand): `unit: run`, `via: merge`; no answer: `unit: proposal`, `via: pr`, with a
  comment saying why). The same step sets `commits.granularity` in that file to match the unit (`proposal`
  with `unit: proposal`, `task` with `unit: run`), and, for `via: pr` without `commits.push: agent`, sets
  `commits.push: agent` only if you choose agents pushing (otherwise it writes `unit: proposal`, `via:
  merge`). It records your answer, and any change of granularity, dated, in `.agents/WORKING.md` "Git".
  Until then nothing changes: with no `delivery:` block, runs merge each gated batch into their target as
  before, and a block already there is never changed unasked. `via: pr` pushes branches, so it needs
  `commits.push: agent` (agents push only when that setting says so) and a git remote, with `gh` or `glab`
  logged in; a merge queue needs your CI to run for it too (GitHub: `on: merge_group`; GitLab: merge train
  pipelines).
- `/discipline:upgrade` applies the template merges above (step 3), the DAG runner's files (step 3), the
  configs' migration and the delivery choice with the `commits` settings and the `.agents/WORKING.md` entry it
  brings (step 4), and changes nothing else for this release.

## 0.8.1 (2026-12-17)

Documentation only; no change to the plugin's behaviour.

- **How often the gate runs.** The gate section shows, step by step, when the full gate runs, when a
  pass is reused and when the affected gate runs instead, and why markdown outside the records counts as
  code.
- **An affected gate for a stack without a tool for it.** A worked example: this repository's
  `.github/affected.py` chooses the tests from the import graph, read afresh on every run, so batches of
  tasks check a one-module change in seconds while every commit still passes the full gate.

### Migration

Nothing to do.

## 0.8.0 (2026-12-17)

Accepting a proposal is enough to start its build: the acceptance is recorded, and the build loop writes
the accepted proposal's tasks itself, or returns a proposal too thin to build from
(docs/proposals/accept-to-build.md).

- **A recorded acceptance.** Proposals gain two front-matter fields, `accepted-by` (who accepted, names
  or roles) and `accepted` (the date). `discipline proposals accept <name> --by <person> [--by …]` sets
  them with `status: accepted`, adds "Accepted by <people>, <date>." under "Q-a. Answers" (with
  "Recommendations accepted." when a question in "Q." has no answer there), keeps every other byte of
  the file, and prints the commit to make, on its own, with `Proposal:` and `Accepted-by:` trailers. It
  never commits. An agent runs it only when a person says they accept, naming them.
- **The structure check.** `discipline proposals accept` refuses a proposal whose Request, Purpose fit,
  Design or Build steps section is empty (only the template's comments, or a Build steps table without a
  filled row), naming the empty sections. It reads text: it catches the empty template, not a vague
  proposal.
- **`discipline proposals list [--json]`**: every proposal with its status, who accepted it and when,
  whether and why it was returned, its task count and whether its structure is complete.
- **The build loop writes the tasks.** `discipline build plan` lists in `toSlice` each accepted proposal
  without task files whose acceptance names someone in `accepted-by`, is committed, has a complete
  structure, and has no commit with its `Proposal:` trailer that changed a path outside the records (`docs/`,
  `.agents/`, `.claude/`), so work done by hand is never built twice; every other accepted proposal without tasks is in `skipped`, with the reason. In its
  Plan phase the build loop gives each proposal in `toSlice` one slicing agent that follows the new
  guide `/discipline:tasks` (`discipline doc tasks`), confined to `docs/tasks/<name>/` and the proposal's
  own file (`discipline build prepare --slice <name>`, `discipline build integrate --slice <name>`).
  When agents commit, the tasks go in on their own ("Tasks for <name>") before anything is built; then
  the loop plans again and builds them as before. A slicing agent that fails, or leaves neither tasks nor
  a return, stops the loop with nothing built from a half-written set. Steps it can't slice with
  confidence become `--draft` tasks with the reason, which wait for a session.
- **Thin proposals are returned, not guessed at.** The tasks guide starts with a substance check: why
  the proposal is wanted, and for each build step what to build, where and what done looks like. A
  proposal that fails it gets no tasks: `discipline proposals return <name> --reason <text> --question
  <text> [--check substance|structure]` puts it back to `status: proposal`, tags it `returned: <date>`
  and adds a "Returned" section with the reasons and one question per gap; the loop commits it ("Return
  <name>: <n> questions") and goes on with the rest. Accepting it again clears `returned` and keeps the
  section as history.
- **Warnings.** `discipline check` warns (never fails) on an accepted proposal without tasks that names
  no one in `accepted-by`, on one waiting for its tasks, and on a returned one, with its reason.
- **Running it regularly.** Since an accepted, committed proposal is all the build loop needs, a person
  can accept one anywhere (a pull request, an edit on GitHub) and a recurring run picks it up:
  `/loop` in a long-running session, or `/schedule`.
- **The working guide** records acceptances with the command and points to `/discipline:tasks` for
  turning build steps into tasks, instead of carrying those steps itself.

### Migration

- **Proposals accepted before this release.** They keep working where they have tasks; nothing changes
  for them. An accepted proposal **without** tasks is never sliced by the loop until its acceptance is
  recorded, and `discipline check` warns about it. For each one `discipline proposals list` shows as
  `accepted` with no tasks:
  - if it was already built (by hand, in a session, without tasks), set `status: built`. Don't add
    `accepted-by`: that would let the build loop write tasks for it and build it again. (A proposal built
    before commits carried `Proposal:` trailers has none for the loop's own guard to find, so this step
    is the guard.)
  - if it isn't built yet and a person accepted it, record that the way `discipline proposals accept`
    does: add `accepted-by: [<person>]` and `accepted: <date>` to its front matter, and commit the change
    on its own. (`discipline proposals accept` itself refuses a proposal already `accepted`.) The next
    build-loop run writes its tasks.
- **The proposal template.** `discipline init` doesn't overwrite your `docs/proposals/TEMPLATE.md`; add
  the two new lines after `date:` by hand (`/discipline:upgrade` shows them):

  ```yaml
  accepted-by:                 # who accepted it (names or roles); set by `discipline proposals accept`
  accepted:                    # the date it was accepted
  ```
- **The `CLAUDE.md` template.** Its "Build loop" section now says that, before each round, the loop
  writes the tasks of accepted proposals that have none (`toSlice`) or returns a thin one. `discipline
  init` doesn't overwrite your `CLAUDE.md`: merge the sentence in by hand (`/discipline:upgrade` shows
  the template's changes), and read your "Standing permission" line with it in mind: running the loop
  now also lets an agent write, and when agents commit, commit, the tasks of a proposal a person accepted.
- **A custom lens named `tasks` (breaking for some profiles).** The new guide `skills/tasks/` makes
  `tasks` a plugin skill name, so `discipline check` now fails a profile whose `customLenses` has a lens
  named `tasks`, as for 0.7.0's "Reserved lens names". Rename it, say to `team-tasks`, with the same
  steps:
  1. in `.agents/profile.json`, rename its key in `customLenses` and, if it is there, in
     `overrides.add` or `overrides.remove`;
  2. if its checklist file is named after it (`.claude/agents/tasks-reviewer.md`), rename the file, its
     `name:` front matter, and the `checklist` path in the profile entry; rename its section in
     `.agents/review-context.md` (`## tasks` to `## team-tasks`); and move its overlay, if it has one,
     from `.agents/overlays/tasks.md` to `.agents/overlays/team-tasks.md` (left where it is, it would add
     to the new `/discipline:tasks` guide instead);
  3. note which units in `.claude/review/units.json` use the old name, then run `discipline lenses
     apply`: it takes the old name out of every unit (and its `context`) and lists the new lens as used
     by no unit; add the new name to the `lenses` (and any `context`) of those units;
  4. run `discipline check`.
  The renamed lens is reviewed afresh on every unit at its next run; its earlier findings stay in the
  history under the old name. `/discipline:upgrade` checks the profile for such a lens and walks
  through these steps; it never moves an overlay itself, so it asks you to move `.agents/overlays/tasks.md`.

## 0.7.2 (2026-12-16)

Records keep what was decided, not how it was said.

- **Records quote people less.** The guides (`/discipline:working`, `/discipline:answers`) and the
  templates for decisions, proposals' answers, the roadmap and the work file asked for the user's words
  wherever they gave them, so a plain "go with that" ended up quoted in decisions, the status and
  the work file. Now a record says what was decided, who decided and when; a person is quoted only where
  their exact words carry what a summary would lose (a condition, a limit, an answer outside the
  options). Accepting a recommendation is recorded as accepted (the tick, `--by people`, the date).

### Migration

Nothing to do. `discipline init` copied the old guidance comments into `docs/decisions/README.md`,
`docs/proposals/TEMPLATE.md` and `.agents/STATUS.md`; they still work. To match, replace the comment
under "Trigger" in `docs/decisions/README.md`, the one under "Q-a. Answers" in
`docs/proposals/TEMPLATE.md` and the roadmap comment in `.agents/STATUS.md` with the new templates'
(`/discipline:upgrade` shows them). Records written before stay as they are.

## 0.7.1 (2026-12-16)

A fix release: a build-loop commit no longer waits for a review the review loop will never run, and no
longer goes in before a review it would run.

- **Fix: generated code no longer stalls the commit.** A task that changed a file `globalExclude` leaves
  out of review (a generated API client, say) was recorded as changing that file's unit, so `discipline
  build commit --reviewed` waited for a review the review loop never ran: the unit's reviewed content
  hadn't changed. Such a file is now in no unit. A build-loop batch that changed no reviewed unit is
  committed without starting a review (before, a review loop without units reviewed every stale unit).
- **Fix: a unit already reviewed at its current content counts as reviewed.** A task waited for a review
  dated after its build even when the unit had been reviewed at exactly its final content before (by a
  person, or a review run while the builder worked), which the review loop then never selected again.
  Content accepted only by `discipline review baseline` still doesn't count.
- **Fix: a task waits for every unit its change makes stale.** The units a task, a batch repair or a
  commit's `Verified:` line wait for now follow the review's own rule: every unit whose patterns cover
  a changed file (not only the first), and every unit with a lens whose `context` names it (a contract a
  unit is reviewed against). Before, a change to a contract went in before the units reviewed against
  it were reviewed.

### Migration

Nothing to do. A task built under 0.7.0 keeps the units it recorded; one waiting on a generated file's
unit is committed once that unit is current (`discipline build commit <task> --reviewed`, or the next
build-loop run).

## 0.7.0 (2026-12-14)

The release that closes the feedback loop: what the repository already records about the method is
read back as signals, drawn in a report, and turned into a proposal of changes to the project's own
review context, lenses, gate and overlays (docs/proposals/feedback-loop.md). It also keeps the gate
from slowing the work down as the code grows, without giving up that every commit passes it, and tells
reviewers why the code they review changed (docs/proposals/gate-speed.md).

**Reviewers know why code changed, and are judged by the checks from before the change:**

- **`discipline review context <unit> [--json]`**: for the changes since the unit's last review, the
  tasks that built them (brief, acceptance tests, proposal, the assumptions their builders listed), the
  commits made outside the build loop (their messages, and the tasks and proposals their trailers
  name), and what is uncommitted. The review loop gives it to the reviewer, the skeptics and the delta
  reviewer under "Why this changed"; they judge the change against that intent, and don't raise the
  listed assumptions again.
- **The checks come from before the change.** While a change is verified and reviewed, the review
  configuration (units' lenses and context, the profile's lens settings, project checklists, lens
  overlays, `.agents/review-context.md`) and the gate commands (`gate`, `affectedGate`, `smoke`) are read
  from before it: the task's base, or the tree the unit was last reviewed at. An edit to them applies
  from the next change; reviewers are told when a change edits the checks themselves. New:
  `discipline review checklist <lens> --unit <unit>` and `discipline review specifics [--unit <unit>]`.

**Gate speed:**

- **Gate timing.** Every gate run gets its own line in `.claude/review/runs.jsonl` (`kind: gate`: when,
  seconds, passed, scope, the tree, the tasks and the step). `discipline retro` gains `gates` (gate
  time, and whether it keeps growing) and `quality` (first-time quality per batch size, proposing a
  smaller or larger batch); `discipline report` draws both.
- **The gate cache.** A pass is remembered in `.claude/review/gate.jsonl` (local, gitignored) against
  the code it ran on, the records left out; `discipline tasks built` and `discipline build commit` don't
  run the same command again on the same code, so the commit reuses the verification's pass when the
  review changed no code. `--no-cache` runs it anyway.
- **`affectedGate` and `discipline gate [--affected [--since REV]] [--no-cache] [--json]`.** An optional
  command in `.claude/review/project.json` that runs only the checks the changed files affect, from the
  stack's own tools, given the files as `{files}` or on standard input. Builders and fixers are told to
  run `discipline gate --affected`; `discipline tasks built --affected` uses it in place of the full
  gate. Bootstrap asks for it, and `/discipline:stack` lists the tools per ecosystem.
- **Batches.** `build.batch` in `project.json` (`{"tasks": N, "lines": M}`, one task by default): with
  an `affectedGate`, the build loop builds several tasks, each verified with its acceptance tests and
  the affected gate, then reviews the batch once, runs the full gate once and makes one commit with
  every task's trailers. A task marked `alone: yes` (`discipline tasks new --alone`) is committed in a
  batch of its own. A batch whose gate fails gets one repair over all its tasks; still failing, nothing
  is committed and the tasks go back to building. New: `discipline build plan --batch`, `discipline
  build prepare --batch`, `discipline build repair`, `discipline build reopen`.

**Who pushes, and build-loop follow-ups:**

- **`commits.push`** (`user` | `agent`) and `commits.pushDefault` in `project.json`. When agents push,
  the build loop runs the new `discipline build push` after each commit (to the branch's upstream,
  never forced, never the default branch unless `pushDefault`); a failed push stops the loop. `discipline
  check` fails when `commits.by` or `commits.push` disagrees with the policy `.agents/WORKING.md` "Git"
  states.
- **Review-pending tasks first.** At the start of a round the build loop reviews and commits tasks
  built earlier and still waiting for review, before it builds anything new; it no longer stops on them.
- **New files and `units.json`.** `discipline tasks built --strict` accepts a change to
  `.claude/review/units.json` by a task that doesn't own it when the change only adds paths covering
  files the task added.

**From published practice** (PRACTICE.md):

- **`Verified:` on every commit.** `discipline build commit` writes what ran on the committed tree
  (`gate` or `gate (cached)`, `review`, `smoke`, `affected`); `discipline build stamp [--none REASON]`
  prints the line for a person's own commit. `discipline check` warns about commits since
  `commits.since` without one; `discipline trace` shows it, and the retro counts it (`verified`).
- **An optional `smoke` command** in `project.json`, for products with something to run: it starts the
  product and checks it from outside. Set, `discipline tasks built --strict` and `discipline build
  commit` run it after the gate, and a failure refuses the task or the commit. Bootstrap asks for it only
  for products with something to run.
- **Units that always need a person.** `"human": true` on a unit in `units.json`: a task that changes it
  is built, verified and reviewed, then waits as `approval` until a person runs `discipline build approve
  <task> [--by NAME]`; `discipline build commit` then commits it with an `Approved-by:` trailer. The
  plugin's guard denies `discipline build approve` to every subagent; the main session, where a person
  runs it, can still run it, and agents there are told never to approve on a person's behalf.

**The feedback loop:**

- **Findings carry a `kind`**, a short kebab-case slug the reviewer chooses (`missing-test`,
  `unvalidated-input`, ...), so repeats can be counted; each lens checklist suggests a few, and so does
  the template `discipline lenses new` writes. Whether a finding is a defect or a question moves from
  `kind` to a new field, `type`. `discipline review show` prints the kind after the lens.
- **A runs log, `.claude/review/runs.jsonl`.** Each run of either loop appends one line: when it ran,
  the agents it spawned, its units or tasks, repairs and flakes. `discipline review record` writes the
  review loop's; the new `discipline build record FILE` writes the build loop's, as the build workflow's
  last step.
- **`discipline retro [--since DATE] [--json]`**: the method's signals, computed from the history,
  ledger, runs log, tasks, assumption checklists, proposals and git, never by a model: the findings
  funnel per lens, repeated kinds, assumptions confirmed or changed per area, tasks failing
  verification, verifier flakes, rework, flow, review coverage and cost. A signal with too little data
  says so. Rework counts lines a commit without a `Task:` trailer changed within `retro.reworkDays`
  (`.claude/review/project.json`, default 14) of the task's commit that wrote them.
- **`discipline report [--since DATE] [--out PATH]`**: the same signals as one self-contained HTML file,
  `.claude/report.html` by default, with charts in inline SVG, no JavaScript and nothing fetched, so it
  reads offline and can be attached to a pull request.
- **`/discipline:retro`** (also `discipline doc retro`): reads the signals and writes
  `docs/proposals/retro-<YYYY-MM-DD>.md`, a proposal of changes to the project's own files, each citing
  its signal; accepting it approves them. It never loosens the fixed rules, and drafts lessons that hold
  in any project as an issue text it never sends. `/discipline:working` suggests it at the end of a
  proposal.
- **Project overlays, `.agents/overlays/<name>.md`**: the project's own text on top of a built-in lens
  checklist (`discipline review checklist` prints it under "This project"), the builder's brief
  (`builder`: `discipline build plan` and `prepare` add it) or a skill (every skill now ends by reading
  its overlay). Overlays only add; the fixed rules win over them. `discipline overlays [--json]` lists
  them; `discipline check` fails on one named after no lens, `builder` or skill, and warns on one over
  60 lines.
- **Reserved lens names.** A custom lens can't be named `builder` or after a plugin skill, since its
  overlay would add to both: `discipline check` fails on such a profile.
- **`discipline init`** adds `.claude/report.html` to `.gitignore` and marks `.claude/review/runs.jsonl`
  for git's union merge in `.gitattributes`.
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

- **Run `discipline init` once** (it never overwrites): it adds `.claude/report.html` to `.gitignore`
  (under the existing discipline block's heading, which is not repeated) and
  `.claude/review/runs.jsonl merge=union` to `.gitattributes`, so two branches' runs logs merge by
  keeping both sides, like the history. Commit both files. Merge the changed `CLAUDE.md` template
  line by hand: the review loop's committed state, merged by keeping both sides, now names the runs
  log too ("The ledger, history, trees and runs log in `.claude/review/` ...").
- **Finding kinds: nothing has to change.** History rows written before this release have no `kind`
  and are counted as `unknown`; an open question recorded as `kind: "question"` without a `type` is
  still read as a question of unknown kind. Your own lens
  checklists (`customLenses`) keep working, and their findings get a kind too; to have reviewers reuse
  the same slugs, so repeats are counted together, add a line like the built-in ones: `**Kinds:** give each finding a kind, ... wherever it fits:` followed by a few slugs
  in backticks (see the plugin's `skills/bootstrap/reference/lens-checklist.md`).
- **The runs log starts empty.** Cost and flake signals count only runs from this release on; earlier
  fixed findings and built tasks are not divided by runs that weren't logged.
- **Overlays are optional and the project's.** Nothing is created; add `.agents/overlays/<name>.md`
  when the project needs its own text on a checklist, the builder's brief or a skill (a retro may
  propose one). `/discipline:upgrade` never edits, moves or deletes them. A project's lessons and
  principles stay in `.agents/WORKING.md` and `.agents/ENGINEERING.md`.
- **Reserved lens names (breaking for some profiles).** `discipline check` now fails a profile whose
  `customLenses` has a lens named `builder` or after a plugin skill: `answers`, `bootstrap`,
  `engineering`, `retro`, `stack`, `upgrade`, `working` (the error lists them all). These names were
  valid in 0.6.0. To rename such a lens, say `working` to `team-working`:
  1. in `.agents/profile.json`, rename its key in `customLenses` and, if it is there, in
     `overrides.add` or `overrides.remove`;
  2. if its checklist file is named after it (`.claude/agents/working-reviewer.md`), rename the file,
     its `name:` front matter, and the `checklist` path in the profile entry; rename its section in
     `.agents/review-context.md` (`## working` to `## team-working`);
  3. note which units in `.claude/review/units.json` use the old name, then run `discipline lenses
     apply`: it takes the old name out of every unit (and its `context`) and lists the new lens as used
     by no unit; add the new name to the `lenses` (and any `context`) of those units;
  4. run `discipline check`.
  The ledger's entries for the old name no longer match any lens, so the renamed lens is reviewed afresh
  on every unit at its next run; its earlier findings stay in the history under the old name.
- **Proposals:** existing proposals keep their "Request (verbatim)" sections. To use the new section in
  new proposals, replace it in your `docs/proposals/TEMPLATE.md` with the template's.
- **Build commits:** tasks built before this release have no `built-tree:`; their commit keeps only new
  files under their paths and the records above, so commit a new `docs/` file such a task wrote
  yourself.

Gate speed, review context and the practices above (docs/proposals/gate-speed.md):

- **Run `discipline init` once** for the gate cache too: it adds `.claude/review/gate.jsonl` to
  `.gitignore`. A cache already committed is treated as absent; take it out of git with
  `git rm --cached .claude/review/gate.jsonl`.
- **New `project.json` keys, all optional; without them nothing changes.** `/discipline:upgrade` can add
  them as the template has them:
  - `affectedGate`: `""` (no affected gate) until you set a command from your stack's tools that runs
    only the checks the changed files affect, taking `{files}` or reading them on standard input
    (`/discipline:stack` lists tools per ecosystem). Try it with `discipline gate --affected`.
  - `build.batch`: absent means one task per batch, as before. Leave it until the project has an
    `affectedGate` (without one a batch is one task whatever it says), then raise `tasks` when the
    retro's `quality` signal proposes it.
  - `smoke`: `""` (none). Set a command that starts the product and checks it from outside only where
    there is something to run; lint and tests stay the gate.
  - `commits.push`: `"user"` when absent. **Breaking for some repositories:** `discipline check` now
    fails when `commits.by` or `commits.push` disagrees with the policy `.agents/WORKING.md` "Git"
    states. Where it says "Agents commit and push", set `"push": "agent"` (and `"pushDefault": true`
    only if agents may push the default branch); where it says agents commit, `commits.by` must be
    `"agent"`. A policy that lets agents commit with no `commits` setting at all is a warning.
- **The task front-matter field `alone`** is optional (absent means no); existing tasks need nothing.
  Add `alone: yes` to a task that must be committed in a batch of its own (a migration, shared
  configuration, the gate itself), or create it with `discipline tasks new --alone`.
- **`"human": true` in `units.json`** is optional. Where the product has billing, user data, security,
  logging in or credentials, consider giving that code units of their own marked so; `discipline
  check` fails on a `human` that isn't true or false.
- **`Verified:` lines:** `discipline check` now warns (never fails) about each commit since
  `commits.since` without one, so a repository upgrading sees warnings for its earlier commits; the
  retro counts only from the first commit that has one. Stamp your own commits with
  `git commit --trailer "$(discipline build stamp)"` after `discipline gate`.
- **Checks from before the change:** nothing to migrate. Note that a task editing `gate`,
  `affectedGate`, `smoke`, a unit's lenses, a checklist, an overlay or `.agents/review-context.md` is
  verified and reviewed under the old ones; the edit applies from the next change.
- **Templates:** merge by hand, if you want them, the template `CLAUDE.md`'s new lines (the build loop's
  batches; "Why this changed" in the review loop) and `.agents/WORKING.md`'s "A batch is one commit".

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
