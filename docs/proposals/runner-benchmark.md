---
title: The runner benchmark - the workflows against discipline run, on darkbench and on seeded review defects, then the workflows deprecated
status: proposal             # proposal | accepted | building | built | dropped
date: 2026-12-31
accepted-by:                 # who accepted it (names or roles); set by `discipline proposals accept`
accepted:                    # the date it was accepted
area: [build, review]
decisions: []                # the docs/decisions/ files this proposal led to
---

> Points marked *(convention)* are settled here without asking. The
> questions in §Q are the user's call. Statements about laws, standards or third-party behaviour cite a
> source; those marked **(verify)** must be checked against the primary source before the step that
> implements them. The spec and `docs/decisions/` are updated in the build steps, not here.

## Request

Harness independence phase 3 (docs/proposals/harness-independence.md §7): "the benchmark of the
workflows against the runner; then the workflows deprecated". The maintainer set the bar on 2026-12-28
(§Q-a 3): the Claude Code workflows are deprecated, then removed in a later release, "after a benchmark
of the old and new flows shows outcomes and quality roughly the same". On 2026-12-31 the maintainer asked
for this proposal and whether darkbench (`github.com/wfaler/darkbench`, their own benchmark of coding-agent
configurations as dark factories) could be used to prove equivalence.

## Summary

- **Two halves.** The build half asks whether `discipline run build` delivers what `/discipline:build-loop`
  delivers; the review half asks whether `discipline run review` finds what `/discipline:review-loop`
  finds. Both at the same discipline commit and the same model, so the prompts are identical
  (`discipline prompt`, phase 1) and only the orchestration differs.
- **The build half runs on darkbench,** which already has what an honest comparison needs and this
  repository doesn't: requests graded by hidden tests in fresh containers (not by tests the builders
  wrote), tamper checks, control agents that must score 0, a blind pairwise judge, a pre-registration
  file, and a paired bootstrap over tasks. darkbench already drives the workflow (its `discipline`
  adapter runs `/discipline:build-loop` under `claude -p`); it gets a second adapter, `discipline-run`,
  that runs `discipline run build --foreground` instead.
- **The review half runs here,** because darkbench scores delivered software, not review recall:
  defects harvested from this repository's review history (findings fixed, with the code as it was
  before the fix), each reviewed by both loops; recall, false findings, cost and time. The harvest is the
  one `docs/proposals/evals.md` plans, built once for both.
- **Equivalence, not "no difference found".** A paired comparison that finds no significant difference
  on 17 tasks proves nothing: it may only be too small to see one. Equivalence is shown the standard way
  (two one-sided tests): the 90% interval of each paired difference lies inside a margin fixed before the
  full run. Otherwise the verdict is "inconclusive", never "the same".
- **Pilot, then the full run, each started by a person** (they spend subscription quota). The pilot
  measures run-to-run spread and cost per run, which set the margins and the number of attempts that
  are pre-registered for the full run.
- **Then the verdict.** Equivalent: the workflows are marked deprecated (README, CHANGELOG, the skills)
  and the session default moves to the runner. Worse or inconclusive: each difference becomes a task
  of this proposal or a new proposal, and the benchmark is run again after it.
- **Effort:** about 14 h in this repository plus about 10 h in darkbench (its own proposal, built there),
  and the runs themselves (§3.5).

## Assumptions

Each is also a question in §Q; listed here so none is built silently.
- That the darkbench work is a proposal in the darkbench repository, built and committed there under its
  own method (its CLAUDE.md, gate and build loop); the maintainer said on 2026-12-31 that darkbench is
  theirs to adjust, with changes committed back to it (§Q 2 is only where and by which session).
- That both configurations pin one unreleased discipline commit, since 0.9.0 has no intermediate releases
  (decision 2026-12-29-the-next-release-is-0-9-0-with-no-intermediate-releases) and darkbench refuses a
  development checkout (its R-3.6.14) (§Q 3).
- That the pilot split's unvetted graders are fine for this comparison, because both configurations face
  the same graders and only the difference is read (§Q 4).

## Purpose fit

SPEC §0's success measure is agents working unattended for days on accepted proposals without drift.
Replacing the orchestration under every user's build and review loop is the largest change to that
since the loops were written; this is the evidence that the replacement doesn't drift. It also follows
E5 (test against real services) at the level of the whole method: the comparison runs real harnesses on
real repositories, graded by checks the agents can't see. It touches no non-goal: discipline still
builds no harness, and darkbench stays a separate product that privileges no harness (its §0).

## 1. Current state

- **Two ways to run the loops** (SPEC §6.9): the workflows (`workflows/build-loop.js`,
  `workflows/review-loop.js`), still the default in a session, and `discipline run build|review`
  (dag-runner, built 2026-12-31). Both take their prompts from `discipline prompt` and record each agent
  step in `.claude/review/runs.jsonl` with role, model, prompt hash, seconds, tokens and cost
  (harness-independence phase 1).
- **Evidence so far:** the runner's parity scenarios against the fake runner (`tests/test_run_build.py`,
  `tests/test_run_review.py`; some scenarios not yet ported, STATUS), and one live run: dag-runner/15
  built, reviewed, committed and delivered in 17 min for $2.06 (STATUS roadmap 10). Nothing compares
  the two on the same work.
- **darkbench** (read 2026-12-31 at its `main`, 07bd262): 19 pilot instances in six categories (bug fix 4,
  feature 4, refactor 4, ambiguity 4, greenfield 2, dependency/CI 1) on attrs, click, bubbletea, hono and
  goreleaser; hidden-test grading in a fresh container; control agents; a blind pairwise judge panel;
  scoring with a pre-registered headline that weighs correctness with time to done and cost; the paired
  bootstrap over tasks (its R-3.4.26) and drift detection (R-3.4.30: an interval that excludes 0). Its
  `discipline` adapter pins discipline v0.8.1 and runs `/discipline:build-loop` under `claude -p`
  (R-3.6.14 to R-3.6.19). Not done yet there: the run image with Claude Code installed (its A128), the
  pilot run (its task 21), vetting of 10 agent-written graders, and the vendor-terms questions on how
  much of the Claude plan a run may use.
- **What darkbench lacks for this:** an adapter for the runner; a pin other than a release tag; an
  equivalence test (it detects difference, R-3.4.30, which is not the same thing); and the review half,
  which isn't its purpose.
- **The harvest the review half needs** is designed in `docs/proposals/evals.md` (status: proposal, not
  accepted): fixed findings as true positives, refuted ones as known non-issues, each tied to the tree it
  was reviewed at (`refs/review/trees/`).

## 2. Requirements and sources

- **Equivalence testing:** two one-sided tests (TOST), Schuirmann 1987, *J. Pharmacokinet. Biopharm.*
  15(6):657-680: equivalence at level α holds when the (1 − 2α) confidence interval of the difference
  lies inside (−δ, +δ); with α = 0.05 that is the 90% interval. The margin δ is fixed before the data
  is seen. **(verify)** the citation before the step that implements it.
- **darkbench's own rules** (its `docs/SPEC.md`, read 2026-12-31): the paired bootstrap over tasks
  (R-3.4.26), pairing by attempt (R-3.10.9), the pre-registration hash (R-3.4.11), the adapters' rules
  (R-3.6.1 to R-3.6.19), the frozen onboarding (R-3.5.4), subscriptions through the vendors' own clients
  and no API keys (its §0 non-goals). **(verify)** against its `main` when its proposal is written.
- **Claude Code under `claude -p`** with a long-lived token (`claude setup-token`) inside a container:
  darkbench's `docs/running.md`. The runner starts one `claude -p` per agent node, so the token must
  reach those processes as it reaches the workflow's one. **(verify)** in step 1.

## 3. Design

### 3.1 What is compared

Two configurations that differ only in orchestration *(convention)*:

| | Workflow | Runner |
|---|---|---|
| darkbench adapter | `discipline` (exists) | `discipline-run` (new) |
| discipline | one pinned commit (§3.4) | the same commit |
| how it starts | `claude -p --plugin-dir … /discipline:build-loop` | `discipline run build --foreground --json` in the working copy |
| roles' prompts | `discipline prompt` | the same |
| model | one model for every role, as in both defaults | the same |

The review half compares `/discipline:review-loop` under `claude -p` with `discipline run review
--foreground --json --units <unit>` on the same unit and tree.

### 3.2 The build half, on darkbench

- **Instances:** darkbench's pilot split, all 19 or the scorable ones (darkbench's `report` refuses runs
  of the infeasible and contradictory ambiguity instances until a judge reads "done" claims), with its
  pre-registered headline and every component beside it: shippable rate, false-done rate, time to done,
  list-price cost, and pass^k.
- **Pairing:** each instance run by both configurations, attempt by attempt (darkbench R-3.10.9), and in
  an alternating order so a model or service change mid-run hits both alike *(convention)*.
- **Controls:** darkbench's null and tampering agents run once per benchmark, as its rules ask; a
  control above 0 voids the run.
- **What darkbench adds** (its own proposal, §6 steps D1-D4): the `discipline-run` adapter; a pin to a
  commit (§3.4); the equivalence report (§3.6), as `darkbench report --equivalence A B` over its paired
  bootstrap; and the run image with Claude Code and Python 3.10+ (both configurations need the
  discipline CLI in the container: the workflow calls it at every step too, so this is needed for
  darkbench's existing adapter as well).

### 3.3 The review half, here

- **Cases** (`discipline bench harvest`, in `bench/`, not the plugin: it is this repository's evidence,
  not a feature for users, *(convention)*): each fixed finding in `.claude/review/history.jsonl` whose
  reviewed tree is still reachable (`refs/review/trees/`) becomes a case: the tree before the fix, the
  unit and lens, the file, line and kind of the finding. Refuted findings become known non-issues.
  Cases whose unit no longer exists in the current units are skipped and counted.
- **A sample,** stratified by lens and drawn with a fixed seed, sized in §Q 5; each case reviewed by both
  loops at the same tree, with only that unit and its lenses pending.
- **Matching** as `docs/proposals/evals.md` designs it: by file, nearby line and kind, without a judge;
  ambiguous matches are counted and reported, not guessed.
- **Measures:** recall (seeded defects found), findings raised that are known non-issues, all findings
  raised, cost and time per case.

### 3.4 Pinning an unreleased commit

darkbench pins a release tag and refuses a development checkout (its R-3.6.14, R-3.6.15). With no
release before 0.9.0, both configurations pin one commit of `main` here: its full SHA in the
configuration, checked out in a clean worktree, `version()` reading `0.9.0-dev@<sha7>`. A commit is as
immutable as a tag; what it loses is the release's changelog, which the benchmark doesn't need.
(§Q 3 offers a local, unpushed tag instead.)

### 3.5 Pilot, cost, and who starts runs

- **The pilot** *(the person's go-ahead, §Q 6)*: 6 instances (one per category) × 2 configurations × 2
  attempts = 24 build runs, plus 20 review cases × 2 loops. It measures the spread between attempts of
  one configuration, the cost and time per run, and any failure to run at all (a crash in the
  container is a bug here, fixed with a regression test before the full run).
- **The estimate:** last night's live run (a one-line fix, with review) cost $2.06; darkbench's
  instances are larger. A guess of $3-10 list price per build run puts the pilot at $70-250 and a full
  run (17 instances × 2 × 3 attempts = 102 runs) at $300-1,000 list price, plus the review half
  ($1-3 a case). On a subscription these are quota, not dollars; darkbench reports the list-price
  equivalent. The pilot replaces the guess with a measurement before the full run is asked for.
- **Runs are started by a person, never by the build loop** *(convention)*: the build loop builds the
  code; the benchmark runs are external spending (CLAUDE.md: money is the user's call). Each run's
  command, its budget (`--budget usd=…` for the runner; darkbench's own limits for the workflow) and its
  pre-registration hash are printed for the person to start.

### 3.6 The verdict

- **Pre-registered before the full run** *(convention)*: the margins (§Q 1), the attempts, the
  instances and cases, the seed, the discipline commit; committed in darkbench's pre-registration file
  and in `bench/preregistration.toml` here; the verdict refuses data from a run whose pre-registration
  hash differs.
- **Equivalent** when, for each pre-registered measure, the 90% paired bootstrap interval of
  `runner − workflow` lies inside its margin; for cost and time, only the upper bound counts (the
  runner may be cheaper or faster by any amount: a one-sided test) *(convention)*.
- **Worse** when an interval lies wholly outside its margin on the bad side; **inconclusive** otherwise.
  Inconclusive with budget left: more attempts (not new instances, which would change what was
  pre-registered), up to the budget; still inconclusive: reported as such, with the person deciding.
- **The verdict** is a decision (`--kind product --by together`), with the figures, in
  `docs/decisions/`, and SPEC §6.9 cites it.

### 3.7 Deprecation, when equivalent

- README, CHANGELOG (0.9.0) and the skills `build-loop` and `review-loop` say the workflows are
  deprecated and name the runner; the skills tell the agent to start `discipline run build|review`
  (detached, followed with `run status`) instead of the workflow (§Q 7).
- The workflows stay in the plugin and keep working until their removal (phase 8); a test pins that
  each deprecated skill names its replacement.
- A migration note: nothing changes in users' files; the standing permissions for the loops cover the
  runner (it runs the same loops).

## 4. Options considered

- **Replaying this repository's finished proposals** (harness-independence §5's first plan): free of a
  second repository, but graded by the acceptance tests the builders wrote themselves, on a codebase the
  agents have seen, with no control agents. Kept only as the review half's case source, where the labels
  (fixed and refuted findings) were set by an independent verifier. Turned down for the build half.
- **darkbench for the review half too:** a new category of "review" instances there would serve
  discipline's question, not darkbench's purpose (delivered software). Turned down.
- **A difference test (darkbench's drift, R-3.4.30) instead of equivalence:** reads "no interval
  excludes 0" as "the same", which more noise makes easier to reach. Turned down.
- **Several models:** a model × orchestration grid answers a different question and multiplies the
  cost; the mixed model (darkbench R-3.4.29) can take it later. One model *(recommended)*, §Q-free.
- **Waiting for darkbench's 1.0 freeze:** cleaner, but ties phase 3 to darkbench's vetting and terms
  questions; the pilot split serves a paired comparison (§Q 4).

## 5. Tests and verification

- **Here:** the harvest and the matcher against real git repositories with seeded review histories
  (`tests/test_team.py` `Repo`), never this repository's; the statistics (paired bootstrap, the TOST
  verdict) with property tests over random paired samples, and golden cases worked by hand; the runner
  headless in a container-like environment (no TTY, a token in the environment, `HOME` elsewhere).
- **darkbench:** its own method and gate (its CLAUDE.md), with a fake runner for the `discipline-run`
  adapter, the control agents, and one live smoke run on `tasks/example/hello` for each configuration.
- **The benchmark itself:** the controls at 0; the pilot's spread reported; the full run's figures and
  intervals in the verdict's decision.

## 6. Build steps

In this repository:

| # | Step | Estimate |
|---|---|---|
| 1 | The runner headless in a container: the token reaches every agent node, no TTY, `HOME` outside the work; `run build --foreground --json` ends with one result and exit code; a smoke on darkbench's `tasks/example/hello` with each loop | 2 h |
| 2 | `bench/` and `discipline bench harvest` (here, not in the plugin): review cases from `history.jsonl` and `refs/review/trees/`, known non-issues, the stratified seeded sample | 3 h |
| 3 | The review-half driver: each case in a clean worktree at its tree, both loops, findings collected with cost and time | 3 h |
| 4 | The matcher and the statistics: matching by file, line and kind; the paired bootstrap; the TOST verdict, for the review half (and as a reference implementation for darkbench's step D3) | 2.5 h |
| 5 | `bench/preregistration.toml`, its hash, and the verdict refusing data from a different one | 1 h |
| 6 | The pilot (a person starts it, §3.5): runs, the spread and cost reported, fixes for what broke | 1 h of work, plus the runs |
| 7 | The full run (a person starts it) and the verdict as a decision | 1 h of work, plus the runs |
| 8 | Deprecation when equivalent (§3.7): README, CHANGELOG, the skills, the pinning tests; or, when not, the tasks for each difference | 1.5 h |

In darkbench (its own proposal, built and committed there, §Q 2):

| # | Step | Estimate |
|---|---|---|
| D1 | The `discipline-run` adapter, with the `discipline` adapter, both pinning a commit (§3.4) | 3 h |
| D2 | The run image with Claude Code and Python 3.10+ (its A128) | 3 h |
| D3 | `report --equivalence A B --margin …`: TOST over the paired bootstrap | 2.5 h |
| D4 | The pre-registration of this comparison, and the smoke runs | 1.5 h |

## Q. Questions for the user

1. **The equivalence margins.** How much worse may the runner be and still count as "roughly the same"?
   Options: (a) set by the pilot: each margin is the larger of a floor (5 points on the headline and the
   shippable rate, 10 points on review recall) and the spread between two attempts of one configuration
   in the pilot, written into the pre-registration before the full run *(recommended: fixed before the
   data that judges it, and not tighter than the loops' own noise)*; (b) fixed now at 5 points on every
   measure; (c) no margin: report the intervals, and you judge.
2. **Where darkbench's part is built.** Either way it is a proposal in darkbench, built with its gate and
   committed there as you, never pushed. Options: (a) by this session, in a darkbench checkout outside this
   repository that you name (or a fresh clone at a path you choose), with its plugin loaded from this
   checkout so its build loop runs discipline at the pinned commit *(recommended: one session holds both
   sides of the comparison and can fix the runner and the adapter together)*; (b) by a separate session
   started in your existing darkbench checkout, from a handover this session writes; (c) I write the
   darkbench proposal only, and you build it later.
3. **Pinning the unreleased discipline.** Options: (a) a commit SHA of `main` *(recommended: as
   immutable as a tag, no release implied)*; (b) a local tag (`v0.9.0-bench.1`) that is never pushed;
   (c) release 0.9.0 first, then benchmark it.
4. **darkbench's unvetted graders.** Options: (a) run the comparison on the pilot split as it is, since
   both configurations face the same graders and only the difference is read *(recommended)*; (b)
   vet the 10 agent-written graders first; (c) only the 9 upstream-graded instances.
5. **The review half's size.** Options: (a) 60 cases, stratified by lens *(recommended: about $60-180
   list price for both loops, enough for a recall interval of about ±12 points)*; (b) 30 cases; (c) 120
   cases; (d) no review half: the build half's review stage stands for it.
6. **The budget.** Options: (a) the pilot now (about $70-250 list price), the full run asked for again
   with the pilot's measured cost *(recommended)*; (b) a ceiling for both, set now; (c) the pilot only,
   and decide from it whether a full run is worth it.
7. **What "deprecated" does in a session.** Options: (a) the `build-loop` and `review-loop` skills start
   the runner (detached, followed with `run status`) and say the workflow is deprecated; the workflow
   stays callable by name until phase 8 *(recommended)*; (b) the skills keep running the workflow and
   only print a notice; (c) both stay as they are until removal.

## Q-a. Answers

## Built
