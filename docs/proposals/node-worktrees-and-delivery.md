---
title: Node worktrees and delivery - rebase, squash, pull requests and merge queues, detect then ask (harness-independence phase 5)
status: building             # proposal | accepted | building | built | dropped
date: 2027-01-01
accepted-by: [Wille Faler]   # who accepted it (names or roles); set by `discipline proposals accept`
accepted: 2027-01-01         # the date it was accepted
area: [build]
decisions: []                # the docs/decisions/ files this proposal led to
---

> Points marked *(convention)* are settled here without asking. The
> questions in §Q are the user's call. Statements about laws, standards or third-party behaviour cite a
> source; those marked **(verify)** must be checked against the primary source before the step that
> implements them. The spec and `docs/decisions/` are updated in the build steps, not here.

## Request

Wille Faler, 2027-01-01: "write the phase 5-8 proposals while the pilot runs". Phase 5 of
docs/proposals/harness-independence.md §7: "Worktrees for every node, delivery by rebase and squash,
pull requests and merge queues, detect then ask (run worktrees and merge moved to phase 2)". The
direction is that proposal's §3.6 and its §Q-a 9: "agents commit automatically under a branching
strategy; merge, rebase and squash all allowed, merge the default for runs and squash for proposal
branches; whether unfinished work may reach the target is detected from CI, then asked, then the safe
default." Phase 2 built a worktree and branch per run, claims and delivery by merge (decision
2026-12-31-runs-get-their-own-worktrees-in-phase-2-and-the-runner-needs); the rest is this phase.

## Summary

- **A `delivery:` block in the project settings:** `{unit: run | proposal, via: merge | pr, integrate:
  merge | rebase | squash, queue: local | merge-queue}`. Absent, it is exactly what phase 2 does
  (`run`, `merge`, `merge`, `local`), so no user repository changes behaviour on upgrade (§Q 1).
- **Squash for proposal branches:** with `unit: proposal`, runs deliver to a branch per proposal
  (`discipline/proposal/<name>`); when its last task is done, the branch is squashed into the target as
  one gated commit carrying every `Task:` and `Proposal:` trailer, with each task's tree pinned so its
  diff stays recoverable. This automates what `commits.granularity: proposal` today leaves to a person.
- **Rebase, gated per commit:** every rebased commit passes the gate on its new tree before the target
  moves (the gate cache makes repeats cheap); the map from old to new commit IDs is recorded, so ledger
  trees, task `base` fields and evidence still resolve. Rebasing without that is refused (§Q 4).
- **Pull requests:** `via: pr` pushes the run's or proposal's branch and opens a pull request with `gh`,
  its body written from the records (tasks, review outcome, assumptions, cost); CI gates it, a person
  merges it by default (§Q 2, §Q 3). `queue: merge-queue` puts it in GitHub's merge queue (§Q 6).
- **Node worktrees:** read-only nodes (reviewers, skeptics, verifiers) run on a detached worktree pinned
  at the tree they review; every node's work in progress is checkpointed as a tree under
  `refs/discipline/`, never a commit, so a crash loses nothing (§Q 5).
- **Detect, then ask:** `/discipline:bootstrap` and `/discipline:upgrade` read the project's CI (a deploy
  on every push to the target, or releases on tags), say what they found, ask "Does every commit on
  <target> reach users?" when they can't tell, and fall back to the safe side (`unit: proposal`, `via:
  pr`) with no answer.
- **Effort:** about 30 h in nine steps; GitHub only through `gh` in this phase (§Q 7).

## Assumptions

- That phase 5 needs no benchmark: the default stays phase 2's merge delivery, which phase 3 compares;
  each new mode is proved by tests against real repositories and one live run (§5).
- That a GitHub repository the maintainer chooses (a throwaway one) is available for the live pull
  request run, with `gh` logged in (§Q 3).
- That other forges (GitLab, Gitea, Bitbucket) come later, as adapters behind the same `via: pr` (§Q 7).

## Purpose fit

SPEC §0: agents working unattended for long stretches, with "main is never broken". Today that holds
only for teams that let every gated batch land on their branch directly. Teams whose every commit ships
(continuous deployment) need work to stop at a pull request, or to land as one squashed change per
feature; teams with merge queues need the queue to gate. Without this phase, discipline suits only
tag-releasing projects like this one. Nothing here touches a non-goal; nothing is pushed or merged
that the project's settings don't allow.

## 1. Current state

- **Run worktrees and delivery by merge** (`plugins/discipline/src/discipline/worktrees.py`; SPEC §6.9
  "Run worktrees, claims and delivery", docs/SPEC.md:1350): `create` (worktrees.py:451) makes
  `discipline/run/<run>` in `.discipline/worktrees/<run>/`; `deliver` (worktrees.py:602) takes the
  `delivery` lock (`build.deliveryWait`, worktrees.py:586) and fast-forwards the target, or merges it
  `--no-ff` in a temporary worktree and gates that tree (`_merge`, worktrees.py:655; decision
  2026-12-31-a-delivery-merges-in-a-temporary-worktree-and-gates-it-throu). Nothing is pushed or
  forced; "Rebase, squash and pull requests are phase 5" (docs/SPEC.md:1407).
- **The build pipeline's delivery** (`run_build.py:788`): one `deliver` node after each batch commit,
  then `build push` when `commits.push` is `agent` (`build.py:1237`: the current branch to its
  upstream, never forced, refused on the default branch unless `commits.pushDefault`).
- **Commit granularity** (`build.py:118`, `config.py:545`, docs/proposals/traceability.md):
  `commits.granularity: task | proposal` is a recorded setting; "per proposal means a branch per
  proposal, a commit per task on it, squash-merged". Nothing in the CLI makes the proposal branch or
  squashes it: a person does (decision 2026-12-01-this-repository-commits-per-task-on-main keeps this
  repository per task, on main).
- **Node worktrees:** builders get a worktree only when `build.concurrency` > 1 (`build prepare
  --worktree`, build.py:378; their changes come back as a patch); otherwise they, and every reviewer,
  work in the run's worktree. Read-only nodes rely on `review touched` and the guard hook (Claude Code
  only), not on a pinned tree. No checkpoints: a builder that dies leaves its edits, uncommitted, in
  the worktree it had.
- **CI:** bootstrap asks which CI system and how the product ships (skills/bootstrap/SKILL.md, the
  stack table's row 5) and makes CI run the gate; it doesn't read whether pushes deploy.
- **Records that name commits:** task `base` and `built-tree` fields, the review ledger's trees
  (`refs/review/trees/`), the runs log, `Fixes:` trailers, `discipline trace` and the rework signal
  (blame over the first-parent line). A rewrite of commits must keep all of them resolvable.

## 2. Requirements and sources

- **git:** a branch can be checked out in one worktree at a time (https://git-scm.com/docs/git-worktree);
  `git rebase` reports old and new IDs to the `post-rewrite` hook
  (https://git-scm.com/docs/githooks#_post_rewrite); `git merge --squash` stages a branch's changes
  without a merge commit (https://git-scm.com/docs/git-merge#Documentation/git-merge.txt---squash);
  `git bisect --first-parent` follows first parents only (https://git-scm.com/docs/git-bisect).
  **(verify)** each on the git the tests run.
- **GitHub CLI:** `gh pr create --base --head --title --body-file`, `gh pr view --json
  state,mergeStateStatus,statusCheckRollup`, `gh pr merge --auto --merge|--squash|--rebase`
  (https://cli.github.com/manual/gh_pr_create, https://cli.github.com/manual/gh_pr_merge) **(verify)**.
  Authentication is the person's `gh auth login` or `GH_TOKEN`; a fine-grained token needs "Contents:
  write" and "Pull requests: write" on the repository **(verify)**.
- **Merge queue:** GitHub's merge queue gates each merge on the result of merging it after those ahead
  of it; a pull request enters it through auto-merge when the branch's protection requires the queue
  (https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/configuring-pull-request-merges/managing-a-merge-queue)
  **(verify)**; CI must also run on `merge_group` events **(verify)**.
- **Detecting deployment:** GitHub Actions' `on: push: branches` and `on: push: tags`, and
  `environment:` on a job, are what a deploy-on-push or a release-on-tag workflow looks like
  (https://docs.github.com/en/actions/writing-workflows/workflow-syntax-for-github-actions) **(verify)**;
  other CI systems are read only as far as their files say it plainly, else the question is asked.

## 3. Design

### 3.1 The `delivery:` settings *(convention: names)*

- `delivery: {target, unit, via, integrate, queue}` in `.claude/review/project.yaml` (after phase 6,
  wherever the project's settings live). Each key optional; absent means phase 2's behaviour: `target`
  the branch the primary worktree has checked out, `unit: run`, `via: merge`, `integrate: merge`,
  `queue: local`. The schema refuses unknown values; `discipline check` refuses combinations that
  can't work (`queue: merge-queue` without `via: pr`; `via: pr` with no remote) with one line each.
- `unit: proposal` with `commits.granularity: task` (or the reverse) is a `discipline check` warning
  naming both *(convention: `delivery.unit` decides; the granularity setting stays for records)*.
- `discipline pipelines` fills the build pipeline's delivery stage from these, as it fills batches from
  `build:` today; a project copy that differs gets the existing settings-drift warning.

### 3.2 Squash and proposal branches (`unit: proposal`, `integrate: squash`)

- A run scoped to a proposal (or a task of one) delivers to `discipline/proposal/<name>`, made from the
  target when it doesn't exist; its batches land there by phase 2's merge delivery, gated as today.
- When the proposal's last task is done (built, reviewed, committed on the proposal branch), a
  `squash` node: in a temporary worktree at the target, `git merge --squash` of the proposal branch,
  the full gate on that tree, one commit "<proposal title>" with every task's `Task:` trailer, the
  `Proposal:` trailer, `Approved-by:` where any task needed it, and `Verified:` from the gate that ran;
  the target moves as phase 2's delivery moves it (fast-forward or compare-and-swap, never forced).
- Each task's committed tree is pinned under `refs/discipline/tasks/<proposal>/<NN>` before the squash,
  and the task file's `built-tree` points at it, so `discipline trace` and the ledger still show each
  task's own diff *(convention)*. The proposal branch is kept until the squash is delivered, then
  deleted locally (never on the remote unless `commits.push` is `agent`).
- `via: pr` with `unit: proposal`: the proposal branch is pushed and its pull request opened when its
  first batch lands, marked ready when the last task is done; merged by squash (§3.4).

### 3.3 Rebase, gated per commit (`integrate: rebase`)

- In a temporary worktree at the run's branch: `git rebase <target>`; then each rebased commit, oldest
  first, is checked out and gated (the gate cache skips a tree that passed before); only when all pass
  does the target move to the last. A conflict or a failing commit stops delivery, the target
  untouched, the run's branch as it was (the rebase happened in the temporary worktree).
- The old-to-new map (from `post-rewrite`, or `git rev-list` pairs when no hook runs) is written to
  `<git common dir>/discipline/rewrites.jsonl` and into the run's record; the readers of commit IDs
  (task `base`, evidence, `Fixes:`, `discipline trace`) look an old ID up there when it is gone
  *(convention)*. Ledger trees are trees, not commits, so they resolve unchanged.
- The time the per-commit gates took is shown in the run's report and `run status`, so a project sees
  what rebase costs it.

### 3.4 Pull requests (`via: pr`)

- After a batch commit (or the squash), a `pr` node: `git push` of the run's (or proposal's) branch to
  its remote (never the target, never forced), then `gh pr create` the first time, `gh pr edit` after;
  the title from the records, the body from a template filled from the records: the tasks and their
  briefs' first lines, the review's outcome (findings fixed, open questions), the assumptions built,
  the gate that ran, cost and time *(convention)*. An agent writes none of it.
- The run then reads the pull request's state (`gh pr view --json …`) when it closes and on `run
  status`: checks passing, merged, closed. It doesn't wait for CI: the run ends "delivered as pull
  request #N" and exits 0 when nothing else is left (decision 2027-01-01, exit codes).
- **Who merges** (§Q 2): by default a person. With `delivery.autoMerge: true` the node runs `gh pr
  merge --auto` with `integrate`'s method, so GitHub merges once the required checks pass; with
  `queue: merge-queue`, auto-merge enters the queue (§Q 6).
- Pushing a branch for a pull request is a push: `via: pr` needs `commits.push: agent`; the default
  branch is never pushed (`commits.pushDefault` stays false and is still refused by `build push`)
  (§Q 3).

### 3.5 Node worktrees and checkpoints

- **Read-only nodes** (reviewer, skeptic, second verifier, delta reviewer) run in a detached worktree at
  the tree they review, made from the run's worktree and removed after the node *(convention)*; an edit
  there can't reach the run's branch, and `review touched` still fails the node if one is made. This
  is the same for every runner, so it also covers Pi's read-only roles (phase 4) and harnesses with no
  guard hook.
- **Writing nodes:** as today (the run's worktree, or a task worktree when `build.concurrency` > 1),
  unless §Q 5 chooses otherwise.
- **Checkpoints:** when a writing node ends for any reason other than `ok` (a stall, a ceiling, a
  crash, `run stop`), the worktree's tree is stored as `refs/discipline/checkpoints/<run>/<node>` (a
  tree object via `git write-tree` on a temporary index, never a commit on any branch), and the repair
  or resume can start from it *(convention)*. `discipline build cleanup` and `run` removal prune them
  after 14 days.
- `worktreeSetup` runs in every worktree a node gets, as it runs in a run's today; a project whose
  setup is slow sees it in the node's time.

### 3.6 Detect, then ask

- `discipline delivery detect [--json]` reads the CI files it knows (GitHub Actions first; GitLab CI's
  `rules`/`only` on the default branch and on tags next) and reports, with the file and line: deploys
  on every push to <target> / releases on tags / can't tell. Bootstrap and `/discipline:upgrade` run
  it, show what it found, and ask "Does every commit on <target> reach users?" only when it can't tell.
  - every commit ships: `unit: proposal`, `via: pr` (unfinished work never reaches the target);
  - tags ship: `unit: run`, `via: merge` (phase 2's behaviour);
  - no answer: the safe side, `unit: proposal`, `via: pr`, written with a comment saying why.
- An existing project with no `delivery:` keeps phase 2's behaviour until `/discipline:upgrade` asks
  (§Q 1); the CHANGELOG's 0.9.0 section tells users to run it.

## 4. Options considered

- **Rebase gating only the tip:** faster, but every rebased commit lands on the first-parent line, so
  commits the gate never saw would be on main: it breaks "main is never broken"
  (harness-independence §3.6). Refused, as that proposal says.
- **Waiting in the run for CI and merging itself:** a run would hold its worktree and claims for as long
  as CI takes; GitHub's auto-merge and merge queue do the waiting without discipline (§3.4).
- **A worktree for every writing node always:** cleanest isolation, but `worktreeSetup` (installing
  dependencies) then runs once per task even at `build.concurrency` 1; kept as §Q 5 (b).
- **Squash without pinning task trees:** simpler, but `discipline trace`, the ledger and the rework
  signal would lose each task's own diff; pinning costs a ref per task.
- **Every forge at once:** GitLab's `glab`, Bitbucket and Gitea differ in merge request states and
  queues; GitHub first, behind one `via: pr` interface (§Q 7).
- **Changing this repository's delivery:** it releases on tags, so `run`/`merge` is what detection says
  and what the maintainer chose (harness-independence §3.6); no change (§Q 8).

## 5. Tests and verification

- Every git path against real repositories in temporary folders (`tests/test_team.py` `Repo`), never
  mocked (E5): squash with trailers and pinned task trees; rebase with a commit that fails only after
  rebasing (the target stays put); a conflict mid-rebase; the rewrite map read back by `trace` and
  the task fields; a read-only node's edit on its pinned worktree not reaching the run branch;
  checkpoints written and pruned.
- `gh` is a fake executable in the tests (its JSON recorded from the real one in step 4), as the
  runners' harnesses are; the pull request body is pinned by a golden test.
- `delivery detect` over fixture CI files: deploy on push, release on tags, both, neither, an unknown CI
  system.
- The settings: the schema, the refused combinations, absent = phase 2's behaviour (a regression test:
  a run with no `delivery:` delivers exactly as today).
- **Live, with the maintainer's go-ahead:** one run with `via: pr` and `unit: proposal` on a throwaway
  GitHub repository the maintainer names (§Q 3), through to a squash-merged pull request; one rebase
  delivery in a local repository.

## 6. Build steps

| # | Step | Estimate |
|---|---|---|
| 1 | `delivery:` settings: schema, defaults = phase 2, refused combinations, the pipeline filled from them, the drift warning (§3.1) | 2 h |
| 2 | Proposal branches and squash delivery with pinned task trees and trailers (§3.2) | 5 h |
| 3 | Rebase delivery gated per commit, the rewrite map and its readers (§3.3) | 5 h |
| 4 | Pull requests with `gh` and merge requests with `glab` (§Q-a 7): push, create/edit, the body from the records, state in `run status`, `autoMerge` (§3.4) | 8 h |
| 5 | Merge queue through auto-merge, refused combinations, docs on `merge_group` CI (§3.4, §Q 6) | 2 h |
| 6 | Read-only nodes on pinned worktrees; checkpoints and their pruning (§3.5) | 4 h |
| 7 | `discipline delivery detect`; bootstrap and upgrade ask and write `delivery:` (§3.6) | 3 h |
| 8 | SPEC §6.9 (delivery), README, CHANGELOG 0.9.0 (what users should run), `/discipline:working` | 2 h |
| 9 | The live runs (§5), results in this proposal's Built section | 2 h + runs |

## Q. Questions for the user

1. **Existing projects after the upgrade.** A project with no `delivery:` block. Options: (a) behaves
   exactly as phase 2 (merge to its branch) until `/discipline:upgrade` asks and writes the block
   *(recommended: users' repositories are someone else's; nothing changes without them)*; (b) upgrade
   detects and writes the block automatically, reporting what it chose; (c) the safe side (`proposal`,
   `pr`) by default from 0.9.0, with a migration note.
2. **Who merges a pull request.** Options: (a) a person, always, unless the project sets
   `delivery.autoMerge: true` *(recommended: an agent-opened pull request is the point where people
   look; auto-merge is one line for teams that want it)*; (b) auto-merge on by default when CI is
   required by branch protection; (c) pull requests opened as drafts, a person marks them ready and
   merges.
3. **Pushing for pull requests, and the GitHub access it needs.** `via: pr` means agents push branches
   (never the default one) and call GitHub with the person's `gh` login or a token with "Contents:
   write" and "Pull requests: write". Options: (a) `via: pr` requires `commits.push: agent`, the
   default branch stays refused, and the live test runs on a throwaway repository you name *(recommended:
   one push policy, no second switch)*; (b) a separate `delivery.push` setting so pull requests can be
   pushed while `commits.push` stays `user`; (c) agents prepare the branch and the body, and a person
   runs one printed `gh pr create` command.
4. **Rebase.** Options: (a) offered, not a default, each rebased commit gated before the target moves,
   refused otherwise *(recommended: keeps main's every commit gated; costs a gate per commit, mostly
   cached)*; (b) left out of phase 5 (merge and squash only).
5. **Node worktrees.** Options: (a) read-only nodes on a pinned worktree, checkpoints for every writing
   node, writing nodes in their own worktree only when `build.concurrency` > 1 as today *(recommended:
   isolation where it's cheap; `worktreeSetup` doesn't run per task at concurrency 1)*; (b) every node
   its own worktree always; (c) checkpoints only.
6. **Merge queues.** Options: (a) supported through auto-merge when the target's protection requires the
   queue, `queue: merge-queue` checked against `via: pr` *(recommended: GitHub does the queueing)*;
   (b) the local delivery lock only in phase 5, merge queues later.
7. **Forges.** Options: (a) GitHub only, through `gh`, in phase 5; others as adapters behind `via: pr`
   later *(recommended: the licence and repositories you have are on GitHub)*; (b) GitHub and GitLab
   (`glab`) now.
8. **This repository.** Options: (a) unchanged: `unit: run`, `via: merge`, agents commit, you push (it
   releases on tags) *(recommended)*; (b) move it to proposal branches and pull requests, to use the new
   path every day.

## Q-a. Answers

Wille Faler, 2027-01-01, asked as multiple choice.

1. (a) A project with no `delivery:` block behaves exactly as phase 2 until `/discipline:upgrade` asks
   and writes the block.
2. (a) A person merges a pull request, unless the project sets `delivery.autoMerge: true`.
3. (a) `via: pr` requires `commits.push: agent`; the default branch stays refused; the live test runs on
   a throwaway repository the maintainer names.
4. (a) Rebase is offered, not a default, each rebased commit gated before the target moves.
5. (a) Read-only nodes on a pinned worktree, checkpoints for every writing node, writing nodes in their
   own worktree only when `build.concurrency` > 1.
6. (a) Merge queues through auto-merge when the target's protection requires the queue.
7. **(b) GitHub and GitLab now**, not the recommendation: pull requests through `gh` and merge requests
   through `glab`, behind `via: pr`. Step 4 covers both forges (its estimate grows to about 8 h), and the
   live run of step 9 includes a throwaway GitLab project the maintainer names. GitLab's merge trains
   are its merge queue for §Q 6 **(verify)**.
8. (a) This repository is unchanged (`unit: run`, `via: merge`), with the maintainer's note: "whether
   agent pushes should depend on whether it is turned on or not, not blanket 'human pushes'". Pushing
   follows `commits.push` wherever the method describes it, here and in the docs and skills: nothing
   states "a person pushes" as a rule of the method; this repository's `commits.push: user` is its
   setting, changeable like any other.
- Accepted by Wille Faler, 2027-01-01. Recommendations accepted.

## Built
