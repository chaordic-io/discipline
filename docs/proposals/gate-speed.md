---
title: Gate speed - measured, cached, affected-only while building, and batched commits; build-loop follow-ups
status: building             # proposal | accepted | building | built | dropped
date: 2026-12-14
area: [build, review]
decisions: [2026-12-14-one-commit-per-batch-every-commit-passes-the-full-gate.md, 2026-12-14-gate-speed-answers-reviewers-always-know-why-code-changed.md]
---

> Points marked *(convention)* are settled here without asking. The questions in §Q are the user's
> call. The spec and `docs/decisions/` are updated in the build steps, not here.

## Request

The maintainer (2026-12-14) observed that in projects using discipline the gate gets slower as the
codebase grows, and asked how the plugin could mitigate it; then whether the workflow could check only
what a change touches or affects, or whether that is the job of something like Bazel; then proposed
batching small tasks before running the gate, and running it early once a change grows large. Settled
in the discussion: "one commit per batch. Every commit should have run the gate", with a commit being a
batch or a single task "based on what makes sense". Two constraints: "Currently output is very high
quality, works first time. We don't want to lose that, so we should tread carefully if batches
meaningfully change this", and "the verification loop lenses need to understand the context of
changes".

## Summary

- **Measure:** every gate run logs its duration and result in `runs.jsonl`; retro gains a gate-time
  signal and a first-time-quality signal; the report draws both. This is what tells us whether batching
  costs quality.
- **Never run the gate twice on the same code:** a pass is cached against the hash of the code it ran
  on (the records left out); `build commit` skips the run when `tasks built` already passed on that
  code. Safe in any stack, because it never guesses.
- **Affected-only checks while building, from the project's own tools:** an optional `affectedGate`
  command in `project.json`, given the changed files. The plugin doesn't work out what is affected; the
  stack does (Go's test cache, `nx affected`, `pytest --testmon`, Gradle). Bootstrap and
  `/discipline:stack` suggest one.
- **Batches:** the build loop builds several tasks, verifies each with its acceptance tests and the
  affected gate, reviews the batch once, runs the full gate once, and makes one commit carrying every
  task's trailers. A batch closes at a task limit, a changed-lines limit, a task that must stand alone,
  or before anything leaves the machine. Every commit still passes the full gate (decision above).
- **Careful by default:** without an `affectedGate`, or with `build.batch` at 1 (the default), the loop
  behaves as today. Retro proposes a larger batch only when the signals stay healthy, and a smaller one
  when batch gates start failing or findings per task rise.
- **Reviewers always know why code changed** (the maintainer: "This is fundamental"): for each unit,
  the review loop gives the reviewer, the skeptic and the delta reviewer the tasks that changed it (their
  brief, acceptance criteria, proposal and the assumptions their builders listed), or, for changes made
  outside the build loop, the commits' messages and the tasks and proposals their trailers name. Built
  first; it helps single tasks as much as batches.
- **Who pushes, read by the tools:** `commits.push` (`user` | `agent`) in `project.json`, kept in line
  with `.agents/WORKING.md` as `commits.by` is; the build loop pushes after a commit only when it is
  `agent` (never force, never the default branch without permission).
- **Build-loop follow-ups from building 0.7.0** (`.agents/STATUS.md`): the loop reviews and commits
  tasks already built and waiting for review at the start of a round; a task that adds files can add
  them to `units.json` without owning it.
- **The README says git is required**, with Subversion through git-svn.
- **From published practice** (Anthropic's verification and code-review posts, 2026): the rules that
  judge a change are read from before the change; every commit says how it was verified (`Verified:`,
  `none` included); an optional, project-specific `smoke` command that runs the app; and optional units
  that always need a person before an agent commits them (billing, authentication, credentials).
- About eight days, in thirteen build steps; part of release 0.7.0, which was never published (§Q-a).

## Assumptions

None yet: the open points are in §Q.

## Purpose fit

Serves "agents work unattended for days on accepted proposals without drift" (`docs/SPEC.md` §0): a gate
that grows slower with the codebase makes long unattended runs slower and costlier, and pushes people
to skip it. The quality bar is the constraint, not a trade: every commit still passes the full gate,
and batching stays off until the records show it doesn't cost first-time quality. No non-goal is
touched; the plugin stays standard-library only and doesn't take over the stack's build tooling.

## 1. Current state

- The full gate runs at least twice per task: `tasks built --strict` runs it
  (`plugins/discipline/src/discipline/tasks.py:765`), then `build commit` runs it again
  (`plugins/discipline/src/discipline/build.py:255`), usually on the same code: between them only the
  review state and records change, unless the review's fixer changed code.
- A round is the tasks `build plan` selects, up to `build.concurrency` (default 1)
  (`plugins/discipline/workflows/build-loop.js:172`). With concurrency 1 every task is its own round:
  build, verify with the full gate, review, full gate again, commit. With concurrency above 1, the
  round's tasks are already reviewed together and committed as one commit
  (`build-loop.js:287`), but each is verified with the full gate.
- The fast checks builders and fixers run (`fixGate`, `targetedChecks`, `affectedTests` in
  `project.json`) are prose put into prompts; no tool runs them.
- Reviewers get the unit, its diff against the tree it was last reviewed at, the lens checklists and
  the unit's earlier findings. They are told to check against the spec, decisions and proposals, but not
  which task changed the unit or why (`plugins/discipline/workflows/review-loop.js`, the review prompt).
- `runs.jsonl` records each loop run's agents, duration, tasks and repairs, but not the gate's time.

## 2. Requirements and sources

- Our rule: "Whoever commits, a commit compiles, lints clean and passes its tests (the gate, on exactly
  what is committed)" (`CLAUDE.md`, non-negotiable rules). Unchanged by this proposal.
- Merge queues batch changes and test the batch head as the established pattern: GitLab merge trains,
  bors-ng, GitHub merge queue. Difference here: we commit the batch as one commit, so no commit goes
  untested. **(verify)** before step 4, for the failure-handling comparison only.
- Affected-test tools and what they miss: Go caches test results by package inputs; `nx affected` and
  turbo work per package from the workspace graph; pytest-testmon selects by recorded coverage; none of
  them sees every non-code input (configuration, test data, environment). **(verify)** before step 3,
  for the bootstrap suggestions.

## 3. Design

### 3.1 Gate timing *(step 2)*

`tasks.run_gate` records `{kind: "gate", started, seconds, passed, scope: "full" | "affected", tree}`
for each run, appended to the current loop run's line in `runs.jsonl` (or as its own line outside a
loop). Retro adds:
- **Gate time:** median and trend of full-gate seconds per run; acts when it keeps growing.
- **First-time quality:** per batch size: share of tasks verified without a repair, confirmed findings
  per task, share of batch gates passing first time, rework within the window. The baseline is the
  history before batching. Retro proposes a smaller `build.batch` when these get worse at the current
  size, and a larger one only after a set number of healthy batches (§Q4).

The report draws gate time as a trend, and first-time quality by batch size.

### 3.2 Gate cache *(step 3)*

A pass is recorded in `.claude/review/gate.jsonl` (local, gitignored: a pass on one machine says
nothing about another's environment) as `{tree, command, at}`, where `tree` is the code tree: the
working tree snapshot (`review.snapshot_tree`) with the records left out (`docs/`, `.agents/`,
`.claude/review/`, `.claude/build/`). `run_gate` skips the run and says "the gate passed on this code at
<time>" when the same command already passed on the same tree. *(convention)* Only passes are cached;
`--no-cache` forces a run. Removing the file loses nothing but time.

### 3.3 `affectedGate` *(step 4)*

`project.json` gains `affectedGate`: a command with `{files}` (the changed files, space separated and
shell quoted), or one that reads them from standard input when `{files}` is absent. `discipline gate
[--affected] [--since <rev>]` runs the full or the affected gate; changed files are those against the
batch's base. Builders and fixers are told to run it (the prompts name the command, not prose).
Bootstrap asks for it in the stack batch and `/discipline:stack` gains a capability item: "the gate can
run only the affected checks, and in parallel". *(convention)* A project without one is unchanged.

### 3.4 Batches *(step 5)*

`project.json` `build.batch`: `{tasks: N, lines: M}`; default `{tasks: 1}`, which is today's behaviour.
The loop:
1. Builds tasks one after another (or in parallel worktrees, as today), each verified with `tasks built
   --strict --affected`: acceptance tests, tests with code, its paths, and the affected gate in place of
   the full gate.
2. Closes the batch when the next task would pass N tasks or M changed lines, when a task is marked
   `alone: true` (migrations, a change to shared configuration or the gate itself; the plan can also
   mark one), when the round has nothing more ready, or before the session stops for usage.
3. Reviews the batch's units once (with the context of 3.5).
4. Runs the full gate once (cached if nothing changed since), and makes one commit with every task's
   `Task:` and `Proposal:` trailers. *(convention)* The subject names the tasks; the body lists each
   with its title.
5. If the batch's full gate fails: one repair builder gets the gate's output and every task of the
   batch, confined to their joint paths; then the gate again. Still failing: nothing is committed, the
   tasks stay `building`, and the loop stops for a person, as a failed task does today (§Q5).

Without an `affectedGate` the batch size is 1 whatever `build.batch` says: per-task verification then
needs the full gate anyway, and batching would save nothing.

### 3.5 Review context *(step 1)*

Reviewers always know why the code they review changed (decision
`2026-12-14-gate-speed-answers-reviewers-always-know-why-code-changed.md`). `discipline review context
<unit>` prints, for the changes since the unit's last review:
- the tasks recorded as built into the unit since then (`tasks built` already records `units` and
  `built-tree`): each task's id, title, brief and acceptance criteria, its proposal (title and path), and
  the assumptions its builder listed;
- for changes no task records (made by hand, or before tasks existed): the messages of the commits that
  touched the unit's files since it was last marked, and the tasks and proposals their `Task:` and
  `Proposal:` trailers name; uncommitted changes are said to be uncommitted, with no reason recorded;
- nothing to say (a never-reviewed unit): the proposals whose tasks own the unit's paths, if any.

*(convention)* Bounded: at most the 10 most recent tasks or commits per unit, briefs cut at 60 lines,
so a long-unreviewed unit doesn't flood the prompt. The review loop adds the output to the reviewer's,
the skeptic's and the delta reviewer's prompts under "Why this changed". Reviewers judge the change
against that intent (does it do what the task asked, and nothing more) as well as against the lenses,
and don't raise the listed assumptions as questions again. A change no record explains is itself worth
a look: reviewers say so in a finding when it changes behaviour.

### 3.6 Who pushes *(step 7)*

`project.json` `commits.push`: `user` (default) or `agent`. `discipline check` fails when it disagrees
with the policy in `.agents/WORKING.md` "Git" (agents commit and push ↔ `agent`), as for `commits.by`.
When `agent`, the build loop pushes the branch after each commit (`git push` of the current branch to
its upstream; never `--force`; never the default branch unless `commits.pushDefault: true`); a failed
push is reported and stops the loop, the commit stays. Bootstrap's batch 3 question 1 writes it.

### 3.7 Build-loop follow-ups *(steps 8 and 9)*

- **Review-pending tasks first (step 8):** at the start of a round, when `build plan` lists tasks in
  `reviewPending`, the loop runs the review loop over their recorded units and commits them (when
  agents commit) before building anything new. Today it stops at once when it finds them.
- **New files and units.json (step 9):** `tasks built --strict` accepts a change to
  `.claude/review/units.json` outside the task's paths when the change only adds paths that cover files
  the task itself added (a new path in an existing unit's `paths`, or a new unit made only of them). Any
  other change to it still needs the task to own it.

### 3.8 From published practice *(steps 10 to 13)*

Sources: Osmani, "How the Claude Code team thinks about verification" (Anthropic, 2026-11-16,
https://claude.dev/blog/how-the-claude-code-team-thinks-about-verification/) and Hegazy, "Our PRs
doubled every 45 days" (Anthropic, 2026-12-08, https://claude.dev/blog/our-prs-doubled-every-45-days/).

- **The checks come from before the change (step 10).** "If a change can modify the check that judges
  it, the check is broken" (Osmani). While a task is verified and reviewed, discipline's own review
  configuration is read from the commit the task started from (its `base`), not the working tree: the
  lens checklists and overlays (`.agents/overlays/`), `.agents/review-context.md`, the units' lenses and
  context in `units.json`, the profile's lenses, and `gate`, `affectedGate`, `smoke` in `project.json`.
  A task may change them; the change applies from the next task. The review loop tells reviewers when a
  unit's change touches any of them ("this change edits the checks themselves"), and such a change is
  never reviewed under its own new rules. Outside a task (a person's change), the base is the tree the
  unit was last reviewed at. The project's own test code is not covered: tasks add tests by design.
- **`Verified:` on every commit (step 11).** "We stamp each commit with how it was verified. The stamp
  even includes 'none'" (Osmani). `build commit` writes `Verified: gate, review[, smoke][, affected]` (what
  actually ran on the committed tree); `discipline build stamp` prints the line for a person's own
  commit; `Verified: none (<reason>)` is valid. `discipline check` warns about commits since
  `commits.since` without one, as it does for commits without task trailers, and `discipline trace` and
  retro show it.
- **`smoke`, optional and project-specific (step 12).** "Running the app end to end matters more than
  tests" (Osmani), but only where there is an app to run. `project.json` `smoke`: a command that starts
  the product and checks it from outside (an HTTP check, a browser script, a CLI run). Unset, nothing
  changes. Set, `tasks built --strict` and the commit run it after the gate, and the `Verified:` line
  names it. Bootstrap asks for it only for products with something to run (web apps, services, mobile
  and desktop apps), and `/discipline:stack` gives examples; lint and tests stay the gate.
- **Units that always need a person (step 13).** Anthropic sends "anything that has to do with billing,
  handling user data, security, logging in, or managing credentials" to a person (Hegazy). A unit in
  `units.json` may set `"human": true` (default false). The build loop builds, verifies and reviews tasks
  that change such a unit as usual, but does not commit them: they wait as `approval` in `discipline
  tasks list` and `build plan`, and `discipline build approve <task> [--by <name>]` records the person's
  approval (who, when, the tree approved); `build commit` then commits them with an `Approved-by:`
  trailer. A tree that changed after approval needs approving again. Projects choose their own units;
  bootstrap suggests the areas above where the product has them.

## 4. Options considered

- **Per-task commits with the full gate on the batch head only** (the merge-queue way). Turned down by
  the maintainer: every commit must have passed the full gate (decision above).
- **Computing the affected set in the plugin** (an import graph, or units mapped to tests). Turned down:
  the plugin is standard-library only and stack-neutral, and a hand-kept mapping can pass broken code;
  the stack's own tools know the graph.
- **Per-unit gate commands reusing results while a unit's hash is unchanged.** Turned down: units don't
  record what they depend on, so a change in one can break another and still pass.
- **Bazel, Pants or Buck as a requirement.** Turned down: right for large polyglot monorepos, too many
  moving parts for most projects (E1). A project that has one plugs it in as its `affectedGate`.
- **Overlapping the gate with the review** (the gate in a worktree while reviewers read). Deferred: it
  saves waiting, not compute, and the cache and batches remove most of the waiting first.
- **Batch limit by changed lines only.** Turned down as the only trigger: the cost of a failing batch
  grows with the number of tasks to untangle more than with lines; lines stay as a second limit.

## 5. Tests and verification

- Gate cache: real git repositories in temporary folders (`tests/test_team.py` `Repo`); a pass is
  reused on the same code, not after a code change, still reused after a records-only change, not for a
  different command; `--no-cache` runs; a corrupt or missing `gate.jsonl` means a run.
- `affectedGate`: the `{files}` substitution with spaces and quotes in names, standard input when absent,
  no changed files, deleted files.
- Batches: the closing rules (N, M, `alone`, nothing ready) as pure functions with table tests; the loop
  script parses (`make lint`); a run in this repository with `build.batch` 3 on a proposal's small
  tasks, compared with the signals of earlier runs.
- Review context: tasks found per unit since its last review, none for units changed outside the loop,
  a task spanning two units listed in both.
- Retro: the gate-time and first-time-quality signals over fixture histories, including "too few
  batches to say".

## 6. Build steps

| # | Step | Estimate |
|---|---|---|
| 1 | `discipline review context`; the review loop's prompts get "Why this changed" | 1 d |
| 2 | Gate timing in `runs.jsonl`; retro's gate-time and first-time-quality signals; the report's charts | 0.5 d |
| 3 | Gate cache keyed by the code tree; `build commit` reuses `tasks built`'s pass | 0.5 d |
| 4 | `affectedGate` and `discipline gate`; builder and fixer prompts name it; bootstrap and `/discipline:stack` | 1 d |
| 5 | Batches in `build plan` and the build loop: limits, `alone`, one review, one full gate, one commit, batch repair | 1.5 d |
| 6 | Spec, README (git required, Subversion through git-svn), CHANGELOG (0.7.0, migration notes for `project.json` and `alone`), WORKING template, CLAUDE.md | 0.5 d |
| 7 | `commits.push`, its check against WORKING.md, the build loop pushing, bootstrap | 0.5 d |
| 8 | The build loop reviews and commits review-pending tasks at the start of a round | 0.5 d |
| 9 | `tasks built --strict` accepts units.json changes that only cover the task's new files | 0.5 d |
| 10 | The checks come from before the change: review configuration and gate commands read from the task's base | 1 d |
| 11 | `Verified:` trailer on every commit; `build stamp`; the check's warning; trace and retro show it | 0.5 d |
| 12 | Optional `smoke` command: run by `tasks built --strict` and the commit; bootstrap and `/discipline:stack` | 0.5 d |
| 13 | Units that always need a person: `human: true`, `build approve`, `Approved-by:` | 1 d |

Step 1 comes first (fundamental, and the batches rely on it); 5 needs 1, 3 and 4; 6 comes last.
Steps 10 to 13 come after 9 and before 6.

## Q. Questions for the user

1. **The default batch size.** Options: (a) 1 for every project, today's behaviour; a project raises it,
   and retro proposes raising it once the signals are healthy *(recommended: no project loses
   first-time quality by upgrading)*, (b) 3 tasks / 500 lines for new projects, 1 for upgraded ones,
   (c) 3 tasks / 500 lines everywhere.
2. **Tasks that depend on each other in one batch.** Options: (a) allowed: a task builds on its
   predecessor once that one passed its acceptance tests and the affected gate *(recommended: proposals'
   tasks are mostly chains, so batching only independent tasks would rarely batch at all)*, (b) only
   tasks independent of each other share a batch.
3. **This repository's own setting.** Options: (a) try `build.batch` 3 here first, on the next
   proposal, and compare the signals before recommending it to users *(recommended)*, (b) stay at 1
   until users ask.
4. **When retro may propose a larger batch.** Options: (a) after 10 batches at the current size with
   no worse first-time quality than the baseline *(recommended)*, (b) after 5, (c) never: people raise it.
5. **A failing batch gate.** Options: (a) one repair over the whole batch, then stop for a person
   *(recommended: the same as a failing task today)*, (b) split the batch and commit the tasks that pass
   on their own, (c) stop at once.
6. **Gate timing in 0.7.0.** Step 1 is small and independent. Options: (a) keep it in this proposal,
   0.8.0 *(recommended: 0.7.0 is complete)*, (b) build it into 0.7.0 so the measurements start sooner.

## Q-a. Answers

The maintainer, 2026-12-14: "Reviewers should know why something changes. This is fundamental. Let's
keep your recommendations." So: 1 (a) default batch 1, retro proposes raising it; 2 (a) dependent tasks
may share a batch; 3 (a) this repository tries `build.batch` 3 on the next proposal first; 4 (a) retro
may propose a larger batch after 10 healthy batches; 5 (a) one repair over a failing batch, then stop;
6 (a) gate timing stays in 0.8.0. Review context is built first and covers changes made outside the
build loop too. Then, on the push setting and the follow-ups: "Let's build everything we have discussed
now, it will be 0.8.0": steps 7 to 9 added the same day (the push setting makes the existing bootstrap
choice readable by the tools; the follow-ups are the two recommended before a release in STATUS). Then,
the same day: "this becomes 0.7.0. It does not exist on Github": 0.7.0 was never tagged or published,
so this proposal ships in it, answer 6 included (gate timing is in 0.7.0 with the rest). Then, after
research into published practice, the maintainer chose to close four gaps: "I think 1-3 we should fix"
(checks from before the change, a verification stamp, running the app), with "For 3, I am thinking this
is project specific, lint and test are important, smoke might be for certain types/domains", and "I
agree with gap 4. Let's add this to the batch for 0.7.0": steps 10 to 13. Decision: `docs/decisions/2026-12-14-gate-speed-answers-reviewers-always-know-why-code-changed.md`.

## Built
