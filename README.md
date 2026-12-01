# discipline

**Coding agents are fast. discipline makes them dependable.**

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
remembering yesterday's decisions, knowing what "done" means, checking its work with fresh eyes, asking
instead of guessing, and leaving the repository so the next session can pick it up. Without that,
speed turns into drift.

**discipline** packages that discipline as a Claude Code plugin: a working method you install once and
apply to any repository. It's opinionated about how work gets done and neutral about the stack.

- **A spec-driven harness.** The spec and your recorded decisions are the contract. Code is reviewed
  against them and business rules are pinned to tests. Where the spec is silent, agents ask you, with
  options and a recommendation, instead of deciding for you. An assumption made to keep work moving is
  marked and flagged by the gate until you confirm it.
- **One gate defines done.** A single deterministic check runs the same in every session and in CI.
  Failures are investigated to their root cause, never re-run until green.
- **A deterministic multi-agent review graph.** Read-only reviewers fan out in parallel, through the
  lenses that fit the product (security, behaviour, tests, architecture, performance, supply chain,
  contracts, AI, localisation). Skeptics try to refute every finding, one fixer fixes, and the fix is
  reviewed again. The control flow lives in code, not in the agents: a graph, not a swarm.
- **Incremental, so it can run all the time.** Unchanged code is never reviewed twice, and changed code
  is reviewed as a diff.
- **Evidence, not just assurance.** Every review leaves a record in the repository: what was reviewed
  through which lens, each finding with its failure scenario, fix and verdict, and every question with
  its answer. `discipline review evidence` turns it into a report for a pull request or an audit.
- **Context engineering by default.** Status, decisions, the spec and the review state are small files
  in the repository, so a crashed session, a new machine or a new teammate picks up where things
  stopped. Branches keep their own progress, and review state merges without conflicts.
- **Evals where the product uses AI.** Every prompt has an eval set, checked by the gate.
- **Principles you can cite.** Engineering principles E1–E10 and stack criteria S1–S7 have stable
  numbers, so every decision and finding says what it rests on.

The result: agents you can leave working, whose output you can trust and trace back to a reason.

### What it costs

discipline trades some speed for trust, and it's worth being plain about the trade:

- **Each feature takes longer to deliver, but is more likely to work first time.** The spec is updated
  first, features start as a proposal whose questions get answered, tests come in the same change, and
  nothing is done until the gate, the slow suites and the review loop have passed. An agent left to
  itself would declare it finished sooner, and you would find out later what it missed.
- **Reviews cost tokens and time.** A review run spawns a reviewer per unit, skeptics, a fixer and
  re-reviewers. As an illustration (one small sample project, not a benchmark): the first run over
  three units took about 13 agent calls and six minutes; a later run, after a small change, took 5.
  Incremental review keeps this down, since unchanged code is never reviewed again, but it isn't free.
  It is likely cheaper over the life of a feature, though: a bug caught in review costs one fix, while
  one found later costs a fix, the regression that fix causes, and the fix after that, each with the
  context rebuilt from scratch.
- **Questions wait for people.** When the spec doesn't settle something that matters, the work on it
  waits for an answer instead of being guessed. That is the point, and it can still hold a feature up.

What the time buys back: less rework, fewer regressions (and fewer of the expensive kind: other tenants'
data, money, permissions), and no hours spent reconstructing why something is the way it is.
It pays off on products that live and change; for a throwaway prototype, a spike or hackathon code,
it's more process than the work needs.

- [Install](#install) · [Why discipline](#why-discipline) · [Set up a repository](#set-up-a-repository) · [How the parts fit](#how-the-parts-fit)
- [The way of working](#the-way-of-working) · [The review loop](#the-review-loop) · [Reviewers](#reviewers-chosen-by-the-product)
- [Principles](#engineering-principles-and-stack-criteria) · [Handover files](#handover-files) · [Working as a team](#working-as-a-team) · [The gate](#the-gate)
- [The `discipline` command](#the-discipline-command) · [This repository](#this-repository)

## Set up a repository

In the repository, run:

```
/discipline:bootstrap
```

The agent first surveys the repository, then copies the templates and asks three batches of
questions, each with a recommended answer:
the **product** (its purpose, success measures and non-goals, which open the spec, and what kind of
product it is, which decides the reviewers), the **stack** (which decides the gate and tools) and
**how you work** (who commits, whether agents may run the review loop on their own and within which
usage limits, your standing preferences). It fills in the files, wires the gate, records
the decisions, and with your go-ahead runs a first review. Setting up also enables the plugin in the
repository's `.claude/settings.json`, so everyone who opens it works the same way.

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
    A->>U: first DECISIONS entry, STATUS continuation point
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
        HK["Hook<br/>read-only guard"]
        CLI["discipline command<br/>(stdlib Python)"]
    end
    subgraph R["Your repository (project-owned)"]
        direction TB
        CM["CLAUDE.md<br/>binding rules"]
        AGS[".agents/<br/>profile · STATUS · USER<br/>HISTORY · review-context"]
        DOC["docs/<br/>SPEC · DECISIONS · proposals"]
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
| `/discipline:working` | The way of working (below). |
| `/discipline:engineering` | The engineering principles E1–E10. |
| `/discipline:stack` | Choosing a stack: criteria S1–S7, shapes by product kind, capability checklist, examples. |
| `/discipline:review-loop` | The review loop workflow. |
| `discipline:*-reviewer` agents | One generic checklist per lens; usable by hand too ("use discipline:security-auditor on the auth package"). |
| `discipline:review-reader` | The read-only agent the loop runs reviewers and verifiers in; a hook blocks its writes. |
| `discipline` | The command line tool: gate checks and the loop's bookkeeping. |

## The way of working

The user owns the product and makes product decisions; the main session clarifies, writes proposals and
specs, delegates, verifies and reports; subagents do bounded work from a self-contained brief; reviewers
are read-only. Every request goes through the same loop.

```mermaid
flowchart TD
    R([Request]) --> C{"Genuinely the<br/>user's call?"}
    C -- yes --> Q["Ask: options +<br/>recommendation"]
    Q --> C
    C -- no --> F{"A new<br/>feature?"}
    F -- yes --> PR["Proposal in docs/proposals/<br/>open questions batched"]
    PR --> S
    F -- no --> S["Spec first:<br/>update docs/SPEC.md,<br/>record docs/DECISIONS.md"]
    S --> I["Implement with tests<br/>in the same change"]
    I --> V{"Gate passes?<br/>(only definition of done)"}
    V -- no --> RC["Root-cause it,<br/>fix + regression test"]
    RC --> V
    V -- yes --> SL["Slow suites, visual checks,<br/>claims and conformance tests"]
    SL --> RL["Review loop"]
    RL --> W["Write it down:<br/>STATUS, HISTORY, DECISIONS"]
    W --> RP([Report: numbers, decisions needed, next steps])
```

Some rules run through all of it:

- **Every failure is ours.** A red gate, a flaky test, a stray error log is investigated to its root
  cause and fixed with a regression test, whether this change caused it or not. Re-running until green
  is not a fix.
- **Decisions are written down when they are made**, not at the end, so a crash or a context reset
  loses nothing. Product and technical decisions alike, each in its own file with front matter that
  says what kind it is and who made it: an agent alone, agents and developers together, or developers
  on their own. Each records the alternatives turned down and the approaches tried and abandoned, with
  the reasons, and agents check them before designing, so a rejected solution isn't proposed again
  unless its reason no longer holds:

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
  `discipline decisions search <words>` also finds proposals (dropped ones included) and answered
  review questions. Proposals and work files carry front matter too.
- **Accepting a proposal is the approval to build it.** Its build steps become tasks, one file each in
  `docs/tasks/`, each naming the paths it owns and the tasks it depends on. `discipline tasks plan`
  names what can be built next; a task is **done** only once the review loop has reviewed what it
  changed, and the tasks that depend on it wait until then. Builders build, and only the review loop's
  fixer fixes findings. With concurrency 1 (the default) it is one task at a time, built then
  reviewed; `--max N` builds tasks whose paths don't overlap in parallel.
- **Build the recommendation, raise the question, answer it when it suits you.** Where an accepted
  proposal's build, or the review loop, meets a question the spec doesn't settle, the agent builds the
  option it recommends and lists the question in `docs/assumptions/<proposal>.md`: a Markdown checklist
  with the built option ticked. You read it whenever you like and answer by ticking: the question to
  confirm, another option to change it, or "Other:" with a few words, a link, or "discuss in chat".
  Agents process the answers into decisions (git says who answered), and an answer that asks for a
  change becomes a task, the same way whichever loop raised it. Only **blocking** questions hold work
  back, and the bar is very high: the wrong answer would change the direction of the product or of a
  large piece of work, or destroy what can't be recovered.

  ```markdown
  - [ ] **A3. Do credit notes keep the invoice's number?** — built (task invoicing/02 · src/billing/credit.py)
    - [x] Keep the invoice's number _(recommended, built)_
    - [ ] Their own sequence
    - [ ] Other:
  ```
- **Verification has layers**, in order of cost: targeted checks while iterating, the gate, slow suites,
  screenshots for UI, claims tests (copy can't claim what the code doesn't do), conformance evidence for
  rule engines, the review loop.
- **Delegation** gives each agent a self-contained brief and never lets two agents edit the same area;
  several sessions on one repository split ownership by directory.

The full text is `/discipline:working`.

## The review loop

A deterministic multi-agent review graph: reviewers fan out in parallel, one per unit; skeptics try to
refute every finding; a single fixer works under strict rules; and a bounded fix-and-re-review cycle
closes the loop. The control flow lives in code, not in the agents, so every run follows the same path
and leaves evidence.

`/discipline:review-loop` reviews the repository a few units at a time. If you gave agents a standing
permission during setup (recorded in `CLAUDE.md`, with its limits), they run it on their own at the
end of each phase; otherwise they propose a run and wait for your go-ahead. Each **unit** is a feature or
package (roughly 10–40 files) with the **lenses** that apply to it. A ledger records the content hash
each (unit, lens) pair was last reviewed at, so unchanged code is never reviewed twice, and a changed unit
is reviewed as a diff since its last review.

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
    SPLIT -- "question, not blocking" --> FX
    SPLIT -- "question, blocking" --> QU["Nothing built; listed for people<br/>(docs/assumptions/)"]
    SPLIT -- "confirmed defect" --> FX["Fix<br/>one fixer: fixes defects, builds<br/>recommendations; lint + affected tests"]
    SPLIT -- "refuted" --> RJ["Rejected, with the reason;<br/>never raised again"]
    FX --> DL["Delta review<br/>only the fixer's diff"]
    DL -- "new findings" --> FX
    DL -- clean --> RC
    QU --> RC
    RJ --> RC
    STOP --> RC
    RC["Record<br/>outcomes to history, assumptions<br/>and questions to docs/assumptions/,<br/>mark reviewed pairs in the ledger"]
```

What keeps it trustworthy and cheap:

- **Read-only reviewers, twice over.** Reviewers and verifiers run as `discipline:review-reader`, which
  has no editing tools; the plugin's hook blocks any write it tries through Bash; and `discipline review
  touched` checks afterwards that nothing changed.
- **No repeats.** Reviewers see every earlier finding in their unit. A rejected finding stays rejected
  unless the code changes so that the reason no longer holds.
- **Questions, built on and listed.** Where the spec, the decisions and the proposals don't settle a
  behaviour, the reviewer raises a question with options and a recommendation. A verifier checks the
  documents really don't answer it. Unless it is blocking (a very high bar), the fixer builds the
  recommended option, and the question is listed in `docs/assumptions/<proposal>.md` with that option
  ticked; a blocking one gets nothing built and holds back the tasks in its unit. You answer by
  ticking; agents record each answer as a decision and run `discipline assumptions settle`, which also
  closes the review question.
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
| ai | Prompts and models as code, eval facets, output validation, prompt injection and tool permissions, data sent to providers. |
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
recommendations.

## Handover files

A new or restarted session recovers its context from files in the repository, not from memory. What
every session reads is kept small on purpose.

**Resuming after a crash.** Each branch's work file holds its continuation point (the next step) and an
"In progress" line, which is written before a step that edits files and cleared when that step is
done. The plugin's hooks keep this from depending on memory alone:

- **Session start:** every new, resumed or compacted session is shown the continuation point, the
  step left in progress if the last session stopped in the middle of one, and the files changed after
  the work file was last written. So a crashed session resumes with "continue", without anyone
  knowing the prompt, and it checks a half-done step's files before going on.
- **Stop:** when code changed after the work file was last updated, the agent is asked, once, to
  bring it up to date before it stops (`DISCIPLINE_STOP_CHECK=0` turns this off).
- **The gate and `discipline work`** warn about a work file older than the branch's changes.

```mermaid
flowchart LR
    H(["session-start hook:<br/>continuation point,<br/>step in progress"]) -.-> S
    S([New session]) --> CM["CLAUDE.md<br/>always loaded<br/>(≤ 200 lines)"]
    CM --> RD[".agents/README.md"]
    RD --> ST["STATUS.md<br/>shared: roadmap, branches,<br/>open questions (≤ 150 lines)"]
    RD --> WK["work/&lt;branch&gt;.md<br/>this branch's continuation<br/>point (≤ 80 lines)"]
    RD --> US["USER.md + USER.local.md<br/>the team; you"]
    RD --> HI["HISTORY.md<br/>read the last 3 entries"]
    RD --> EN["ENVIRONMENT.md · profile.json"]
    WK -. "on demand" .-> DE["docs/decisions/<br/>one file each, read by search"]
    WK -. "on demand" .-> SP["docs/SPEC.md<br/>purpose, then by section"]
```

| File | Rule |
|---|---|
| `.agents/STATUS.md` | What everyone shares: the roadmap and the shared open questions. A snapshot, rewritten in place. |
| `.agents/work/<branch>.md` | One per branch (`discipline work`): who works on it, what it owns, its continuation point, the step in progress, and its state. `discipline work --list` shows every branch in flight. Deleted when the branch merges. |
| `.agents/USER.md`, `USER.local.md` | The team's roles and shared preferences; each person's own, not committed. |
| `.agents/HISTORY.md` | A few lines per entry, added at the end; older entries move to `docs/history.md`. |
| `docs/assumptions/` | One checklist per proposal: questions built on the recommended option, answered by ticking (`discipline assumptions`). |
| `docs/tasks/` | One file per build step of an accepted proposal (`discipline tasks new`): what it owns, what it depends on, its status; done is worked out from the review ledger. |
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
| Decisions | One file each; the index is regenerated (`discipline decisions index`), and the gate checks it. |
| Review state (ledger, history, trees) and HISTORY.md | Append-only, merged by keeping both sides (`merge=union` in `.gitattributes`, set by `discipline init`). |
| Review coverage | Keyed by content, not branch: what was reviewed on a branch stays reviewed after a clean merge; merged content that neither branch had is due again, as a diff. |
| Spec rule IDs | Two branches can both take "the next" ID; the gate fails on the duplicate, and the second branch renumbers. |
| Personal preferences | `USER.local.md`, not committed. |

The convention: review on the branch before its pull request, and let CI run the gate on every pull
request. Review questions go to the person `CLAUDE.md` names, and the standing permission to run the
loop can be given for everyone or per person.

## The gate

The gate is one command (`make check` or the stack's equivalent) and the only definition of done:
strict lint, tests with coverage thresholds and real services in containers, generated code current,
duplication, vulnerability and licence scans, and `discipline check`, pinned so that local runs and CI
agree:

```sh
uvx --from "git+https://github.com/chaordic-io/discipline@v0.6.0#subdirectory=plugins/discipline" discipline check
```

`discipline check` fails when a file belongs to no review unit (or to two), when the units disagree with
the profile, when a spec rule has no test that names it (if `specRules` is on), and when a prompt lacks
its eval set and facets (if the product calls models). Over-budget handover files are warnings.

## The `discipline` command

| Command | What it does |
|---|---|
| `discipline init [DIR] [--survey]` | Copy the templates into a repository (never overwrites) and enable the plugin; `--survey` copies nothing and lists what already exists. |
| `discipline check` | The gate checks. |
| `discipline review plan · show · checklist · diff · touched · record · mark` | The review loop's bookkeeping (the workflow calls these). |
| `discipline review requeue --lens L --reason R` | Make reviewed (unit, lens) pairs due again in full, e.g. after a checklist changed. |
| `discipline review status · open · questions · answer` | Coverage per unit and lens; open findings; questions for you. |
| `discipline review baseline --reason R` | Accept existing code without reviewing it; from then on only changes are reviewed. |
| `discipline review evidence [--since DATE]` | The review's evidence as Markdown: coverage with dates, and every finding with its scenario, fix and verifier's reasoning. |
| `discipline lenses show · apply · check` | The lenses the profile selects, and why. |
| `discipline lenses new NAME --why R` | Add a lens of the project's own: its checklist, profile entry and review-context section. |
| `discipline spec-rules` · `ai-evals` · `handover` | The individual checks, with details. |
| `discipline doc engineering · working · stack · bootstrap · upgrade` | The guides, as text. |
| `discipline work [--list]` | This branch's work file, created if missing; or every branch in flight, from git. |
| `discipline tasks new · list · plan · start · built · set` | Tasks from accepted proposals: create one; every task with its state (`--json` for a tracker); what can be built next; mark one building, then built (records the units the review loop reviews next); block, drop or re-ready one. |
| `discipline decisions new · list · confirm · search · index · check · migrate` | A new decision file (`--supersedes` to replace one); the decisions in force, filtered by kind, who decided, area or spec section; a person confirming an agent's decision; search decisions, proposals, tasks and answered questions before asking or designing; the index; convert pre-0.5 decisions to front matter. |
| `discipline assumptions [list] · add · settle` | The checklists in `docs/assumptions/`: what is open, answered, to discuss or unclear; add a question (built on, or `--blocking`); settle an answer into its decision and, when it asks for a change, a task. |

It acts on the git repository around the current directory. Inside Claude Code the plugin puts it on
the PATH; elsewhere, run it with `uvx` as above or `uv tool install` it.

## This repository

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
CHANGELOG.md                        releases and migration notes
```

Developing:

```sh
cd plugins/discipline
python3 -m unittest discover -s tests     # or: uv run --no-project python -m unittest discover -s tests
uv build
claude plugin validate . && claude plugin validate ../..
```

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
