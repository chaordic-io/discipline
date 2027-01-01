---
title: Start on acceptance - a local watcher, a CI job, then the Claude Code workflows removed (harness-independence phase 8)
status: accepted             # proposal | accepted | building | built | dropped
date: 2027-01-01
accepted-by: [Wille Faler]   # who accepted it (names or roles); set by `discipline proposals accept`
accepted: 2027-01-01         # the date it was accepted
area: [build, method]
decisions: []                # the docs/decisions/ files this proposal led to
---

> Points marked *(convention)* are settled here without asking. The
> questions in §Q are the user's call. Statements about laws, standards or third-party behaviour cite a
> source; those marked **(verify)** must be checked against the primary source before the step that
> implements them. The spec and `docs/decisions/` are updated in the build steps, not here.

## Request

Phase 8 of docs/proposals/harness-independence.md §7: "Starting on acceptance (local watcher, CI job);
later, removing the workflows", after phases 3 and 5. Its direction is §3.13 ("An acceptance is a
committed record, so it is the trigger … Local and detached is the default") and §3.14 (the workflows
deprecated once the runner matches them, "a later release removes them"), with the maintainer's answers
§Q-a 2 ("any of local, CI or a dedicated runner; local and detached is the default") and §Q-a 3
("deprecated, then removed in a later release, after a benchmark of the old and new flows shows outcomes
and quality roughly the same"). The maintainer asked on 2027-01-01 for the phase 5-8 proposals to be
written while phase 3's pilot runs; 0.9.0 is released once phase 8 is done (decision
2027-01-01-phase-4-is-copilot-and-pi-codex-and-antigravity-move-to-phas).

## Summary

- **`discipline run watch`:** a foreground command the person starts (in a terminal, tmux, or a service
  they set up themselves) that watches a branch and starts `discipline run build` when there is work an
  acceptance made possible: a newly accepted proposal to slice, ready tasks, answered assumptions. One
  build run per branch at a time, a budget per run and a daily cap, and no restart on the same commit
  after a run stopped with work left. Nothing is installed to start on boot; the docs show how, for
  those who want it.
- **A CI job template:** `discipline ci init` writes `.github/workflows/discipline-build.yml` (never over
  an existing file): on a push that contains an `Accepted-by:` commit, or by hand, it runs `discipline
  run build --foreground` with a budget and delivers through a pull request (phase 5's delivery), never
  by pushing to the default branch. Which login CI uses, and what it may spend, is the project's
  decision (§Q 3, §Q 4).
- **The workflows removed:** runner-benchmark/08 deprecates them (the skills start the runner; the JS
  workflows stay callable by name). Phase 8 deletes `workflows/build-loop.js` and `review-loop.js`, their
  JavaScript test harness and what only they use, with a migration note, in the release after the one
  that deprecated them (§Q 5).
- **`/loop /discipline:build-loop`** (the README's way to pick up acceptances today) gives way to the
  watcher in the docs.
- **Effort:** about 16 h in six steps; the CI step waits for phase 5's pull-request delivery, and the
  removal for the release after 0.9.0.

## Assumptions

- That the standing permission (decision 2026-12-16-agents-start-the-build-loop-without-asking) covers a
  run the watcher starts: it is an agent starting the build loop on accepted proposals, within the same
  bounds. The watcher itself is started by a person, never by an agent or a hook (§3.1).
- That "work to do" is what `discipline build plan` already reports (`toSlice`, ready tasks, tasks
  waiting for review, answered assumptions), not only a new `Accepted-by:` commit: answering an
  assumption or finishing a blocking task also makes work an acceptance approved (§Q 1).
- That phase 3's verdict was "equivalent" and runner-benchmark/08 is done. If the verdict is not, the
  removal (step 5) waits, and the watcher and CI job still work (they start the runner either way).

## Purpose fit

SPEC §0: teams let agents work unattended for long stretches. Today an accepted proposal waits until
someone starts the build loop, or until a `/loop` inside an open Claude Code session fires (README
"Accepting a proposal", `README.md:425`). Starting on the committed acceptance makes the acceptance the
only human step between a decided proposal and its built, reviewed, committed work, wherever the person
accepted it (a pull request, an edit on GitHub). Removing the workflows leaves one orchestrator to keep
correct (E2). Nothing touches a non-goal: no harness is built, and spending stays bounded and the
project's decision.

## 1. Current state

- **Acceptance** (SPEC §6.5, `docs/SPEC.md:818`): `discipline proposals accept` edits the file and prints
  the commit to make, on its own, with `Proposal:` and `Accepted-by:` trailers
  (`plugins/discipline/src/discipline/proposals.py:429`, `commit_command`). `build plan` lists accepted,
  committed proposals without tasks in `toSlice` (`docs/SPEC.md:868`).
- **The runner** (SPEC §6.9): `discipline run build [--proposal P] [--budget steps=,minutes=,usd=]
  [--target B] [--stop-at PCT] [--foreground] [--json]` (`plugins/discipline/src/discipline/run.py:998`,
  `parser`; `cmd_start` at `run.py:1083`), detached by default (`detach`), a worktree and branch per
  run, claims so two runs never build the same task, delivery by merge under a lock, `commits.push`
  deciding whether it pushes. A foreground run exits 0 with nothing left, 3 when it stopped with work
  left, 1 on a refusal (`docs/SPEC.md:1568`).
- **Nothing starts a run by itself.** The README suggests `/loop 1h /discipline:build-loop` inside a
  Claude Code session (`README.md:425`); agents start it under the standing permission when they see
  ready tasks.
- **CI** (`.github/workflows/check.yml`): the gate on every push and pull request, `contents: read`,
  actions pinned by commit, `persist-credentials: false`. No job builds.
- **The workflows** (`plugins/discipline/workflows/build-loop.js`, `review-loop.js`) are still the
  default in a session; `plugins/discipline/tests/run_workflow.js` and `test_build_loop.py` run them
  under a fake runtime. The CLI commands they call (`build prepare`, `build integrate`, `review plan`, …)
  are also the runner's command nodes (`run_build.py:8`), so they stay.
- **runner-benchmark/08** (draft, `docs/tasks/runner-benchmark/08-*.md`): when the verdict is
  equivalent, the `build-loop` and `review-loop` skills start `discipline run build|review` and say the
  workflows are deprecated; "the workflows stay callable by name until phase 8".
- **No decision** covers a watcher or a CI build job (`discipline decisions search watcher`, `... CI`:
  nothing).

## 2. Requirements and sources

- **GitHub Actions:** a workflow triggered `on: push` with `branches`, `workflow_dispatch` for a manual
  start; `concurrency` groups to allow one run per branch; `permissions:` per job (`contents: write`,
  `pull-requests: write` to open a pull request); `timeout-minutes` up to 360 for GitHub-hosted runners;
  secrets in `secrets.*`, never printed
  (https://docs.github.com/en/actions/writing-workflows/workflow-syntax-for-github-actions) **(verify)**.
  Hosted minutes are billed for private repositories beyond the plan's allowance
  (https://docs.github.com/en/billing/managing-billing-for-your-products/managing-billing-for-github-actions/about-billing-for-github-actions)
  **(verify)**.
- **Harness logins in CI:** Claude Code reads `ANTHROPIC_API_KEY` (API billing) or
  `CLAUDE_CODE_OAUTH_TOKEN` (a `claude setup-token` token on a subscription)
  (https://code.claude.com/docs/en/authentication) **(verify)**, and whether a subscription may be used
  from CI under Anthropic's terms **(verify)**; Copilot CLI reads `COPILOT_GITHUB_TOKEN` (a fine-grained
  PAT with "Copilot Requests") (https://docs.github.com/en/copilot/how-tos/copilot-cli/set-up-copilot-cli/authenticate-copilot-cli)
  **(verify)**; Pi reads its provider's key or token (phase 4).
- **Watching git locally:** a branch's head is `git rev-parse refs/heads/<b>`; an upstream's is read
  after `git fetch` (network, credentials: only when asked, §3.1). Polling needs no dependency (the
  plugin has none).
- **Service managers** (for people who want the watcher to survive a reboot): a systemd user unit
  (`systemctl --user`, https://www.freedesktop.org/software/systemd/man/latest/systemd.service.html)
  and a launchd agent (`~/Library/LaunchAgents`,
  https://developer.apple.com/library/archive/documentation/MacOSX/Conceptual/BPSystemStartup/Chapters/CreatingLaunchdJobs.html)
  **(verify)**; documented, never installed by discipline.

## 3. Design

### 3.1 `discipline run watch` (run.py, a new `watch.py`)

- **What it is:** `discipline run watch [--target B] [--every MINUTES] [--fetch] [--proposal P …]
  [--budget steps=,minutes=,usd=] [--daily usd=X] [--stop-at PCT]`: a foreground loop, started by a
  person. It never daemonises itself and nothing installs it *(convention)*: `run watch` in a terminal
  or tmux, or the person's own service (§3.4). An agent never starts it; the guard refuses it in a
  session like other long-lived commands **(verify the guard's list)**.
- **What it watches:** every `--every` minutes (default 5) it reads the target's head (after `git fetch`
  of its upstream with `--fetch`, else the local branch, which the person's pull or a delivery moves).
  On a new head it runs `discipline build plan --json` in a throwaway read of that commit; when the plan
  has work (`toSlice`, ready tasks, tasks pending review or approval it may act on, answered
  assumptions) and no live build run targets that branch, it starts `discipline run build` detached,
  with its budget, `--target` and `--proposal`, and logs the run id (§Q 1).
- **One run per branch** *(convention)*: claims would let two runs build different tasks at once, but a
  watcher that starts a second run while the first is still planning would duplicate slicing; a second
  run is for a person to start.
- **No loop that burns money:** a run that ended with exit 3 (work left: a budget, a failing gate, a
  question) is not restarted on the same head; the next start needs a new commit (an answer, a fix, a
  new acceptance) *(convention)*. A run that failed (exit 1) stops the watcher with the reason.
- **Spending** (§Q 2): each run gets the watcher's `--budget`; `--daily usd=X` stops the watcher once the
  runs it started that day (by the run records' cost) have spent X; `--stop-at` passes the usage guard
  for Claude Code. A watcher without a USD budget or daily cap is refused *(per §Q 2's recommendation)*.
- **State and stopping:** `.discipline/watch/<branch>.json` (pid, started, runs, spent today), so a second
  watcher on the same branch is refused and `discipline run watch --stop [B]` ends it (TERM; the run it
  started goes on, or is stopped with `run stop`). Ctrl-C ends it the same way. `run status` lists live
  watchers.
- **Reboots:** a watcher doesn't survive one by itself. The README shows a systemd user unit and a
  launchd agent to copy (§3.4).

### 3.2 The CI job (`discipline ci init`, a template)

- `discipline ci init [--harness claude-code|copilot|pi]` writes
  `.github/workflows/discipline-build.yml` from a template, refusing when the file exists (users'
  repositories are someone else's) and printing the secrets to add *(convention)*.
- **Trigger:** `on: push` to the default branch when a pushed commit has an `Accepted-by:` trailer, or
  touches `docs/assumptions/` (an answer) *(§Q 1)*, and `workflow_dispatch`; `concurrency: discipline-build-${{ github.ref }}`,
  `cancel-in-progress: false`.
- **The job:** checkout (full history), Python 3.10+, the harness at a pinned version, then `discipline run
  build --foreground --json --budget usd=<from a repository variable> --target <branch>`, the result as
  a job summary; `timeout-minutes` from a variable (default 120).
- **Delivery in CI:** through a pull request (phase 5's delivery), so the default branch is changed only
  by merging it, under the project's branch protection; the job's token needs `contents: write`
  (the run's branch) and `pull-requests: write`, nothing else *(§Q 3)*.
- **Login** (§Q 4): the template takes the secret for the chosen harness (`ANTHROPIC_API_KEY`, or
  `CLAUDE_CODE_OAUTH_TOKEN`, `COPILOT_GITHUB_TOKEN`); it never reads a secret into a file or a log.
  Billing is recorded per step as in the runner (`api` for a key).
- **The gate still gates:** the run's own gate runs before each commit in CI; the pull request's
  `check.yml` runs again on it.

### 3.3 The workflows removed (the release after the deprecation)

- runner-benchmark/08 deprecates (0.9.0). Phase 8 adds the removal, held until 0.9.0 is tagged
  (§Q 5): delete `plugins/discipline/workflows/`, `tests/run_workflow.js` and the tests that run the JS
  (`test_build_loop.py` and the workflow cases in others), the `make lint` check that the scripts parse,
  and code only the workflows use (found by removing them and letting the gate say; candidates: the
  usage snapshot the JS reads through `review quota`, `build prepare`'s workflow-only flags) *(convention:
  anything the runner's command nodes use stays)*.
- The `build-loop` and `review-loop` skills keep their names and start the runner (08 made them so); the
  README, the plugin README, SPEC §6.1 and §6.6 lose the workflow descriptions; `/discipline:upgrade` and
  CHANGELOG get the migration note: "the JS workflows are gone; `/discipline:build-loop` and
  `/discipline:review-loop` start `discipline run`; a `/loop … /discipline:build-loop` keeps working; a
  project that called the workflow by its name (`Workflow({name: "discipline:build-loop"})`) calls the
  skill or `discipline run build`".

### 3.4 Docs

- README "Accepting a proposal": the watcher first, then the CI job, then `/loop` for a session; a
  systemd user unit and a launchd plist to copy for a watcher that survives reboots; the costs, the
  budgets and the login each way costs.
- SPEC §6.9 (`run watch`), a new §6.10 or a subsection (the CI template), §6.5 (what happens after an
  acceptance is committed).

## 4. Options considered

- **A git hook (`post-merge`, `post-commit`) that starts a run:** fires only in the clone that made the
  change, inside a person's git command, and a hook that starts agents spends money as a side effect of
  `git pull`; hooks must stay quiet and fast (CLAUDE.md "Quiet, safe hooks").
- **A daemon `discipline` installs** (a systemd unit written by `init`): survives reboots, but installs a
  process that spends money on a person's machine without their explicit step; documented instead.
- **Filesystem events instead of polling:** needs a dependency or platform APIs; polling a ref every few
  minutes is cheap and portable.
- **CI pushing to the default branch:** simpler, but bypasses branch protection and review of what the
  agents built; a pull request keeps the person's merge as the last step (and phase 5 builds it).
- **Removing the workflows in 0.9.0 itself:** no release would carry them deprecated, against §Q-a 3's
  "then removed in a later release" (§Q 5 (b)).
- **Only a CI job, no local watcher:** the maintainer's default is local and detached (§Q-a 2), and CI
  needs a login that may cost more than a local subscription.

## 5. Tests and verification

- The watcher's decision (start / wait / skip same head / stop) as a pure function of the head, the
  plan, the live runs and the spend, tested over its cases; the loop with a fake clock and real git
  repositories in temporary folders (a new acceptance commit starts one run; a second head while it
  runs starts none; exit 3 on a head is not retried; the daily cap stops it; `--stop` ends it).
- `ci init`: the template written, refused over an existing file; the YAML parses; actions pinned by
  commit (the same test as `check.yml`'s); no secret in the file.
- The removal: the gate passes with the workflows gone; a test that no skill, README or template names
  `workflows/` or the JS workflow names; `/discipline:upgrade` carries the note.
- Live: the watcher on this repository for a day with a small daily cap, one acceptance picked up end
  to end; the CI job on a throwaway repository with an API key and a small budget (§Q 4), opening a
  pull request.

## 6. Build steps

| # | Step | Estimate |
|---|---|---|
| 1 | `discipline run watch`: the decision function, the loop, `--stop`, state, `run status` listing watchers; SPEC §6.9 | 5 h |
| 2 | README and SPEC §6.5: the watcher, the service-manager examples, `/loop` in a session; the guard refusing `run watch` in a session | 1.5 h |
| 3 | ~~`discipline ci init` and the template~~: dropped (§Q-a 3) | — |
| 4 | Live trial: the watcher on this repository with a small daily cap (the CI job dropped, §Q-a 3) | 1.5 h + runs |
| 5 | The workflows removed (held until 0.9.0 is tagged; only after runner-benchmark/08): the JS, its harness and tests, workflow-only code, the docs, the migration note and `/discipline:upgrade` | 3 h |
| 6 | CHANGELOG for 0.9.0 (the watcher) and for the release after (the removal) | 0.5 h |

## Q. Questions for the user

1. **What starts a run.** Options: (a) any new commit on the watched branch after which `build plan`
   has work (a new acceptance, an answered assumption, a finished blocking task) *(recommended: an
   answer or a fix unblocks work an acceptance already approved; the plan is the one place that knows)*;
   (b) only a new commit with an `Accepted-by:` trailer (narrower; an answered assumption then waits for
   someone to start a run).
2. **Spending limits for the watcher.** Options: (a) a USD budget per run and a daily cap are required,
   no defaults, so whoever starts it chooses the numbers *(recommended: it spends unattended)*; (b)
   defaults (say $20 a run, $50 a day) the person can change; (c) no cap beyond the usage guard (a
   subscription's limits).
3. **How CI delivers.** Options: (a) a pull request from the run's branch, merged by a person or the
   project's merge rules *(recommended: branch protection and review stay in force; needs phase 5)*; (b)
   push to the default branch when `commits.push` is `agent`; (c) CI only builds and reports, nothing is
   delivered.
4. **The login the CI template uses by default.** Options: (a) an API key (`ANTHROPIC_API_KEY`, or the
   harness's equivalent), billed per token *(recommended: clear terms for automated use; costs show as
   `api`)*; (b) a subscription token (`CLAUDE_CODE_OAUTH_TOKEN` from `claude setup-token`, or
   `COPILOT_GITHUB_TOKEN`), once each vendor's terms for CI use are verified; (c) no default: `ci init`
   asks.
5. **When the workflows are removed.** Options: (a) in the release after 0.9.0: 0.9.0 ships them
   deprecated (runner-benchmark/08), and phase 8's removal step is held until 0.9.0 is tagged
   *(recommended: §Q-a 3's "then removed in a later release"; users on 0.8.1 get one release's notice)*;
   (b) in 0.9.0 (removed before any release carried the deprecation); (c) keep them, deprecated, with
   no removal date.
6. **Surviving reboots.** Options: (a) documented systemd and launchd examples the person installs
   *(recommended: nothing that spends money is installed without their step)*; (b) `discipline run
   watch --install` writes the user service for them, after a confirmation; (c) not covered.

## Q-a. Answers

Wille Faler, 2027-01-01, asked as multiple choice.

1. (a) Any new commit on the watched branch after which `build plan` has work starts a run.
2. **Neither option as written:** "Should be able to run both with and without. Warn on setup if none
   are set." The per-run USD budget and the daily cap are optional; `discipline run watch` started with
   neither prints a warning (it spends unattended, bounded only by the subscription's limits) and runs.
3. **No CI job in phase 8**, after the use case was walked through: "I am leaning towards no CI job -
   how discipline run watch is invoked is a matter of developer setup. Also, how code from there goes to
   production is a matter of existing configuration (who commits, who pushes, what CI is setup for that
   etc)." `discipline ci init` and its template (§3's CI job, build step 3, the CI part of step 4 and
   step 6) are dropped; the watcher delivers as any run does, by the project's `commits` settings and
   phase 5's `delivery:`.
4. Answered "no default, ask", then made moot by 3: there is no CI template to hold a login.
5. (a) The workflows are removed in the release after 0.9.0; the removal step waits for the 0.9.0 tag.
6. (a) Documented systemd and launchd examples the person installs; nothing installed for them.
- Accepted by Wille Faler, 2027-01-01. Recommendations accepted.

## Built
