# discipline

**Coding agents are fast. discipline makes them dependable, so you can leave them working for days.**

discipline is a Claude Code plugin that gives coding agents a working method: work starts from a spec
and a proposal you accept, one gate defines done, every change is reviewed by independent agents who
try to prove each other wrong, open questions are built on and raised with you instead of stopping the
work, and everything that was decided, assumed and reviewed is written down in the repository. It is
opinionated about how work gets done and neutral about your stack.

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
there is none). The review loop is a Claude Code
[dynamic workflow](https://code.claude.com/docs/en/workflows.md). These are available on every paid
plan, with API access, and on Bedrock, Google Cloud and Foundry. On Pro, turn them on first: the
Dynamic workflows row in `/config`. An admin can turn them off for an organisation (`disableWorkflows`), and
then the review loop can't run.

## Why discipline

An agent can write a feature in minutes. What it doesn't bring is the discipline around the code:
remembering yesterday's decisions, knowing what "done" means, checking its work with fresh eyes, being
honest about what it guessed, and leaving the repository so the next session can pick it up. Without
that, speed turns into drift, and you can't leave the agent alone for long.

discipline packages that discipline so you install it once and apply it to any repository:

- **You decide what gets built; agents build it.** A feature starts as a proposal: your request word
  for word, the options, and the questions only you can answer. Accepting it is your approval to build
  all of it. Its build steps become tasks the agents work through in order, one at a time or in
  parallel where they don't touch the same code.
- **Work doesn't stop for questions, and nothing is guessed silently.** When the spec doesn't settle
  something, the agent builds the option it recommends and lists the question in a Markdown checklist
  for that proposal. You answer by ticking a box, whenever it suits you: confirm what was built, choose
  another option, or ask to discuss it. Answers become decisions, and changes become tasks. Only a
  question whose wrong answer would change the direction of the product, or destroy something that
  can't be recovered, holds work back.
- **One gate defines done.** A single deterministic check runs the same in every session and in CI, and
  the rule is that nothing failing it is committed: agents follow it, and CI runs the gate on every pull
  request (the plugin installs no commit hook that would enforce it). Failures are investigated to
  their root cause, never re-run until green.
- **A deterministic multi-agent review graph.** Read-only reviewers fan out in parallel through the
  lenses that fit your product (security, behaviour, tests, architecture, duplication, simplicity,
  supply chain, performance, contracts, AI, localisation). Skeptics try to refute every finding, one
  fixer fixes, and the fix is reviewed again. The control flow lives in code, not in the agents: a graph,
  not a swarm.
- **Incremental, so it can run all the time.** Unchanged code is never reviewed twice; changed code is
  reviewed as a diff. A task is only done once the review has seen what it changed.
- **A record of how and why everything was built.** Proposals, decisions (with the alternatives turned
  down and who decided), tasks, assumptions and their answers, and every review finding with its
  scenario, fix and verdict live in the repository. `discipline review evidence` turns the review side
  into a report for a pull request or an audit.
- **Sessions resume without a briefing.** Status, the continuation point, decisions and review state are
  small files in the repository, and the plugin's hooks hand them to every new session. A crash, a new
  machine or a new teammate picks up where things stopped.
- **Principles you can cite.** Engineering principles E1–E10 and stack criteria S1–S7 have stable
  numbers, so every decision and finding says what it rests on.

The result: agents you can leave working, whose output you can trust and trace back to a reason.

## How work flows

```mermaid
flowchart TD
    R([Your request]) --> P["Proposal<br/>request verbatim, options,<br/>your questions"]
    P -- "you accept" --> T["Tasks<br/>one file per build step:<br/>owns, depends on"]
    T --> PL{"discipline tasks plan:<br/>what can start?"}
    PL --> B["Build<br/>spec first, tests in<br/>the same change"]
    B --> G{"Gate passes?"}
    G -- no --> RC["Root cause,<br/>fix + regression test"] --> G
    G -- yes --> RL["Review loop<br/>review · refute · fix ·<br/>re-review the fix"]
    RL --> D(["Task done:<br/>built and reviewed"])
    D --> PL
    B -. "spec silent" .-> A["Build the recommendation,<br/>list it in<br/>docs/assumptions/&lt;proposal&gt;.md"]
    RL -. "spec silent" .-> A
    A -. "you tick an answer,<br/>whenever it suits you" .-> S["Decision recorded;<br/>a change becomes a task"]
    S -.-> T
```

The only points where work waits for you are accepting a proposal and the rare blocking question.
Everything else you review after the fact, from files written for that purpose: the assumptions
checklist, the decisions, the review evidence.

## Where it fits: a software factory, light by design

An "AI software factory" turns requests into shipped software with agents doing the building, inside a
repeatable system with verification that doesn't trust the builders. discipline is the method and the
quality layer of such a factory. It is deliberately a *light* factory: people approve what gets built
and answer the questions that matter, asynchronously; it doesn't aim for "specs in, software out" with
nobody reading the result.

| Factory part | What discipline brings | What each project plugs in |
|---|---|---|
| **Intake** | Proposals with your request verbatim, options, questions and build steps; accepting one approves the work. | Where requests come from: a tracker (Jira, Linear, GitHub issues) linked by `tracker:`, with no field owned by both sides; `discipline tasks list --json` reports state back. |
| **Specification** | `docs/SPEC.md` with its purpose and non-goals, one file per decision with the alternatives turned down, spec rules pinned to tests by ID. | The product's spec and its domain rules. |
| **Planning** | Tasks with ownership and dependencies; `discipline tasks plan` picks what can start without two agents editing the same code. | How fine-grained tasks are. |
| **Building** | The way of working (`/discipline:working`): spec first, tests in the same change, self-contained briefs for delegated work. | The stack and its tools (`/discipline:stack` helps choose). |
| **Verification** | One gate as the only definition of done, `discipline check` inside it, and the rule that nothing failing it is committed. | The gate command itself: lint, tests against real services, coverage, scans for your stack; CI to run it. |
| **Independent review** | The review loop: lenses chosen by the product profile, skeptic verification, one fixer, diff-only re-review, a ledger so nothing is reviewed twice. | Review units (how the code splits), the review context (layering, sizes, contracts), any lens of your own (`discipline lenses new`). |
| **Human judgement** | Assumption checklists answered by ticking; the very high bar for blocking; answers turned into decisions and tasks. | Who answers which questions. |
| **Traceability** | Proposals, decisions, tasks, assumptions, review history and evidence, all in the repository. | Commit and branch conventions (`.agents/WORKING.md`). |
| **Delivery** | The rule that nothing failing the gate is committed, with CI running the gate; who commits and pushes is an explicit policy. | Deployment and release: your pipeline. |

What discipline does not do: host or schedule agents outside Claude Code, choose a stack for you, or
replace your tracker or your deployment pipeline. A workflow that builds tasks in parallel worktrees is
on the roadmap; today the main session builds them, delegating where the plan allows.

## What it costs

discipline trades some speed for trust, and it's worth being plain about the trade:

- **Each feature takes longer to deliver, but is more likely to work first time.** The spec is updated
  first, features start as a proposal whose questions get answered, tests come in the same change, and
  nothing is done until the gate and the review loop have passed. An agent left to itself would declare
  it finished sooner, and you would find out later what it missed.
- **Reviews cost tokens and time.** A review run spawns a reviewer per unit, skeptics, a fixer and
  re-reviewers. As an illustration (one small sample project, not a benchmark): the first run over
  three units took about 13 agent calls and six minutes; a later run, after a small change, took 5.
  Incremental review keeps this down, but it isn't free. It is likely cheaper over the life of a
  feature: a bug caught in review costs one fix, while one found later costs a fix, the regression that
  fix causes, and the fix after that, each with the context rebuilt from scratch.
- **You review assumptions after the fact.** Because work doesn't wait, some of what is built rests on a
  recommendation you may overturn, and then that part is rebuilt. The checklist keeps this visible and
  cheap to act on; a question that would be expensive to get wrong waits for you instead.

What the time buys back: less rework, fewer regressions (and fewer of the expensive kind: other tenants'
data, money, permissions), and no hours spent reconstructing why something is the way it is. It pays
off on products that live and change; for a throwaway prototype, a spike or hackathon code, it's more
process than the work needs.

---

[Set up a repository](#set-up-a-repository) · [How the parts fit](#how-the-parts-fit) ·
[The way of working](#the-way-of-working) · [Tasks](#tasks-and-the-queue) ·
[Assumptions](#assumptions-answered-by-ticking) · [The review loop](#the-review-loop) ·
[Reviewers](#reviewers-chosen-by-the-product) · [Principles](#engineering-principles-and-stack-criteria) ·
[Handover files](#handover-files) · [Working as a team](#working-as-a-team) · [The gate](#the-gate) ·
[The `discipline` command](#the-discipline-command) · [This repository](#this-repository)

## Set up a repository

In the repository, run:

```
/discipline:bootstrap
```

The agent first surveys the repository, then copies the templates and asks three batches of
questions, each with a recommended answer: the **product** (its purpose, success measures and
non-goals, which open the spec, and what kind of product it is, which decides the reviewers), the
**stack** (which decides the gate and tools) and **how you work** (who commits and pushes, whether
agents may run the review loop on their own and within which usage limits, your standing
preferences). Whatever you choose, the rule is the same: nothing is committed unless the gate
passes (agents follow it and CI runs the gate; nothing installs a commit hook). It fills in the files,
wires the gate, records the decisions, and with your go-ahead runs a first review. Setting up also
enables the plugin in the repository's `.claude/settings.json`, so everyone who opens it works the same
way.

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
    A->>A: fill CLAUDE.md, .agents/, review units, gate
    A->>D: discipline check (until it passes)
    A->>U: first decision, STATUS continuation point
    U-->>A: go-ahead
    A->>A: /discipline:review-loop
```

When the plugin moves to a new version, `/discipline:upgrade` applies the [changelog](CHANGELOG.md)'s
migration notes to the repository.

## How the parts fit

The method is split by who owns each part. The **plugin** holds everything generic and versioned; the
**repository** holds only what belongs to the project; **CI** runs the same checks with no Claude
involved.

```mermaid
flowchart LR
    subgraph P["discipline plugin (versioned)"]
        direction TB
        SK["Skills<br/>bootstrap · upgrade · working<br/>engineering · stack"]
        WF["Workflow<br/>review-loop"]
        AG["Agents<br/>11 lens checklists<br/>+ review-reader"]
        HK["Hooks<br/>read-only guard ·<br/>session start · stop"]
        CLI["discipline command<br/>(stdlib Python)"]
    end
    subgraph R["Your repository (project-owned)"]
        direction TB
        CM["CLAUDE.md<br/>binding rules"]
        AGS[".agents/<br/>profile · STATUS · work files<br/>USER · HISTORY · review-context"]
        DOC["docs/<br/>SPEC · decisions · proposals<br/>tasks · assumptions"]
        RV[".claude/review/<br/>units · project · ledger"]
    end
    subgraph C["CI (no Claude)"]
        G["gate: lint, tests, …<br/>+ discipline check"]
    end
    SK -- templates --> R
    WF -- reads/writes --> RV
    AG -- read --> AGS
    CLI -- checks --> R
    CLI -. "uvx, pinned" .-> G
    G -- checks --> R
```

| Part | What it is |
|---|---|
| `/discipline:bootstrap` | Set a repository up: templates, questions, reviewers, gate. |
| `/discipline:upgrade` | Move a repository to a newer plugin version. |
| `/discipline:working` | The way of working (below), including tasks and assumptions. |
| `/discipline:engineering` | The engineering principles E1–E10. |
| `/discipline:stack` | Choosing a stack: criteria S1–S7, shapes by product kind, capability checklist, examples. |
| `/discipline:review-loop` | The review loop workflow. |
| `discipline:*-reviewer` agents | One generic checklist per lens; usable by hand too ("use discipline:security-auditor on the auth package"). |
| `discipline:review-reader` | The read-only agent the loop runs reviewers and verifiers in; a hook blocks its writes. |
| `discipline` | The command line tool: gate checks, tasks, assumptions, decisions and the loop's bookkeeping. |

## The way of working

You own the product and make product decisions; the main session clarifies, writes proposals and
specs, builds or delegates, verifies and reports; subagents do bounded work from a self-contained
brief; reviewers are read-only. Every request goes through the same loop:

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

- **Every failure is ours.** A red gate, a flaky test, a stray error log is investigated to its root
  cause and fixed with a regression test, whether this change caused it or not. Re-running until green
  is not a fix.
- **Never commit broken code.** Whoever commits, a commit compiles, lints clean and passes its tests.
  Who commits and pushes (you; agents as you, with you pushing; or agents) is your choice, recorded in
  `.agents/WORKING.md`.
- **Decisions are written down when they are made**, not at the end, so a crash or a context reset
  loses nothing. Product and technical decisions alike, each in its own file with front matter that
  says what kind it is and who made it: an agent alone (technical choices only), agents and developers
  together, or people on their own. Each records the alternatives turned down and the approaches tried
  and abandoned, with the reasons, and agents check them before designing, so a rejected solution
  isn't proposed again unless its reason no longer holds:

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

## Tasks and the queue

A task is one build step of an accepted proposal, in a file of its own:
`docs/tasks/<proposal>/<NN>-<slug>.md`. One file each, so branches and sessions never conflict over
statuses.

```markdown
---
title: Invoice numbers from a sequence
proposal: docs/proposals/invoicing.md
status: ready                # draft | ready | building | built | blocked | dropped
owns: [src/billing/numbering/]
depends-on: [invoicing/01]
spec: ["4.1"]
acceptance: [tests/test_numbering.py]
---
```

- **The queue** is the accepted proposals, oldest first, each one's tasks in order. `discipline tasks
  plan` names what can start: its proposal is accepted, every task it depends on is done, no blocking
  question holds it, and no other task or branch owns its paths. One at a time by default; `--max N`
  gives several whose paths don't overlap, and a task marked `exclusive` runs alone.
- **Done means reviewed.** `discipline tasks start` snapshots the tree; `discipline tasks built`
  records the units the task changed. The task is done once the review loop has reviewed every lens of
  those units since, worked out from the ledger, never stored. A task that depends on another waits
  until that one is done, not just built, so the review's fixes never land under work built on top.
- **Builders build; only the review loop's fixer fixes findings.** Each change is either "built for a
  task" or "fixed for a finding".

## Assumptions, answered by ticking

When the spec doesn't settle something while a proposal is built, or the review loop finds such a gap,
the agent builds the option it recommends and lists the question in `docs/assumptions/<proposal>.md`,
next to the proposal it belongs to:

```markdown
- [ ] **A3. Do credit notes keep the invoice's number?** — built (task invoicing/02 · src/billing/credit.py)
  Spec 4.2 says every document is numbered, not whether a credit note is a document of its own.
  - [x] Keep the invoice's number _(recommended, built)_
  - [ ] Their own sequence
  - [ ] Other:
```

- **To answer, tick the question.** Keep the ticked option to confirm what was built; tick another to
  have it changed; or tick "Other:" with a few words, a link to a longer description, or "discuss in
  chat", and the next session raises it with you. Commit your ticks: git says who answered.
- **Agents process the answers** (`discipline assumptions` lists them, and every session start says
  when there are any): the answer becomes a decision, the spec is updated, and a change becomes a task,
  approved by your answer. The same happens whether the question came from building or from review.
- **Blocking is a very high bar.** Only a question whose wrong answer would take the product, or a large
  piece of work, in a different direction, or destroy what can't be recovered, gets nothing built and
  holds back its task. Wording, defaults, and anything that can be changed or removed later never do.
- The spec marks text that rests on an open assumption, `(assumed <date>, not confirmed;
  docs/assumptions/invoicing.md#a3)`, and the gate keeps those markers honest.

## The review loop

A deterministic multi-agent review graph: reviewers fan out in parallel, one per unit; skeptics try to
refute every finding; a single fixer works under strict rules; and a bounded fix-and-re-review cycle
closes the loop. The control flow lives in code, not in the agents, so every run follows the same path
and leaves evidence.

`/discipline:review-loop` reviews the repository a few units at a time. If you gave agents a standing
permission during setup (recorded in `CLAUDE.md`, with its limits), they run it on their own at the
end of each task or phase; otherwise they propose a run and wait for your go-ahead. Each **unit** is a
feature or package (roughly 10–40 files) with the **lenses** that apply to it. A ledger records the
content hash each (unit, lens) pair was last reviewed at, so unchanged code is never reviewed twice, and
a changed unit is reviewed as a diff since its last review.

```mermaid
flowchart TD
    PL["Plan<br/>pick stale (unit, lens) pairs,<br/>never-reviewed first; snapshot the tree"] --> RV
    subgraph RO["Read-only (discipline:review-reader, guarded by the hook)"]
        RV["Review<br/>one reviewer per unit applies<br/>every pending lens's checklist"] --> VF["Verify<br/>a skeptic tries to refute<br/>each finding"]
        VF --> SO{"Refuted, critical/high,<br/>security or supply chain?"}
        SO -- yes --> V2["Second, independent verifier"]
    end
    SO -- no --> TC
    V2 --> TC{"Did the read-only phases<br/>change any file?"}
    TC -- yes --> STOP["Fix and mark nothing;<br/>list the files"]
    TC -- no --> SPLIT{"Kind of finding"}
    SPLIT -- "confirmed defect" --> FX["Fix<br/>one fixer for all findings;<br/>lint + affected tests"]
    SPLIT -- "question" --> FX
    SPLIT -- "blocking question" --> QU["Nothing built;<br/>listed for you"]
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
- **Questions become assumptions.** Where the spec, the decisions and the proposals don't settle a
  behaviour, the reviewer raises a question with options and a recommendation, and a verifier checks
  the documents really don't answer it (a question no verifier could judge is verified again next run
  before anything is built). The fixer builds the recommendation, and the question goes into the
  assumptions checklist for you, like any other; a blocking one gets nothing built and holds back the
  tasks in its unit. `discipline assumptions settle` records your answer and also closes the review
  question.
- **Lens context.** A unit can name files outside it that a lens depends on, such as the API contract
  for the contracts lens. Editing the contract re-queues the contract review of every unit that
  implements or consumes it, and nothing else.
- **Evidence.** Every outcome is recorded with its scenario, fix and verifier's reasoning, and tied to the
  exact code snapshot that was reviewed; the ledger records which content each lens reviewed, and when.
  `discipline review evidence [--since <date>]` prints it as Markdown, ready for a pull request
  description or an audit.
- **Usage guard.** `stopAt` (weekly %) and `stopAt5h` stop a run gracefully near your usage limits.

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

The project profile (`.agents/profile.json`) records what kind of product this is. `discipline lenses
apply` turns it into lenses, so reviewers run only where they can find something.

```mermaid
flowchart TD
    PF[".agents/profile.json"] --> CORE["Always:<br/>security · behaviour · tests<br/>architecture · duplication<br/>simplicity · supply-chain"]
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

**Turning a lens off.** Name it in the profile's `overrides.remove`, with the reason, and run
`discipline lenses apply`. Any lens can be turned off this way, the always-on ones included:

```json
"overrides": { "add": {}, "remove": { "duplication": "generated SDK; repetition is deliberate" } }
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
chain have. Editing a checklist doesn't re-queue earlier reviews; when its rules really change,
`discipline review requeue --lens gdpr --reason "..."` makes the lens due again on every unit, in full.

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
  assumptions answered and waiting to be processed or to be discussed. So a crashed session resumes
  with "continue", and checks a half-done step's files before going on.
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
    RD --> EN["ENVIRONMENT.md · profile.json"]
    WK -. "on demand" .-> DE["docs/decisions/<br/>one file each, read by search"]
    WK -. "on demand" .-> SP["docs/SPEC.md<br/>purpose, then by section"]
    WK -. "on demand" .-> TA["docs/tasks/ · docs/assumptions/"]
```

| File | Rule |
|---|---|
| `.agents/STATUS.md` | What everyone shares: the roadmap and the shared open questions. A snapshot, rewritten in place. |
| `.agents/work/<branch>.md` | One per branch (`discipline work`): who works on it, what it owns, its continuation point, the step in progress, and its state. `discipline work --list` shows every branch in flight. Deleted when the branch merges. |
| `.agents/USER.md`, `USER.local.md` | The team's roles and shared preferences; each person's own, not committed. |
| `.agents/WORKING.md` | This project's git policy and lessons: who commits and pushes, under the rule that nothing broken is committed. |
| `.agents/HISTORY.md` | A few lines per entry, added at the end; older entries move to `docs/history.md`. |
| `docs/proposals/` | One file per feature: the request verbatim, options, questions and answers, build steps, status. |
| `docs/tasks/` | One file per build step of an accepted proposal (`discipline tasks new`): what it owns, what it depends on, its status; done is worked out from the review ledger. |
| `docs/assumptions/` | One checklist per proposal: questions built on the recommended option, answered by ticking (`discipline assumptions`). |
| `docs/decisions/` | One file per product or technical decision (`discipline decisions new`), with front matter (kind, who decided, area, spec), read by `discipline decisions list` and `search`; `docs/DECISIONS.md` is the generated index. |
| `CLAUDE.md` | Rules, not explanations. |

`discipline check` warns (never fails) when one of them passes its budget.

## Working as a team

Several people, each with their own sessions, work on branches. Nothing they share has to be merged by
hand:

```mermaid
gitGraph
    commit id: "set up"
    branch feature/a
    checkout feature/a
    commit id: "work/feature--a.md"
    commit id: "a: review loop"
    checkout main
    branch feature/b
    checkout feature/b
    commit id: "work/feature--b.md"
    commit id: "b: review loop"
    checkout main
    merge feature/a
    merge feature/b
    commit id: "fold work files"
```

| What | How it stays conflict-free |
|---|---|
| Where each branch stands, and who works on it | Its own work file, read across branches by `discipline work --list`; no branch edits a shared list. STATUS.md holds only the roadmap and shared questions. |
| Tasks | One file each; `discipline tasks plan` never starts a task whose paths another task or branch owns. |
| Decisions | One file each; the index is regenerated (`discipline decisions index`), and the gate checks it. |
| Review state (ledger, history, trees) and HISTORY.md | Append-only, merged by keeping both sides (`merge=union` in `.gitattributes`, set by `discipline init`). |
| Review coverage | Keyed by content, not branch: what was reviewed on a branch stays reviewed after a clean merge; merged content that neither branch had is due again, as a diff. |
| Spec rule IDs | Two branches can both take "the next" ID; the gate fails on the duplicate, and the second branch renumbers. |
| Personal preferences | `USER.local.md`, not committed. |

The convention: review on the branch before its pull request, and let CI run the gate on every pull
request. Questions go to the people `CLAUDE.md` names, and the standing permission to run the loop can
be given for everyone or per person. With a team tracker, the tracker owns that work exists, its
priority and who is responsible; the repository owns the spec, the decisions, the tasks and their
engineering state. No field is owned by both, so nothing has to be synced both ways.

## The gate

The gate is one command (`make check` or the stack's equivalent) and the only definition of done:
strict lint, tests with coverage thresholds and real services in containers, generated code current,
duplication, vulnerability and licence scans, and `discipline check`, pinned so that local runs and CI
agree:

```sh
uvx --from "git+https://github.com/chaordic-io/discipline@v0.6.0#subdirectory=plugins/discipline" discipline check
```

`discipline check` fails when a file belongs to no review unit (or to two), when the units disagree with
the profile, when a spec rule has no test that names it (if `specRules` is on), when a prompt lacks its
eval set and facets (if the product calls models), and when task files are inconsistent (an unknown
status, a missing proposal or dependency, a dependency cycle, two building tasks owning the same paths).
It warns, never fails, about what waits for a person: open and answered assumptions, blocked tasks,
spec markers that point nowhere, over-budget handover files.

## The `discipline` command

| Command | What it does |
|---|---|
| `discipline init [DIR] [--survey]` | Copy the templates into a repository (never overwrites) and enable the plugin; `--survey` copies nothing and lists what already exists. |
| `discipline check` | The gate checks. |
| `discipline tasks new · list · plan · start · built · set` | Tasks from accepted proposals: create one; every task with its state (`--json` for a tracker); what can start next; mark one building, then built (records the units the review loop reviews next); block, drop or re-ready one. |
| `discipline assumptions [list] · add · settle` | The checklists in `docs/assumptions/`: what is open, answered, to discuss or unclear; add a question (built on, or `--blocking`); settle an answer into its decision and, when it asks for a change, a task. |
| `discipline decisions new · list · confirm · search · index · check · migrate` | A new decision file (`--supersedes` to replace one); the decisions in force, filtered by kind, who decided, area or spec section; people confirming a decision an agent recorded alone; search decisions, proposals, tasks and answered questions before asking or designing; the index; convert pre-0.5 decisions to front matter. |
| `discipline review plan · show · checklist · diff · touched · record · mark` | The review loop's bookkeeping (the workflow calls these). |
| `discipline review requeue --lens L --reason R` | Make reviewed (unit, lens) pairs due again in full, e.g. after a checklist changed. |
| `discipline review status · open · questions · answer` | Coverage per unit and lens; open findings; the review questions still open (each also listed in `docs/assumptions/`). |
| `discipline review baseline --reason R` | Accept existing code without reviewing it; from then on only changes are reviewed. |
| `discipline review evidence [--since DATE]` | The review's evidence as Markdown: coverage with dates, and every finding with its scenario, fix and verifier's reasoning. |
| `discipline lenses show · apply · check` | The lenses the profile selects, and why. |
| `discipline lenses new NAME --why R` | Add a lens of the project's own: its checklist, profile entry and review-context section. |
| `discipline work [--list]` | This branch's work file, created if missing; or every branch in flight, from git. |
| `discipline spec-rules` · `ai-evals` · `handover` | The individual checks, with details. |
| `discipline doc engineering · working · stack · bootstrap · upgrade` | The guides, as text. |

It acts on the git repository around the current directory. Inside Claude Code the plugin puts it on
the PATH; elsewhere, run it with `uvx` as above or `uv tool install` it.

## This repository

discipline is developed with discipline: this repository is set up with its own method (`CLAUDE.md`,
`.agents/`, `docs/`, `.claude/review/`), its gate is `make check`, CI runs it, and every change goes
through the review loop. The plugin is loaded from the checkout, so the reviewers reviewing a change
are the code being changed: start sessions with `claude --plugin-dir plugins/discipline`.

```
.claude-plugin/marketplace.json     the chaordic marketplace
plugins/discipline/
  .claude-plugin/plugin.json        the plugin manifest (version)
  skills/                           bootstrap (with templates/), upgrade, working, engineering, stack
  workflows/review-loop.js          the review loop
  agents/                           reviewer checklists and review-reader
  hooks/                            the read-only guard; resume on session start, work-file check on stop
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
new built-in lens needs a checklist in `agents/`, an entry in `CATALOGUE` and a rule in `decide`
(`src/discipline/lenses.py`), tests, and a row in the tables above. A lens only one project needs is
that project's own (`discipline lenses new`), not a built-in one.

## License

[MIT](LICENSE), © 2026 Chaordic GmbH.
