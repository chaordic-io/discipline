# discipline

**A software factory for Claude Code. Accepted proposals go in; tested, reviewed, traceable commits
come out, built by agents working unattended.**

## What a software factory is

A software factory turns accepted requirements into delivered software, with agents doing the routine
work: writing the code, testing it, reviewing it and committing it. What makes it a factory rather
than a fast agent is the line around the agents: a fixed process, checks that don't take an agent's
word for its own work, and a record of every step. A *dark* factory runs with no people on the floor.

discipline is a *light* one. People decide what gets built and answer the questions that matter.
Agents do everything in between, for as long as there is work, and never sit waiting for an answer
they can build around. You plug in three things it can't know about your project: where requests come
from, the gate (the one command that lints, tests and scans your stack), and how code reaches
production.

```mermaid
flowchart LR
    RQ(["Requests<br/>your tracker, or markdown"]) --> P
    subgraph F["discipline (unattended between your decisions)"]
        direction LR
        P["Proposal<br/>options, build steps,<br/>your questions"] -- "you accept<br/>(recorded)" --> T["Tasks<br/>one per build step"]
        T --> B["Build<br/>a builder per task,<br/>inside its paths"]
        B --> V{"Verify<br/>tests + your gate"}
        V -- passes --> RV["Review<br/>reviewers, skeptics,<br/>one fixer"]
        RV --> C["Commit<br/>Task: and Proposal:<br/>trailers"]
    end
    C --> CD(["Your CI and deployment"])
    B -. "spec silent" .-> A["Assumptions<br/>recommendation built,<br/>question listed"]
    RV -. "spec silent" .-> A
    A -. "you tick an answer,<br/>whenever" .-> D["Decision; a change<br/>becomes a task"]
    D -.-> T
    C -. "signals" .-> RT["Retro<br/>changes to the method,<br/>for you to accept"]
```

Work waits for you in only two places: accepting a proposal, and the rare question whose wrong answer
would change the direction of the product or destroy something that can't be recovered.

## How a proposal becomes commits

1. **You ask; a proposal comes back.** Your request in brief, the options with their trade-offs, the
   build steps, and the questions only you can answer. Accepting it approves building all of it, and
   the acceptance is recorded and committed on its own ([Accepting a proposal](#accepting-a-proposal)).
2. **The build loop builds it.** It writes a task for each build step, or returns a proposal too thin
   to build from, saying why. A builder builds each task inside the paths it owns, with tests in the
   same change. `discipline tasks built` refuses the work unless its acceptance tests exist and
   changed, no code changed without a test, and the gate passes. The review loop then reviews what
   changed, skeptics try to refute every finding, one fixer fixes, and the task is committed.
3. **Questions don't stop the work, and nothing is guessed silently.** Where the spec is silent, the
   agent builds its recommendation and lists the question in `docs/assumptions/<proposal>.md`. You tick
   an answer when it suits you; it becomes a decision, and a change becomes a task.
4. **Everything is traceable.** `discipline trace src/billing/numbers.py` walks from the code to its
   commits, tasks, decisions (with the alternatives turned down), review findings and your original
   request.

## Why trust what comes out

- **One gate defines done.** The same deterministic check runs in every session, in the build loop and
  in CI. Nothing that fails it is committed, and failures are fixed at their root, never re-run until
  green.
- **Review is a graph, not a swarm.** Read-only reviewers apply the lenses that fit your product
  (security, behaviour, tests, architecture, duplication, simplicity, supply chain, performance,
  contracts, AI, localisation). Skeptics try to refute every finding, one fixer fixes, and the fix is
  reviewed again. The control flow lives in code, not in the agents.
- **The spec is the contract.** Code is reviewed against the spec, the accepted proposals and the
  recorded decisions; a decision that turned an approach down keeps it from coming back. Engineering
  principles (E1–E10) and stack criteria (S1–S7) have stable numbers, so every finding says what it
  rests on.
- **Bounded autonomy.** Only accepted proposals are built, each builder stays inside its task's
  paths, and pushing stays with a person unless you say otherwise.
- **Incremental, so it can run all the time.** Unchanged code is never reviewed twice; changed code is
  reviewed as a diff.
- **Resumable from the repository.** Status, the continuation point, the queue and the review state are
  small files handed to every new session, so a crash or a new machine picks up where things stopped.
- **It adapts.** The records are read back as signals (a lens that keeps being refuted, a finding that
  keeps coming back, what each run costs), and `/discipline:retro` turns them into a proposal of
  changes to the project's own method ([The feedback loop](#the-feedback-loop)).

[How discipline relates to published practice](PRACTICE.md) sets these choices beside what other teams
and researchers have published, including dark factories, with sources.

**Built with discipline.** This repository runs on its own method: its proposals, tasks, questions,
decisions and review history are all here. `discipline trace build-workflow` shows how the build
workflow was made, from the request to the commits.

## Where it fits

Each step of the factory, and what your project brings to it:

| Step | discipline provides | You plug in |
|---|---|---|
| **Intake** | Proposals; accepting one approves the work | **Where requests come from:** your tracker, if you use one (`tracker:` links a task to it) |
| **Specification** | `docs/SPEC.md`, one file per decision, spec rules pinned to tests | Your product's rules |
| **Planning** | Tasks with owned paths and dependencies; `discipline tasks plan` | How big tasks are; how many build at once |
| **Building** | The build loop; builders confined to their task's paths | Your stack (`/discipline:stack` helps choose) |
| **Verification** | `discipline tasks built`; one gate as the definition of done | **The gate:** lint, tests, scans for your stack, and CI to run it |
| **Review** | The review loop, with reviewers chosen for your product | How the code splits into units; lenses of your own |
| **Your judgement** | Assumption checklists, answered by ticking | Who answers which questions |
| **Traceability** | `Task:`/`Proposal:` commit trailers; `discipline trace` | Commit per task or per proposal |
| **Improvement** | Signals from the records (`discipline retro`, `discipline report`); `/discipline:retro` proposes changes to the method | Which changes to accept; overlays with your own checklist, brief and skill text |
| **Delivery** | Nothing that fails the gate is committed | **How code reaches production:** your deployment pipeline |

Not included: an agent harness of its own (discipline calls no model API and runs no agent's tool
loop), choosing your stack, replacing your tracker or deployment pipeline, or syncing with a tracker by
itself.

**Which agents run it.** discipline orchestrates and verifies; the agent harness acts. Today that
harness is Claude Code: the build and review loops run on its workflow runtime, and Claude Code is the
only harness they run on. What the loops keep is already harness-neutral and lives in the CLI: every
role's prompt (builder, reviewer, fixer and the rest; the build loop's answers step still follows
`discipline doc answers`, and `discipline prompt answers` is for the DAG runner) comes from `discipline prompt`, every agent step is
logged, a role's with the hash of the prompt it got, the lenses' rules are data, and fixes are traced
back to the review they got past. Codex, Copilot or Pi as the harness are later phases of
[harness independence](docs/proposals/harness-independence.md), each a proposal of its own; they are
not built yet. The CLI can already run the loops itself, with Claude Code as the agents' harness
(below).

**Running the loops from the CLI.** `discipline run build` and `discipline run review` run the build
and review loops as a graph in the CLI (the [DAG runner](docs/proposals/dag-runner.md)), outside a
Claude Code session or several at once: each run works in a worktree and branch of its own
(`.discipline/worktrees/<run>/`), claims the tasks and units it takes so runs don't collide, and
delivers each gated commit to its target branch (by merge unless you choose otherwise, below). A run is detached unless `--foreground`, and
takes an optional budget (`--budget steps=N,minutes=M,usd=X`). Follow runs with `discipline run status`
(`--watch` to keep it on screen: progress, cost so far, stalls and an ETA from earlier runs), stop one
with `discipline run stop` and continue it with `discipline run resume`; `discipline run deliver` retries
a delivery that waited, and `discipline run doctor` checks that each runner works headless. What a run
does is in the pipeline files, `.discipline/pipelines/build.yaml` and `review.yaml` (`discipline
pipelines show`, `discipline pipelines init`, `discipline pipelines diff --default`), with fixed rules
no copy can drop; `discipline init` writes them, to be committed, and keeps `.discipline/runs/` and
`.discipline/worktrees/` out of git. Inside a Claude Code session, `/discipline:build-loop` and `/discipline:review-loop`
stay on the workflows until the runner has been measured against them.

**How work reaches your branch (delivery).** A run's work gets to the target branch the way the
`delivery:` block in `.claude/review/project.yaml` says. Without one, a run merges each gated batch into
the target as it is made, as before; nothing changes until you choose. The choices, in plain words:
- **Merge** (the default, `unit: run`, `via: merge`): each gated batch lands on the target when it is
  done. Right for projects that release on tags or by hand, where the target isn't what users run.
- **Rebase** (`integrate: rebase`): the same, with a linear history; each rebased commit passes the gate
  again before the target moves, and the old commit IDs stay traceable.
- **A branch per proposal** (`unit: proposal`): the tasks of a proposal collect on
  `discipline/proposal/<name>`, and the target gets them only when the last one is done, as one squashed,
  gated commit with every task's trailers if you add `integrate: squash`.
- **Pull or merge requests** (`via: pr`): the run pushes its branch (or the proposal's) and opens or
  updates a pull request on GitHub (with `gh`) or a merge request on GitLab (with `glab`), its
  description written from the records: the tasks, the review's outcome, the assumptions built, the
  gate that ran, cost and time. Your CI checks it and a person merges it, unless `autoMerge: true` lets
  it merge itself once its checks pass, through GitHub's merge queue or GitLab's merge train with `queue:
  merge-queue`. Without `autoMerge` a person merges it or adds it to the queue (`discipline check` warns
  about `queue: merge-queue` with `autoMerge` off). The run never moves the target itself. Right when every commit on the target
  reaches users.

Agents push only when `commits.push` is `agent`, never forced, so `via: pr` needs that setting; a pull
or merge request pushes only the run's own `discipline/` branches, never the target. To choose, run `/discipline:upgrade` (or `/discipline:bootstrap` in a new repository): it
runs `discipline delivery detect`, which reads your CI files and says whether they deploy on every
push to the target, release on tags, or can't tell; it asks "Does every commit on <target> reach
users?" only when it can't tell, and writes the block only with your answer. Whatever the mode,
read-only reviewers work in a copy pinned at what they review, and an agent that stops half-way leaves
its files as a checkpoint the repair starts from.

**Permissions, in plain words.** Agents run with their harness's full permissions: the runner starts
Claude Code with its permission prompts skipped, since no one is there to answer them. discipline
doesn't detect or require a sandbox. On a machine with no sandbox, an agent can do whatever the user
running it can: read and change any file that user can, run any command, reach the network. If that
is more than you want, run discipline inside a sandbox, a container or a virtual machine, or as a user
with only the access the work needs. The read-only reviewers still get their harness's tool limits and
the checks afterwards, and runs never push unless `commits.push` says agents push, and never force.

## What it costs

discipline trades some speed for trust:

- **Each feature takes longer, but is more likely to work first time.** Spec first, a proposal, tests
  in the same change, and nothing done until the gate and the review pass. A bug caught in review costs
  one fix; one found later costs the fix, the regression and the context rebuilt from scratch.
- **Reviews cost tokens and time.** As an illustration (this repository, not a benchmark): reviewing a
  release's changes across six units took 17 agent calls and about 18 minutes; a later run over one
  changed unit took 7 calls and under three minutes. `discipline report` shows the agents and minutes
  per run, per fixed finding and per built task, and the agent steps per role. (Claude Code's workflow
  runtime reports no tokens or cost per agent and gives the workflow script no clock, so a step's time,
  tokens and cost show as unknown, never estimated. A run of `discipline run` times its own steps and
  records the tokens and cost Claude Code reports for each.)
- **Tokens go into verified work, not volume.** Code is never reviewed twice unchanged, one reviewer
  applies every lens to a unit, reviewers see one unit rather than the repository, and handover files
  have line budgets. Much of an unattended run is tests and the gate, which cost no tokens.
  `build.concurrency` and `maxUnits` trade tokens for speed; `stopAt` stops a run before your limits.
- **You review assumptions after the fact.** Some of what is built rests on a recommendation you may
  overturn, and then that part is rebuilt. The checklist keeps it visible and cheap to act on.

It pays off on products that live and change. For a throwaway prototype, a spike or hackathon code,
it's more process than the work needs.

## Install

In a terminal:

```sh
claude plugin marketplace add chaordic-io/discipline
claude plugin install discipline@chaordic
```

Or inside Claude Code: `/plugin marketplace add chaordic-io/discipline`, then
`/plugin install discipline@chaordic`. Then run `/discipline:bootstrap` in your repository
([Set up a repository](#set-up-a-repository) shows what it does).

Requirements: git, and Python 3.10+ (or [uv](https://docs.astral.sh/uv/), which fetches a Python when
there is none). Git is not optional: the review ledger pins the trees it reviewed, tasks record the
commit they started from, and commits carry the trailers `discipline trace` follows. A Subversion
repository works through [git-svn](https://git-scm.com/docs/git-svn): clone it with an authors file
(`git svn clone <url> --authors-file=authors.txt`), work on one local branch and keep its name (its
work file, `.agents/work/<branch>.md`, is named after it), bring in others' changes with `git svn rebase`, and leave
`git svn dcommit`, which sends the commits to the Subversion server, to a person (as pushing is the
user's by default). The build and review loops are Claude Code
[dynamic workflows](https://code.claude.com/docs/en/workflows.md). These are available on every paid
plan, with API access, and on Bedrock, Google Cloud and Foundry. On Pro, turn them on first: the
Dynamic workflows row in `/config`. An admin can turn them off for an organisation (`disableWorkflows`),
and then the loops can't run in a session. `discipline run` doesn't use workflows: it needs the `claude`
command line, which it starts headless for each agent.

---

[Set up a repository](#set-up-a-repository) · [How the parts fit](#how-the-parts-fit) ·
[The way of working](#the-way-of-working) · [Accepting a proposal](#accepting-a-proposal) ·
[Tasks and the build loop](#tasks-and-the-build-loop) ·
[Assumptions](#assumptions-answered-by-ticking) · [Traceability](#traceability) ·
[The review loop](#the-review-loop) · [Reviewers](#reviewers-chosen-by-the-product) ·
[The feedback loop](#the-feedback-loop) · [Principles](#engineering-principles-and-stack-criteria) · [Handover files](#handover-files) ·
[Working as a team](#working-as-a-team) · [The gate](#the-gate) ·
[The `discipline` command](#the-discipline-command) · [This repository](#this-repository)

## Set up a repository

In the repository, run:

```
/discipline:bootstrap
```

The agent first surveys the repository, then copies the templates and asks three batches of
questions, each with a recommended answer: the **product** (its purpose, success measures and
non-goals, which open the spec, and what kind of product it is, which decides the reviewers), the
**stack** (which decides the gate and tools) and **how you work** (who commits and pushes, whether per
task or per proposal, whether agents may run the build and review loops on their own and within which
limits, your standing preferences). Whatever you choose, the rule is the same: nothing is committed
unless the gate passes. It fills in the files, wires the gate, records the decisions, and with your
go-ahead runs a first review. Setting up also enables the plugin in the repository's
`.claude/settings.json`, so everyone who opens it works the same way.

**On an existing project** nothing your team wrote is overwritten, merged or moved without your answer.
Before copying anything, the survey lists what is already there (agent instructions such as
`CLAUDE.md` or `AGENTS.md`, specs and requirements, an ADR folder, roadmap notes, your gate and CI,
uncommitted changes, the size of the code), and a batch of questions settles each: keep your text and
add the method's rules beside it, link your specs from `docs/SPEC.md`, leave your decision records
where they are (still searched), add `discipline check` to the gate you have. Nothing is backfilled:
the spec and the decisions start today and grow as areas are worked on. The existing code can be
**baselined**: accepted as it is, so the loop reviews only what changes from now on, and shown as
`baseline`, never as reviewed. Or review the riskiest units first, or all of it. Gate checks the old
code fails (coverage, duplication, strict lint) are ratcheted, so they can't get worse, rather than
fixed as part of setup.

```mermaid
sequenceDiagram
    actor U as You
    participant A as Claude Code
    participant D as discipline
    U->>A: /discipline:bootstrap
    A->>D: discipline init --survey (what exists already)
    opt existing project
        A->>U: Batch 0: what to do with each existing file, the old code, the gate
        U-->>A: answers
    end
    A->>D: discipline init (copy templates, never overwrite, enable plugin)
    A->>U: Batch 1: the product (kinds, languages, interfaces, AI, …)
    U-->>A: answers
    A->>D: discipline lenses apply (profile → reviewers)
    A->>U: Batch 2: the stack · Batch 3: how we work
    U-->>A: answers
    A->>A: fill CLAUDE.md, .agents/, review units, gate, build and commit settings
    A->>D: discipline check (until it passes)
    A->>U: first decision, STATUS continuation point
    U-->>A: go-ahead
    A->>A: /discipline:review-loop
```

When the plugin moves to a new version, `/discipline:upgrade` applies the [changelog](CHANGELOG.md)'s
migration notes to the repository.

**Config files.** The files you edit to steer the method are YAML: the profile `.agents/profile.yaml`,
the settings `.claude/review/project.yaml` and the review units `.claude/review/units.yaml`. Each
setting in the templates is explained by a comment before its key, and comments are welcome anywhere:
when the CLI changes a value (`discipline lenses apply`, `discipline init`'s version stamp) it edits that
value in place and keeps the rest of the file as you wrote it. discipline reads a strict subset of YAML
1.2 with its own parser (no dependency): block mappings and lists, one-line lists such as `[a, b]`,
`|` and `>` text blocks and comments; anchors, tags and merge keys are refused with the line number, and
`no`, `on` and `NO` stay strings. A wrong type is an error naming the key and what to write, never a
silent conversion. What machines write (the ledger, history, runs and run state) stays JSON. A
repository set up before 0.9.0 has these configs as JSON: they are still read until 1.0, with a
`discipline check` warning, and `discipline config migrate` (try `--dry-run` first) converts them.

## How the parts fit

The method is split by who owns each part. The **plugin** holds everything generic and versioned; the
**repository** holds only what belongs to the project; **CI** runs the same checks with no Claude
involved.

```mermaid
flowchart LR
    subgraph P["discipline plugin (versioned)"]
        direction TB
        SK["Skills<br/>bootstrap · upgrade · working<br/>answers · engineering · stack · retro"]
        WF["Workflows<br/>build-loop · review-loop"]
        AG["Agents<br/>11 lens checklists ·<br/>review-reader · builder"]
        HK["Hooks<br/>guard · session start · stop"]
        CLI["discipline command<br/>(stdlib Python)"]
    end
    subgraph R["Your repository (project-owned)"]
        direction TB
        CM["CLAUDE.md<br/>binding rules"]
        AGS[".agents/<br/>profile · STATUS · work files<br/>USER · WORKING · review-context<br/>overlays"]
        DOC["docs/<br/>SPEC · decisions · proposals<br/>tasks · assumptions"]
        RV[".claude/review/<br/>units · project · ledger<br/>history · runs"]
    end
    subgraph C["CI (no Claude)"]
        G["gate: lint, tests, …<br/>+ discipline check"]
    end
    SK -- templates --> R
    WF -- reads/writes --> RV
    WF -- builds --> DOC
    AG -- read --> AGS
    CLI -- checks --> R
    CLI -. "uvx, pinned" .-> G
    G -- checks --> R
```

| Part | What it is |
|---|---|
| `/discipline:bootstrap` | Set a repository up: templates, questions, reviewers, gate. |
| `/discipline:upgrade` | Move a repository to a newer plugin version. |
| `/discipline:working` | The way of working (below), including tasks, the build loop and assumptions. |
| `/discipline:answers` | Process the assumptions people answered: decisions, spec, tasks. |
| `/discipline:tasks` | Turn an accepted proposal's build steps into tasks, after checking it says why, what, where and what done looks like; return a thin one to its author. |
| `/discipline:retro` | Read the method's signals and propose changes to the project's own files, each citing its signal. |
| `/discipline:engineering` | The engineering principles E1–E10. |
| `/discipline:stack` | Choosing a stack: criteria S1–S7, shapes by product kind, capability checklist, examples. |
| `/discipline:build-loop` | The build workflow: plan → build → verify → assumptions → review → commit, until nothing is ready. |
| `/discipline:review-loop` | The review workflow: review → refute → fix → re-review the fix → ledger. |
| `discipline:*-reviewer` agents | One generic checklist per lens; usable by hand too ("use discipline:security-auditor on the auth package"). |
| `discipline:review-reader` | The read-only agent the review loop runs reviewers and verifiers in; the hook blocks its writes. |
| `discipline:builder` | The build loop's builder; the hook keeps its edits inside its task's paths. |
| `discipline` | The command line tool: the gate's checks, tasks, assumptions, decisions, tracing, the signals and the report, and the loops' bookkeeping. |

## The way of working

You own the product and make product decisions; the main session clarifies, writes proposals and
specs, runs or delegates the building, verifies and reports; builders and other subagents do bounded
work from a self-contained brief; reviewers are read-only. Every request goes through the same loop:

```mermaid
flowchart TD
    R([Request]) --> C{"Already decided<br/>or answered?"}
    C -- yes --> S
    C -- no --> F{"A new<br/>feature?"}
    F -- yes --> PR["Proposal in docs/proposals/<br/>open questions batched;<br/>accepted → tasks"]
    PR --> S
    F -- no --> S["Spec first:<br/>update docs/SPEC.md,<br/>record a decision"]
    S --> I["Implement with tests<br/>in the same change"]
    I --> V{"Gate passes?<br/>(only definition of done)"}
    V -- no --> RC["Root-cause it,<br/>fix + regression test"]
    RC --> V
    V -- yes --> SL["Slow suites, visual checks,<br/>claims and conformance tests"]
    SL --> RL["Review loop"]
    RL --> W["Write it down:<br/>work file, STATUS, HISTORY"]
    W --> RP([Report: numbers, assumptions to look at, next steps])
```

Some rules run through all of it:

- **Every failure is ours.** A red gate, a flaky test, a stray error log, a verifier that gave no
  verdict is investigated to its root cause and fixed, whether this change caused it or not. Re-running
  until green is not a fix.
- **Never commit broken code.** Whoever commits, a commit compiles, lints clean and passes its tests.
  Who commits and pushes (you; agents as you, with you pushing; or agents) is your choice, recorded in
  `.agents/WORKING.md`; the plugin installs no commit hook, so agents follow it and CI checks it.
- **Decisions are written down when they are made**, not at the end, so a crash or a context reset
  loses nothing. Product and technical decisions alike, each in its own file with front matter that
  says what kind it is, who made it (an agent alone, for technical choices only; agents and people
  together; or people), and where it came from. Each records the alternatives turned down and the
  approaches tried and abandoned, with the reasons, and agents check them before designing, so a
  rejected solution isn't proposed again unless its reason no longer holds:

  ```markdown
  ---
  title: Invoice numbers from a database sequence
  date: 2026-11-16
  kind: technical              # product | technical
  decided-by: together         # agent | together | people
  people: [Ann]
  area: [numbering]
  spec: ["4.1"]
  tests: [tests/test_numbering.py]
  superseded-by:
  from: invoicing/02           # the proposal, task or assumption it came from
  ---

  ## Trigger · ## Decision · ## Alternatives turned down · ## Tried and abandoned
  ```

  `discipline decisions list --kind technical --area numbering` lists the ones in force;
  `discipline decisions search <words>` also finds proposals (dropped ones included), tasks and
  answered review questions.
- **Verification has layers**, in order of cost: targeted checks while iterating, the gate, slow suites,
  screenshots for UI, claims tests (copy can't claim what the code doesn't do), conformance evidence for
  rule engines, the review loop.
- **Delegation** gives each agent a self-contained brief and never lets two agents edit the same area;
  several sessions on one repository split ownership by directory.

The full text is `/discipline:working`.

## Accepting a proposal

Accepting a proposal is a person's decision, and the proposal records it: `accepted-by` (who) and
`accepted` (when) in its front matter, beside `status: accepted`.

```sh
discipline proposals accept invoicing --by Ann
```

sets the three fields, adds "Accepted by Ann, <date>." under the proposal's answers ("Recommendations
accepted." too, when a question has no other answer there: accepting takes the recommendations), keeps
the rest of the file as it was, and prints the commit to make, on its own, with `Proposal:` and
`Accepted-by:` trailers. It never commits. An agent runs it only when you say you accept, naming you;
you can also set the fields yourself, in a pull request or an edit on GitHub. It refuses a proposal
whose Request, Purpose fit, Design or Build steps section is still empty, naming them.
`discipline proposals list` shows every proposal with its status, who accepted it, its tasks, and
whether and why it was returned.

**The build loop takes it from there.** Once the acceptance is committed, `discipline build plan` lists
the proposal in `toSlice`, and the build loop gives it one agent that writes its tasks, following
`/discipline:tasks`, confined to `docs/tasks/<name>/` and the proposal's file. That agent first checks
the proposal says why it is wanted and, for each build step, what to build, where and what done looks
like. When it doesn't, the agent writes no task and returns it (`discipline proposals return`): back to
`status: proposal`, tagged `returned`, with a "Returned" section giving the reasons and a question per
gap, for you to answer and accept again. A step it can't slice with confidence becomes a `draft` task
with the reason, waiting for a session; the rest is built. When agents commit, the tasks (or the return)
are committed on their own before anything is built. The loop leaves alone an accepted proposal that
names no one in `accepted-by`, isn't committed, has an empty required section, or already has commits
of code for it, and says why (`skipped`); `discipline check` warns about accepted proposals waiting for
their tasks, and about returned ones.

**Run it regularly.** Since an accepted, committed proposal is all the build loop needs, a recurring
run picks up whatever you accept, wherever you accept it: `/loop 1h /discipline:build-loop` in a
long-running session, or a scheduled run with `/schedule`. Each run still needs the permission
`CLAUDE.md` gives the build loop.

## Tasks and the build loop

A task is one build step of an accepted proposal, in a file of its own:
`docs/tasks/<proposal>/<NN>-<slug>.md`. One file each, so branches and sessions never conflict over
statuses.

```markdown
---
title: Invoice numbers from a sequence
proposal: docs/proposals/invoicing.md
status: ready                # draft | ready | building | built | blocked | dropped
owns: [src/billing/numbering/, tests/billing/numbering/]
depends-on: []
acceptance: [tests/billing/numbering/test_sequence.py]
spec: ["4.1"]
---

## Brief · ## Tests · ## Built
```

- **The queue** is the accepted proposals, oldest first, each one's tasks in order. `discipline tasks
  plan` names what can start: its proposal is accepted, every task it depends on is done, no blocking
  question holds it, no other task or branch owns its paths, and no review run is working on its units.
- **Verified before it counts as built.** `discipline tasks built` refuses a task until its acceptance
  tests exist and changed with it, code didn't change without a test (a waiver needs a reason, which is
  recorded), nothing changed outside its paths (`--strict`; adding paths to `units.yaml` that cover
  only the files the task added is allowed), and the project's gate passes.
- **Done means reviewed.** A built task is done once the review loop has reviewed every lens of the
  units it changed since, worked out from the ledger, never stored. A pair whose current content was
  already reviewed counts, as it does for the review loop; a file `globalExclude` leaves out (generated
  code) is in no unit, so changing it waits for no review. A task that depends on another waits
  until that one is done, so the review's fixes never land under work built on top.
- **Builders build; only the review loop's fixer fixes findings.** Each change is either "built for a
  task" or "fixed for a finding".

**The build loop** (`/discipline:build-loop`) runs all of this without you:

```mermaid
flowchart TD
    AN["Process answered assumptions<br/>(/discipline:answers)"] --> SL["Write the tasks of accepted<br/>proposals (toSlice),<br/>or return thin ones"]
    SL --> PL{"discipline build plan:<br/>anything ready?"}
    PL -- no --> STOP([Stop: report what waits])
    PL -- yes --> PR["Prepare each task<br/>(in place, or a worktree<br/>per task in parallel)"]
    PR --> B["Builder per task<br/>(discipline:builder,<br/>guarded to its paths)"]
    B --> V{"tasks built --strict<br/>tests · paths · gate"}
    V -- fails --> RP["One repair"] --> V2{"passes?"}
    V2 -- no --> HALT([Stop: task stays building])
    V2 -- yes --> AS
    V -- passes --> AS["List the builders'<br/>assumptions"]
    AS --> RV["Review loop over<br/>the built units"]
    RV --> CM["Commit, if agents commit:<br/>gate, then Task: trailers"]
    CM --> AN
```

Before planning, each round writes the tasks of accepted proposals that have none yet, or returns
them ([Accepting a proposal](#accepting-a-proposal)), and plans again with those tasks.
Tasks built earlier and still awaiting review (`reviewPending` in `discipline build plan`) go first: a
round reviews and commits them before it builds anything new, and stops, nothing built, when that
review doesn't complete. It stops when nothing is ready, when a task still fails verification after one
repair, or at the usage or task limit, and reports what waits and why. With `build.concurrency` above 1, tasks whose paths
don't overlap are built in parallel git worktrees and brought back one at a time as patches; the
builders report their assumptions instead of writing them, so nothing races. The build loop only
commits when `commits.by` in `.claude/review/project.yaml` is `agent`, and only through the gate. It
pushes only when `commits.push` is `agent` (`user`, the default, leaves pushing to people): after each commit, `discipline
build push` sends the branch to its upstream, never forced and never to the default branch unless
`commits.pushDefault` is true; a failed push stops the loop and the commit stays. `discipline check`
fails when `commits.by` or `commits.push` disagrees with the policy in `.agents/WORKING.md` "Git", and
warns when that policy lets agents commit but `project.yaml` has no `commits` setting.

**Batches** (`build.batch` in `.claude/review/project.yaml`, with `tasks: N` and `lines: M`; one task by
default): with an `affectedGate`, the loop builds several tasks before it reviews and commits, each
verified with its acceptance tests and the affected gate (`discipline tasks built --strict --affected`).
A task that depends on another in the batch may join it once that one is verified. The batch closes at
N tasks or M changed lines of code, at a task that stands alone (`alone: yes` in its front matter,
`discipline tasks new --alone`: a migration, shared configuration, the gate itself), when nothing more
is ready, or at the task limit. Then the review loop reviews the batch's units once, the full
gate runs once, and one commit carries every task's trailers: every commit still passes the full gate.
At the usage limit the loop stops with the batch verified but not reviewed or committed, and says so.
When that gate fails, one repair builder gets its output and every task of the batch, confined to their
joint paths; if the gate still fails, nothing is committed, the tasks go back to building, and the loop
stops for you. Without an `affectedGate` a batch is one task, whatever the setting.

Batching is off by default because today's output works first time, and that must not be traded for
speed. The records say whether it is: every gate run is timed in `.claude/review/runs.jsonl`, and
`discipline retro` reports **first-time quality** per batch size (tasks passing their first
verification, confirmed findings per task, batch gates passing first time, reworked lines). It proposes
a smaller batch as soon as the current size does worse than one task at a time, and a larger one only
after 10 batches at the current size with nothing worse.

**Units that always need a person.** A unit in `.claude/review/units.yaml` can be marked `human:
true` (billing, user data, security, logging in, credentials: the project chooses). A task that changes
one is built, verified and reviewed as usual, then waits as `approval` in `discipline tasks list` while
the loop builds on with the others. A person approves it with `discipline build approve <task>`, and
`discipline build commit` then commits it with an `Approved-by:` trailer. The approval holds for the code
as it was approved: any later code change needs approving again. Approving is a person's act: the
plugin's guard denies `discipline build approve` to every subagent (builders, reviewers, the loops'
agents). The main session can still run it, since that is where a person runs it; agents there are told
never to approve on a person's behalf, but nothing stops one that does.

## Assumptions, answered by ticking

When the spec doesn't settle something, the builder, or the review loop's fixer, builds the option it
recommends and lists the question in `docs/assumptions/<proposal>.md`, next to the proposal it belongs
to:

```markdown
- [ ] **A3. Do credit notes keep the invoice's number?** — built (task invoicing/02 · src/billing/credit.py)
  Spec 4.2 says every document is numbered, not whether a credit note is a document of its own.
  - [x] Keep the invoice's number _(recommended, built)_
  - [ ] Their own sequence
  - [ ] Other:
```

- **To answer, tick the question.** Leave the built option ticked to confirm it; tick another to have it
  changed (leaving the agent's tick is fine); or tick "Other:" with a few words, a link to a longer
  answer in the repository, or "discuss in chat", and the next session raises it with you. Commit your
  ticks: git says who answered, and unattended runs only take committed answers.
- **Answers are processed for you.** `/discipline:answers` turns each answer into a decision, updates
  the spec, and settles the item; a change becomes a task, approved by your answer, or goes to the task
  a blocking question held back. A change too large for one task becomes a proposal instead, settled
  with `--via-proposal <name>` and no task: accepting that proposal approves building it. The build
  loop does this before every round, and `/loop 30m /discipline:answers` does it on a schedule in a
  long-running session.
- **Blocking is a very high bar.** Only a question whose wrong answer would take the product, or a large
  piece of work, in a different direction, or destroy what can't be recovered, gets nothing built and
  holds back its task. Wording, defaults, and anything that can be changed or removed later never do.
- The spec marks text that rests on an open assumption, `(assumed <date>, not confirmed;
  docs/assumptions/invoicing.md#a3)`, and the gate keeps those markers honest.

## Traceability

Every record points at the ones it came from, and commits name what they cover:

- **Commits** carry `Task: invoicing/02` and `Proposal: invoicing` trailers (`discipline build commit`
  writes them). Commit per task, or per proposal: a branch per proposal, a commit per task on it,
  squash-merged with every task's trailers. The choice can change during a project's life; the gate
  warns about commits since the policy's date that name nothing.
- **Every commit says how it was verified** in a `Verified:` trailer (at the end of the message, in the
  same final paragraph as `Task:`/`Proposal:`; the tools read it only there): what actually ran on the
  committed tree (`gate`, or `gate (cached)` when its pass on the same code was reused; `review`;
  `smoke` for the project's smoke command; `affected` for a batch's per-task checks), or `Verified: none
  (<reason>)`. `discipline build commit` writes it; for a person's own commit, `discipline build stamp [--none "<reason>"]` prints it from the
  records `discipline gate` writes, running nothing (`git commit --trailer "$(discipline build stamp)"`).
  The gate warns about commits since the policy's date without one; `discipline trace` shows it per
  commit, and the retro counts commits by it.
- **A person's approval** of a task in a unit that always needs one is an `Approved-by:` trailer
  (`discipline build approve`, then `discipline build commit`).
- **A fix says what it fixes** in a `Fixes: <commit | task id>` trailer (several comma separated, in the
  same final paragraph). `discipline build commit` writes it for a fix task (one that names what it
  fixes, `discipline tasks new --fixes <ref>`, or builds an answer that changed what was built); add it
  yourself to a fix you commit by hand. `discipline trace` shows it per commit, flagging a value that is
  neither a commit nor a task id, and the retro counts the defects that got past review from it.
- **Decisions** say where they came from (`from:` a proposal, a task or an assumption, empty for one
  that came from nowhere in particular), and the gate fails on a `from:` that names something that
  doesn't exist; tasks built from an answer say which (`from:`).
- **`discipline trace`** walks the chain from any end: a proposal, a task, an assumption, or a file.

```
$ discipline trace src/billing/numbering/sequence.py
# Trace: src/billing/numbering/sequence.py
Commits that changed it: `4f2a1c9` (invoicing/02)

## Request (docs/proposals/invoicing.md, built)
"Number our invoices without gaps; the auditors ask for it." (Ann, 2026-11-03)

## Assumptions
- invoicing#a3: Do credit notes keep the invoice's number? → Their own sequence (Ann, 2026-11-05) → docs/decisions/…

## Decisions
- Invoice numbers from a database sequence (technical, together (Ann), from invoicing/02)

## Tasks

### Task invoicing/02: Invoice numbers from a sequence (done)
- Owns: src/billing/numbering/, tests/billing/numbering/; units: billing
- Commits: `4f2a1c9` 2026-11-04 Invoice numbers from a sequence (Ann)
- Review since it was built:
  - fixed: (tests/medium) No property test for concurrent numbering (src/billing/numbering/sequence.py)
```

`--json` gives the same for a pull request description or a tool; `discipline review evidence` adds
the full review record.

## The review loop

A deterministic multi-agent review graph: reviewers fan out in parallel, one per unit; skeptics try to
refute every finding; a single fixer works under strict rules; and a bounded fix-and-re-review cycle
closes the loop. The control flow lives in code, not in the agents, so every run follows the same path
and leaves evidence.

`/discipline:review-loop` reviews the repository a few units at a time; the build loop runs it after
each round, and agents with a standing permission (recorded in `CLAUDE.md`, with its limits) run it at
the end of each phase. Each **unit** is a feature or package (roughly 10–40 files) with the **lenses**
that apply to it. A ledger records the content hash each (unit, lens) pair was last reviewed at, so
unchanged code is never reviewed twice, and a changed unit is reviewed as a diff since its last review.
While a run works on units, no builder starts on them.

```mermaid
flowchart TD
    PL["Plan<br/>pick stale (unit, lens) pairs,<br/>never-reviewed first; snapshot the tree"] --> RV
    subgraph RO["Read-only (discipline:review-reader, guarded by the hook)"]
        RV["Review<br/>one reviewer per unit applies<br/>every pending lens's checklist"] --> VF["Verify<br/>a skeptic tries to refute<br/>each finding (asked again<br/>if it gives no verdict)"]
        VF --> SO{"Refuted, critical/high,<br/>security or supply chain?"}
        SO -- yes --> V2["Second, independent verifier<br/>(asked again if it gives no verdict)"]
    end
    SO -- no --> TC
    V2 --> TC{"Did the read-only phases<br/>change any file?"}
    TC -- yes --> STOP["Fix and mark nothing;<br/>list the files"]
    TC -- no --> SPLIT{"Kind of finding"}
    SPLIT -- "defect nobody refuted" --> FX["Fix<br/>one fixer: fixes defects, builds<br/>recommendations; lint + affected tests"]
    SPLIT -- "question, not blocking" --> FX
    SPLIT -- "question, blocking" --> QU["Nothing built;<br/>listed for you"]
    SPLIT -- "refuted" --> RJ["Rejected, with the reason;<br/>never raised again"]
    FX --> DL["Delta review<br/>only the fixer's diff"]
    DL -- "new findings" --> FX
    DL -- clean --> RC
    QU --> RC
    RJ --> RC
    STOP --> RC
    RC["Record<br/>outcomes to history, questions to<br/>docs/assumptions/, mark the ledger"]
```

What keeps it trustworthy and cheap:

- **Read-only reviewers, twice over.** Reviewers and verifiers run as `discipline:review-reader`, which
  has no editing tools; the plugin's hook blocks any write it tries through Bash; and `discipline review
  touched` checks afterwards that nothing changed.
- **No repeats.** Reviewers see every earlier finding in their unit. A rejected finding stays rejected
  unless the code changes so that the reason no longer holds.
- **Defects get fixed; flakes get investigated.** A defect nobody refuted is fixed, including one no
  verifier could judge. A verifier that gives no verdict is asked again, and if it stays silent the run
  reports it as a flake to investigate, like a flaky test.
- **Questions become assumptions.** Where the spec, the decisions and the proposals don't settle a
  behaviour, the reviewer raises a question with options and a recommendation, and a verifier checks
  the documents really don't answer it. The fixer builds the recommendation, and the question goes into
  the assumptions checklist for you, like any other; a blocking one gets nothing built and holds back
  the tasks in its unit. A question no verifier could judge is verified again next run before anything
  is built.
- **Reviewers know why the code changed.** Each reviewer, skeptic and delta reviewer gets, for its
  units, the reason for each change since the last review: the tasks that built it (their brief,
  acceptance tests, proposal and the assumptions their builders listed), or, for changes made outside
  the build loop, the commits' messages and the tasks and proposals their trailers name, and what is
  still uncommitted. They judge the change against that intent (it does what the task asked, and
  nothing more) as well as through the lenses, and a change in behaviour nothing on record explains is
  worth a finding. `discipline review context <unit>` prints the same.
- **The checks come from before the change.** A change can't edit the rules that judge it: a unit's
  lenses and lens context, the project's checklists and overlays, `.agents/review-context.md`, and the
  gate commands (`gate`, `affectedGate`, `smoke`) are read from before the change (the task's base, or
  the tree the unit was last reviewed at); an edit to them applies from the next change. Reviewers are
  told when a change edits the checks themselves, and a check made weaker to let it pass is a finding.
- **Lens context.** A unit can name files outside it that a lens depends on, such as the API contract
  for the contracts lens. Editing the contract re-queues the contract review of every unit that
  implements or consumes it, and nothing else.
- **Evidence.** Every outcome is recorded with its scenario, fix and verifier's reasoning, and tied to the
  exact code snapshot that was reviewed; the ledger records which content each lens reviewed, and when.
  `discipline review evidence [--since <date>]` prints it as Markdown, ready for a pull request
  description or an audit.
- **Usage guard.** `stopAt` (weekly %) and `stopAt5h` stop a run, of either loop, gracefully near your
  usage limits.

```mermaid
flowchart LR
    subgraph Ledger[".claude/review/ledger.jsonl"]
        L1["auth : security → a1f3…"]
        L2["auth : tests → a1f3…"]
        L3["billing : contracts → 9c2e…<br/>(unit + api/openapi.yaml)"]
    end
    H["content hash now"] --> CMP{"same?"}
    Ledger --> CMP
    CMP -- yes --> OK["skip: already reviewed"]
    CMP -- no --> DIFF["review the diff since<br/>the pinned tree"]
```

## Reviewers chosen by the product

The project profile (`.agents/profile.yaml`) records what kind of product this is. `discipline lenses
apply` turns it into lenses, so reviewers run only where they can find something.

```mermaid
flowchart TD
    PF[".agents/profile.yaml"] --> CORE["Always:<br/>security · behaviour · tests<br/>architecture · duplication<br/>simplicity · supply-chain"]
    PF --> PQ{"performance<br/>critical or normal?"}
    PQ -- yes --> PERF[performance]
    PF --> IQ{"any interface a separately<br/>built part depends on?"}
    IQ -- yes --> CON["contracts (API drift)"]
    PF --> AQ{"calls AI models?<br/>rag · assistive · agentic"}
    AQ -- yes --> AI[ai]
    PF --> LQ{"a user interface<br/>and 2+ languages?"}
    LQ -- yes --> LOC[localisation]
    PF --> OV["overrides: add or remove<br/>a lens, with the reason"]
    PF --> CU["customLenses: the project's<br/>own lenses and checklists"]
```

| Lens | Looks for |
|---|---|
| security | Data isolation, authorization, authentication, injection, secrets, delivery headers. |
| behaviour | Code that contradicts the spec, the recorded decisions or the proposals; tests that pin the wrong values. Raises questions where the intent isn't written down. |
| tests | Untested behaviour and error paths, assertions that can't fail, missing property tests, mocks of real services. |
| architecture | Layering, duplicated concepts, transactions, schema constraints, technical decisions still holding (nothing they turned down has come back), observability (traces, quiet logs). |
| duplication | Copy-paste and near-duplicate business rules. |
| simplicity | Superfluous structure: pass-through layers, one-implementation interfaces, unused options, special cases and re-built machinery that existing code already expresses. Not against abstraction: each finding names the simpler form. |
| supply-chain | New dependencies, install-time code, pinning, licences, CI and image provenance. |
| performance | N+1 queries, unbounded work, hot spots, blocking I/O, client weight, at the expected sizes. |
| contracts | Implementation, consumers and spec against the API contract; breaking changes. |
| ai | Prompts and models as code, eval facets, output validation, prompt injection and tool permissions, data sent to providers. Where the product calls models, the gate requires an eval set for every prompt. |
| localisation | Hard-coded text, locale-unaware formatting, catalogue gaps, translations that read as translations. |

The checklists are generic. Each starts by reading its section of `.agents/review-context.md`, which holds
the project's specifics (layering, expected sizes, contracts, languages, test commands).

**The rules are data.** The rules above are the plugin's lens registry (`lenses.yaml` in the CLI's
package): for each lens its checklist, whether it gets a second verifier, and cases of a small rule
language over the profile (`always`, `nonEmpty`, `notEqual`, `intersects`, `countAbove`, `allOf`).
`discipline lenses show` prints each lens on or off with its reason. Where a built-in lens should follow
another rule for good, the profile's `overrides.rules` replaces its rule, with the reason:

```yaml
overrides:
  rules:
    performance:
      when:
        intersects:
          - kinds
          - [web-app]
      why: every page load counts
```

A malformed rule is refused, naming the lens.

**Turning a lens off.** Name it in the profile's `overrides.remove`, with the reason, and run
`discipline lenses apply`. Any lens can be turned off this way, the always-on ones included:

```yaml
overrides:
  add: {}
  remove:
    duplication: generated SDK; repetition is deliberate
```

**A lens of your own.** For a concern none of the lenses covers (a regulation, accessibility, a house
standard), add one:

```sh
discipline lenses new gdpr --why "we process EU personal data" --second-opinion
```

This writes a checklist to fill in at `.claude/agents/gdpr-reviewer.md` (written like the plugin's, so
it also works by hand as an agent), declares the lens in the profile's `customLenses`, and adds its section
to `.agents/review-context.md`. Then `discipline lenses apply` and add it to the units where it applies.
From there it runs like any other lens: its own status column, verifiers, fixes and evidence.
`--second-opinion` gives its refuted critical/high findings a second verifier, as security and supply
chain have. A `when` rule in its `customLenses` entry (for example `countAbove: [languages, 1]`)
keeps it on only while the rule holds. A lens can't be named `builder` or after one of the plugin's skills (`working`, `retro`,
...): its [overlay](#project-overlays) would add to those too. Editing a checklist doesn't re-queue earlier reviews; when its rules really change,
`discipline review requeue --lens gdpr --reason "..."` makes the lens due again on every unit, in full.

## The feedback loop

Every project teaches the method something: a lens that keeps raising things nobody agrees with, a
kind of bug the reviewers keep catching that a lint rule could catch for free, a spec area where the
agents' guesses keep being overturned. The repository already records all of it: every finding with
its outcome and its `kind` (a short slug such as `missing-test`), every run of either loop in
`.claude/review/runs.jsonl` (agents spawned, minutes, repairs, flakes, and a line per agent step with
its role, the hash of its prompt, its inputs and its result), tasks, assumptions and their
answers, decisions and commits. The feedback loop reads those records back, so the method changes
where the project shows it should, and only with your approval.

```mermaid
flowchart LR
    REC["Records<br/>history · ledger · runs<br/>tasks · assumptions · git"] --> RT["discipline retro<br/>signals, no model"]
    RT --> RP["discipline report<br/>.claude/report.html"]
    RT --> SK["/discipline:retro<br/>a proposal of changes"]
    SK --> YOU{"You accept?"}
    YOU -- yes --> TK["Tasks: review context, lenses,<br/>gate, overlays, lessons"]
    TK --> REC
```

### Retro: what the records say

`discipline retro [--since DATE] [--json]` computes the method's signals from the records. No model is
involved, so it costs no tokens and gives the same answer every time. Each signal says what it is
computed from and what it points at:

| Signal | The question it answers | When it says act |
|---|---|---|
| **Findings funnel per lens** | Which reviewers earn their keep? | Many findings refuted: a noisy lens. Nothing found in a long time: one you may not need. |
| **Repeated kinds of finding** | What do reviewers keep catching? | The same kind again and again: move the check into the gate, where it is cheaper and never misses. |
| **Assumptions confirmed vs changed** | Where are the agents' guesses wrong, and how long do answers take? | An area whose answers are often changed: the spec has a gap there. |
| **Tasks failing verification** | Do tasks pass `tasks built` first time? | Many repairs: tasks too big, or acceptance unclear. |
| **Verifier and step flakes** | Do agents return nothing? | Repeated flakes on one lens: its prompt confuses the model. |
| **Rework of agents' lines** | What did people change soon after an agent's commit? | Lines a commit without a `Task:` trailer changed within 14 days (`retro.reworkDays`): what the whole process missed. |
| **Flow** | How long from accepted to built to reviewed? | Review lagging behind building. |
| **Review coverage** | Which units and lenses are stale, and for how long? | Where the risk is now. |
| **Cost** | Agents and minutes per run, per fixed finding, per built task; per agent step, by role, the steps, their time (median and 90th percentile), the ones that failed, and the tokens and cost where the runtime reports them. | What a change costs, and whether it is getting cheaper; the role whose steps cost or fail the most. |
| **Gate time** | Is the gate getting slower as the code grows? | The median time of the passing full gates keeps growing (the later runs' median 1.25 times the earlier runs' or more, over at least 6 runs): run only the affected checks while building (`affectedGate`), make the gate faster. |
| **Escaped defects** | What got past review? | Fixes (a `Fixes:` trailer, or a fix task's commit) whose changed lines blame to a reviewed commit within 90 days (`retro.escapedDays`, its own window apart from rework's), and confirmed findings in lines a review of the same lens had passed within that window: add the cheapest check that would have stopped it (a gate check, the builder's brief or a principle, a checklist overlay for the lens that passed it). |
| **First-time quality** | Does building in batches cost quality? | Per batch size: tasks passing their first verification, confirmed findings per task, batch gates passing first time, reworked lines. Worse than one task at a time: a smaller `build.batch`; 10 batches with nothing worse: a larger one. |
| **Commits verified** | How was each commit checked (its `Verified:` line)? | Many commits with `none` or no line: the gate before every commit, and people stamping their own. |

A signal without enough data says so instead of showing a misleading number. `--since` narrows it to
a period (since the last retro, say), and `--json` is what the report and `/discipline:retro` read.

### The report: the same signals, drawn

`discipline report [--since DATE] [--out PATH]` writes the signals as one HTML file,
`.claude/report.html` by default (`discipline init` adds it to `.gitignore`): trends over weeks, the
findings funnel, a grid of units and lenses coloured by how current their review is, and the cost per
run and per change. Each section names what it is computed from and the action it points at, so a
chart is never just decoration.

It is a single file with inline SVG: no JavaScript, nothing fetched, nothing leaves your machine. Open
it in a browser, attach it to a pull request or a release, or have CI publish it as a build artifact.
It suits a weekly look at how the method is doing, or a conversation with your team about whether the
review is worth what it costs.

### `/discipline:retro`: changes you accept

`/discipline:retro` turns the signals into a proposal. Run it at the end of a proposal, when you want
to know how the method is working for the project, or on a schedule with `/loop`. It reads `discipline
retro --json` (since the last retro), looks at the records behind the signals worth acting on, checks
what earlier decisions turned down, and writes `docs/proposals/retro-<YYYY-MM-DD>.md`. Each change cites
the signal behind it, for example:

- the tests lens raised `missing-test` nine times: a coverage threshold in the gate instead;
- the architecture lens's findings were refuted half the time, all over one intentional pattern: a
  note in the review context, so reviewers stop raising it;
- answers in the billing area were changed four times out of five: a spec section to write;
- builders needed a repair on most tasks: a builder overlay asking for smaller steps.

Accepting the proposal approves the changes, and they are built as its tasks like any other work.
Nothing rewrites a prompt by itself, and the retro never loosens the fixed rules (the gate, tests for
everything, the bar for blocking questions). It changes only the project's own files: review context,
overlays, project lenses, the gate, `.agents/ENGINEERING.md`, `.agents/WORKING.md`, templates. A lesson
that would hold in any project is drafted as an issue text for you to send upstream, or not.

### Project overlays

`.agents/overlays/<name>.md` adds the project's own text to the plugin's without
forking it. Named after a lens, it follows that lens's checklist (`discipline review checklist <lens>`
prints it under "This project", which is how reviewers read it); named `builder`, it follows the brief
every builder gets; named after a skill (`working`, `answers`, ...), the skill reads it at its end.
Overlays only add: where one contradicts a fixed rule, the fixed rule wins. `discipline overlays`
lists them; the gate fails on one named after no lens, `builder` or skill, and warns on one over 60
lines. They are the project's: `/discipline:upgrade` leaves them alone. A project's own lessons and
principles still go in `.agents/WORKING.md` and `.agents/ENGINEERING.md`; an overlay of a skill adds to
its procedure.

## Engineering principles and stack criteria

Two separate lists with stable IDs, so decisions and review findings can cite them.

**How we build** (`/discipline:engineering`), for every change:

| | |
|---|---|
| E1 | Few moving parts, in the system and in the code |
| E2 | One source of truth per contract, everything else generated |
| E3 | Let the platform enforce the invariants |
| E4 | Exact domain types; country- and customer-specific rules as data |
| E5 | Test against the real thing |
| E6 | Dependencies are liabilities |
| E7 | Secure by default |
| E8 | Built for the profile's users from the start |
| E9 | Observable, with quiet logs |
| E10 | AI components engineered like code: versioned, evaluated, constrained |

**Choosing a stack** (`/discipline:stack`), once per stack decision:

| | |
|---|---|
| S1 | Fit the product, then the team |
| S2 | Few moving parts |
| S3 | Static types end to end, and strict |
| S4 | A healthy dependency ecosystem |
| S5 | Operable by the people who will run it |
| S6 | Reversible where it is cheap to be |
| S7 | The stack supports every engineering principle |

S7 links the two: a stack is a candidate only if it makes E1–E10 easy. The stack guide's capability
checklist shows, per ecosystem, the tools that fill each need; they are illustrations, not
recommendations. A project adds its own principles, numbered on, in `.agents/ENGINEERING.md`.

## Handover files

A new or restarted session recovers its context from files in the repository, not from memory. What
every session reads is kept small on purpose.

**Resuming after a crash.** Each branch's work file holds its continuation point (the next step) and an
"In progress" line, which is written before a step that edits files and cleared when that step is
done. The plugin's hooks keep this from depending on memory alone:

- **Session start:** every new, resumed or compacted session is shown the continuation point, the
  step left in progress if the last session stopped in the middle of one, the files changed after the
  work file was last written, and the queue: tasks building, waiting for review, next or blocked, and
  assumptions answered, to discuss, or open. So a crashed session resumes with "continue", and checks a
  half-done step's files before going on.
- **Stop:** when code changed after the work file was last updated, the agent is asked, once, to
  bring it up to date before it stops (`DISCIPLINE_STOP_CHECK=0` turns this off).
- **The gate and `discipline work`** warn about a work file older than the branch's changes.

```mermaid
flowchart LR
    H(["session-start hook:<br/>continuation point,<br/>step in progress, queue"]) -.-> S
    S([New session]) --> CM["CLAUDE.md<br/>always loaded<br/>(≤ 200 lines)"]
    CM --> RD[".agents/README.md"]
    RD --> ST["STATUS.md<br/>shared: roadmap,<br/>open questions (≤ 150 lines)"]
    RD --> WK["work/&lt;branch&gt;.md<br/>this branch's continuation<br/>point (≤ 80 lines)"]
    RD --> US["USER.md + USER.local.md<br/>the team; you"]
    RD --> HI["HISTORY.md<br/>read the last 3 entries"]
    RD --> EN["ENVIRONMENT.md · WORKING.md · profile.yaml"]
    WK -. "on demand" .-> DE["docs/decisions/<br/>one file each, read by search"]
    WK -. "on demand" .-> SP["docs/SPEC.md<br/>purpose, then by section"]
    WK -. "on demand" .-> TA["docs/tasks/ · docs/assumptions/"]
```

| File | Rule |
|---|---|
| `.agents/STATUS.md` | What everyone shares: the roadmap and the shared open questions. A snapshot, rewritten in place. |
| `.agents/work/<branch>.md` | One per branch (`discipline work`): who works on it, what it owns, its continuation point, the step in progress, and its state. `discipline work --list` shows every branch in flight. Deleted when the branch merges. |
| `.agents/USER.md`, `USER.local.md` | The team's roles and shared preferences; each person's own, not committed. |
| `.agents/WORKING.md` | This project's git policy and lessons: who commits and pushes, per task or per proposal, under the rule that nothing broken is committed. |
| `.agents/HISTORY.md` | A few lines per entry, added at the end; older entries move to `docs/history.md`. |
| `.agents/overlays/` | The project's own text added to a lens checklist, the builder's brief or a skill (`discipline overlays`). |
| `docs/proposals/` | One file per feature: the request in brief, options, questions and answers, build steps, status. |
| `docs/tasks/` | One file per build step of an accepted proposal: what it owns, depends on and proves, its status; done is worked out from the review ledger. |
| `docs/assumptions/` | One checklist per proposal: questions built on the recommended option, answered by ticking. |
| `docs/decisions/` | One file per product or technical decision, with front matter (kind, who decided, area, spec, where it came from), read by `discipline decisions list` and `search`; `docs/DECISIONS.md` is the generated index. |
| `CLAUDE.md` | Rules, not explanations. |

`discipline check` warns (never fails) when one of them passes its budget.

## Working as a team

Several people, each with their own sessions, work on branches. Nothing they share has to be merged by
hand:

```mermaid
gitGraph
    commit id: "set up"
    branch proposal/invoicing
    checkout proposal/invoicing
    commit id: "Task: invoicing/01"
    commit id: "Task: invoicing/02"
    checkout main
    branch fix/rounding
    checkout fix/rounding
    commit id: "Task: rounding/01"
    checkout main
    merge fix/rounding
    merge proposal/invoicing
```

| What | How it stays conflict-free |
|---|---|
| Where each branch stands, and who works on it | Its own work file, read across branches by `discipline work --list`; no branch edits a shared list. STATUS.md holds only the roadmap and shared questions. |
| Tasks | One file each; `discipline tasks plan` never starts a task whose paths another task, branch or review run owns. |
| Decisions | One file each; the index is regenerated (`discipline decisions index`), and the gate checks it. |
| Review state (ledger, history, trees, runs log) and HISTORY.md | Append-only, merged by keeping both sides (`merge=union` in `.gitattributes`, set by `discipline init`). |
| Review coverage | Keyed by content, not branch: what was reviewed on a branch stays reviewed after a clean merge; merged content that neither branch had is due again, as a diff. |
| Spec rule IDs | Two branches can both take "the next" ID; the gate fails on the duplicate, and the second branch renumbers. |
| Personal preferences | `USER.local.md`, not committed. |

The convention: review on the branch before its pull request, and let CI run the gate on every pull
request. Questions go to the people `CLAUDE.md` names, and the standing permission to run the loops can
be given for everyone or per person. With a team tracker, the tracker owns that work exists, its
priority and who is responsible; the repository owns the spec, the decisions, the tasks and their
engineering state. No field is owned by both, so nothing has to be synced both ways.

## The gate

The gate is one command (`make check` or the stack's equivalent) and the only definition of done:
strict lint, tests with coverage thresholds and real services in containers, generated code current,
duplication, vulnerability and licence scans, and `discipline check`, pinned so that local runs and CI
agree:

```sh
uvx --from "git+https://github.com/chaordic-io/discipline@v0.8.1#subdirectory=plugins/discipline" discipline check
```

`discipline tasks built` and `discipline build commit` run the same gate (`gate` in
`.claude/review/project.yaml`) before a task counts as built or anything is committed.

**Gate speed.** A gate grows slower with the codebase, and a slow gate makes long unattended runs slow
and tempts people to skip it. discipline keeps every commit behind the full gate and saves time around
it: each run is timed in `.claude/review/runs.jsonl` (the retro's gate-time signal), a pass is not run
again on the same code, a project can run only the affected checks while building, and the build loop
can commit tasks in [batches](#tasks-and-the-build-loop), guarded by the first-time-quality signal. A
pass is remembered locally (`.claude/review/gate.jsonl`, not committed) against the code it ran on, the records
under `docs/`, `.agents/`, `.claude/review/` and `.claude/build/` left out: the same command isn't run
again on the same code, so the commit reuses the verification's pass when the review changed no code.
Only passes are remembered; `--no-cache` on either command runs the gate anyway.

While building, a project can run only the checks a change affects: `affectedGate` in
`.claude/review/project.yaml` is a command from the stack's own tools (Go's test cache, `nx affected`,
`pytest --testmon` are examples) that gets the changed files in place of `{files}`, shell quoted, or on
standard input when it has no `{files}`. `discipline gate --affected` runs it over the code files changed
since the task's base (`--since <rev>` to choose; the records under `docs/`, `.agents/`, `.claude/review/`
and `.claude/build/` and deleted files aren't given, when only deletions changed the full gate runs, as it
does when the files are too many for one `{files}` command line, and when nothing changed nothing runs), and the build loop's builders and the review loop's fixers are told to run
it instead of the project's prose. `discipline tasks built --affected` uses it in place of the full gate.
Without an `affectedGate`, `--affected` runs the full gate and says so. Every commit still passes the
full gate.

**How often the gate runs.** Every commit passes the full gate on exactly what it commits; what runs
before that depends on where the work is:

| Where | What runs |
|---|---|
| A change only to the records (`docs/`, `.agents/`, `.claude/review/`, `.claude/build/`) | Nothing new: the last pass on the same code is reused |
| Any other file, markdown included | The full gate, unless that exact code passed already |
| A task in an open batch (`build.batch` above 1, with an `affectedGate`) | The affected gate over the task's files |
| A batch closing, or any commit | The full gate (cached when the code is unchanged), then one commit |
| A session committing by hand | The full gate, cached the same way |

Without an `affectedGate` a batch is one task, so every task gets the full gate. Markdown outside the
records counts as code because a gate can read it (this repository's tests check the README's claims
against the code). Checks sized to the change, a task size under which only the affected gate runs,
and paths that never or always count are proposed in `docs/proposals/batch-checks.md`.

**An affected gate when the stack has no tool for it.** A small script can choose the tests from the
import graph, read afresh on every run so it can't go stale. This repository's is
[`.github/affected.py`](.github/affected.py) (standard-library Python and `unittest`): it always runs lint
and `discipline check`, then the test modules that import a changed module or anything importing it;
for other files, the tests that name them. The gate's own definition and the entry points every test
runs through run the full gate. A change to one module checks in seconds instead of four minutes; what
the map misses is caught by the full gate at the batch's commit:

```yaml
affectedGate: python3 .github/affected.py {files}
```

A product with something to run (a web app, a service, a mobile or desktop app) can add a smoke
command: `smoke` in `.claude/review/project.yaml`, a command that starts the product and checks it from
outside (an HTTP health check after start-up, a browser script, a run of the CLI). Unset, nothing
changes. Set, `discipline tasks built --strict` and `discipline build commit` run it after the gate
passes, every time (a pass is never reused), and a failure refuses the task or the commit as the gate's
does, with the end of its output; the commit's `Verified:` line names it. It gets 300 seconds unless it
is written as a mapping with `command:` and `timeout: <seconds>`. It runs in a process group of its own, which is
stopped when it ends or times out; what it starts outside that group (containers, daemons that detach
into a session of their own) the command stops itself, for example with a `trap` that runs `docker
compose down`. Lint and tests stay the gate; `discipline check` fails on a `smoke` of the wrong type.

`discipline check` fails when a file belongs to no review unit (or to two), when the units disagree with
the profile, when a spec rule has no test that names it (if `specRules` is on), when a prompt lacks its
eval set and facets (if the product calls models), when an overlay is named after no lens, `builder` or
skill, when task files are inconsistent (an unknown status,
a missing proposal or dependency, a dependency cycle, two building tasks owning the same paths), and when
a decision's `from:` names a proposal, task or assumption that doesn't exist. It warns, never fails, about what waits for a person or is merely
untidy: open and answered assumptions, blocked tasks, spec markers that point nowhere, commits without
trailers or without a `Verified:` line, over-budget handover files.

## The `discipline` command

| Command | What it does |
|---|---|
| `discipline init [DIR] [--survey]` | Copy the templates into a repository (never overwrites) and enable the plugin; `--survey` copies nothing and lists what already exists. |
| `discipline check` | The gate checks. |
| `discipline config migrate [--dry-run]` | Move the configs that have only their older JSON file (`.agents/profile.json`, `.claude/review/project.json`, `units.json`) to YAML: the same value, checked with the schema before the JSON file is deleted (git still has it when it was committed as it is; the command says when it wasn't); `_comment` keys and the template's comments become comments. A config already in YAML is left alone; one with both files is an error. `--dry-run` changes nothing. |
| `discipline migrate [--dry-run]` | Move a repository set up before 0.9 to the 0.9 layout (`AGENTS.md`, and `.discipline/` for the configs and the review records), a line per step. It refuses (exit 2, nothing changed) while a run is live or the files it would move or edit have uncommitted changes; runs `discipline config migrate`; moves the configs and the review records with `git mv` (`git log --follow` still finds their history); moves `CLAUDE.md` to `AGENTS.md` and writes a `CLAUDE.md` that imports it (with an `AGENTS.md` already there, neither is touched and the merge to do is printed); gives the lines `discipline init` wrote in `.gitignore` and `.gitattributes` the new places; rewrites the units' globs that name an old place. It stages what it changed and prints the commit to make: it commits nothing, and never overwrites what a person wrote. Exit 0 on the 0.9 layout, 1 when something was left for a person. `--dry-run` changes nothing; a second run does nothing. |
| `discipline gate [--affected [--since REV]] [--no-cache] [--json]` | Run the project's gate, or with `--affected` only the checks the changed files affect (`affectedGate`); timed, logged and cached by scope. |
| `discipline tasks new · list · plan · start · built · set` | Tasks from accepted proposals: create one; every task with its state (`--json` for a tracker); what can start next; mark one building, then built after its checks (records the units the review loop reviews next); block, drop or re-ready one. |
| `discipline proposals list · accept · return` | The proposals with their status, who accepted each and when, whether and why one was returned, their task count and whether their structure is complete (`--json` too); record a person's acceptance (`accept <name> --by <person>`), refused unless it is a `proposal` whose Request, Purpose fit, Design and Build steps are filled; send an accepted proposal without tasks back to its author (`return <name> --reason <text> --question <text>`, each repeatable): `status: proposal`, `returned` and a "Returned" section with the reasons and the questions. Both print the commit to make and never commit. |
| `discipline build plan · prepare · integrate · commit · approve · stamp · push · repair · reopen · widen · cleanup · record` | The build loop's bookkeeping: what to build with the settings, each builder's brief (with the `builder` overlay) and when a batch closes (`--batch`), only some proposals' tasks with `--proposal P ...`; a builder's place (in place or a worktree) and guard; bringing a worktree's work back; committing through the gate with trailers and a `Verified:` line saying what ran; a person's approval of a task that changed a unit marked `human: true` (`approve [--by <name>]`), which `commit` needs before it commits it with an `Approved-by:` trailer; printing that line for a person's own commit (`stamp`, running nothing); pushing the branch to its upstream when agents push (`commits.push`; never forced, never the default branch unless `commits.pushDefault`); confining one repair to a batch whose gate fails, and putting it back to building when it still fails; widening a building task's paths by what its builder could not finish inside them (`widen <id> --why <text> -- <path>...`: checked against the other tasks' paths, added to its `owns` and listed as an assumption for a person to confirm); clearing what a dead run left; logging the run to `.claude/review/runs.jsonl`. |
| `discipline prompt builder · repairer · batch-repairer · slicer · reviewer · skeptic · second-verifier · fixer · delta-reviewer · answers` | The prompt each of the loops' agents gets, built by the CLI: from the repository (the task's brief with the `builder` overlay, the project's settings, the review run's plan with each unit's review context and its checks from before the change) and, for what only the loop has (a failed check's output, the findings to verify or fix), a JSON file (`--input FILE`). The workflows' agents (all but `answers`, which is for the DAG runner and takes no `--input`; the build loop's answers step still follows `discipline doc answers`) run it first and follow what it prints, so whatever runs an agent gives it the same text; `--json` adds the text's SHA-256. |
| `discipline assumptions [list] · add · settle` | The checklists in `docs/assumptions/`: what is open, answered, to discuss or unclear; add questions (built on, or `--blocking`; `--json` for several); settle an answer into its decision and, when it asks for a change, a task (`--owns`), or a proposal that builds it once accepted (`--via-proposal`). |
| `discipline trace <proposal \| task \| assumption \| file>` | How and why something was built: the request, decisions, tasks, commits, review outcomes and answers (`--json` too). |
| `discipline decisions new · list · confirm · search · index · check · migrate` | A new decision file (`--from` where it came from, `--supersedes` to replace one); the decisions in force, filtered by kind, who decided, area or spec section; people confirming a decision an agent recorded alone; search decisions, proposals, tasks and answered questions before asking or designing; the index; convert pre-0.5 decisions to front matter. |
| `discipline review plan · show · context · checklist · specifics · diff · touched · record · mark · quota` | The review loop's bookkeeping (the workflow calls these): `checklist` adds the lens's overlay; with `--unit`, `checklist` and `specifics` (`.agents/review-context.md`) read the project's own from before that unit's change; `record` also logs the run, `quota` reads usage for the guard. |
| `discipline review cover [FILE ...] [--unit ID] [--dry-run] [--json]` | Add files under the `roots` that no unit covers to a unit, appending their paths to its `include` in the units file in place, every other line kept; a file the rule can't place is left open with the command to place it. |
| `discipline review requeue --lens L --reason R` | Make reviewed (unit, lens) pairs due again in full, e.g. after a checklist changed. |
| `discipline review status · open · questions · answer` | Coverage per unit and lens; open findings; the review questions still open (each also listed in `docs/assumptions/`). |
| `discipline review baseline --reason R` | Accept existing code without reviewing it; from then on only changes are reviewed. |
| `discipline review evidence [--since DATE]` | The review's evidence as Markdown: coverage with dates, and every finding with its scenario, fix and verifier's reasoning. |
| `discipline retro [--since DATE] [--json]` | The method's signals from the records: findings per lens, kinds, assumptions, failing tasks, flakes, rework, flow, coverage, cost (with time and cost per agent step), gate time, first-time quality per batch size, escaped defects, commits verified. |
| `discipline report [--since DATE] [--out PATH]` | The same signals as one self-contained HTML file with charts (default `.claude/report.html`); no scripts, nothing fetched. |
| `discipline overlays [--json]` | The project's overlays and what each adds to. |
| `discipline lenses show · apply · check` | The lenses the profile selects, and why, from the plugin's lens registry and the profile's own rules (`customLenses` with `when`, `overrides.rules`). |
| `discipline lenses new NAME --why R` | Add a lens of the project's own: its checklist, profile entry and review-context section. |
| `discipline pipelines show · init · diff` | The pipeline files the DAG runner executes (the workflows stay the default in a Claude Code session): `show [build\|review]` prints the pipeline in effect and where it came from (`.discipline/pipelines/<name>.yaml`, else the plugin's default); `init` writes the defaults into `.discipline/pipelines/`, filled from the project's settings, never overwriting a file; `diff --default` prints the project's copy against the current default. `discipline check` runs the fixed rules on the project's copies. |
| `discipline run build · review · status · stop · resume · deliver · doctor` | The build and review loops run as a graph in the CLI (the DAG runner; the workflows stay the default in a Claude Code session): `build [--proposal P ...]` and `review` start a run in a worktree and branch of its own (`--proposal` builds and slices only those proposals' tasks), detached unless `--foreground`, with an optional `--budget steps=N,minutes=M,usd=X` and the usage guard (`--stop-at`, `--stop-at-5h`, on Claude Code only); `status [RUN] [--watch] [--json]` lists the runs, or one run's nodes, with progress, cost, stalls and an ETA; `stop` ends a run's agents and leaves it resumable; `resume` continues a stopped or crashed run from its events; `deliver` retries a delivery that waited; `doctor` probes each mapped runner headless in a throwaway worktree. |
| `discipline delivery detect [--target BRANCH] [--json]` | What the CI files say about how work reaches users, each finding with its file and line: deploys on every push to the target, releases on tags, or can't tell; and the `delivery:` block that follows. It writes nothing: bootstrap and `/discipline:upgrade` show it and ask only when it can't tell. |
| `discipline work [--list]` | This branch's work file, created if missing; or every branch in flight, from git. |
| `discipline spec-rules` · `ai-evals` · `handover` | The individual checks, with details. |
| `discipline doc engineering · working · stack · bootstrap · upgrade · answers · retro · tasks` | The guides, as text (for subagents and outside Claude Code). |

It acts on the git repository around the current directory. Inside Claude Code the plugin puts it on
the PATH; elsewhere, run it with `uvx` as above or `uv tool install` it.

## This repository

discipline is developed with discipline: this repository is set up with its own method (`CLAUDE.md`,
`.agents/`, `docs/`, `.claude/review/`), its gate is `make check`, CI runs it, and every change goes
through its tasks and its review loop. The plugin is loaded from the checkout, so the agents reviewing
a change run the code being changed: start sessions with `claude --plugin-dir plugins/discipline`.
`discipline trace build-workflow` shows how this release's build workflow was built.

```
.claude-plugin/marketplace.json     the chaordic marketplace
plugins/discipline/
  .claude-plugin/plugin.json        the plugin manifest (version)
  skills/                           bootstrap (with templates/), upgrade, working, answers, engineering, stack, retro, tasks
  workflows/                        build-loop.js, review-loop.js
  agents/                           reviewer checklists, review-reader, builder
  hooks/                            the guard; resume on session start, work-file check on stop
  bin/discipline, src/discipline/   the command line tool (pyproject.toml)
  tests/                            the plugin's tests
Makefile                            the gate: make check
CHANGELOG.md                        releases and migration notes
```

Developing: `make check` runs everything (compile and workflow parse, the tests, `discipline check`
from the checkout, and `claude plugin validate` where the CLI is installed); `uv build` in
`plugins/discipline` builds the wheel.

Releasing: bump the version in `plugins/discipline/src/discipline/__init__.py` and
`plugins/discipline/.claude-plugin/plugin.json` (a test checks they agree), add a `CHANGELOG.md` entry
with its migration notes, and tag the commit `v<version>` (the pinned `uvx` line installs from the tag).

Changing the method: a lesson that applies beyond one project goes into `/discipline:working`; a new
engineering principle or stack criterion gets the next number (never renumber: decisions cite them); a
new built-in lens needs a checklist in `agents/`, an entry with its rule in the lens registry
(`src/discipline/lenses.yaml`), tests, and a row in the tables above. A lens only one project needs is
that project's own (`discipline lenses new`), not a built-in one.

## License

[MIT](LICENSE), © 2026 Chaordic GmbH.
