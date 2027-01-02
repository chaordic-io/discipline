---
name: bootstrap
description: Set a repository up with the discipline working method - copy the templates, ask the product, stack and working questions, choose the review lenses from the project profile, fill in AGENTS.md, the handover folder and the review configuration, wire the gate, and record the decisions. Run once per repository, when the user asks to set it up.
disable-model-invocation: true
---
# Set up a repository

Work through these steps in order. Ask the user only in steps 2, 4, 6, 7 and 12, each time as **one
batch** of questions with concrete options and a recommendation for each (the recommended option
first), saying what each answer changes. Skip a question the repository already answers, and say what
you found instead. Decide everything else yourself, and record it.

**On an existing project, nothing the team wrote is overwritten, merged or moved without their
answer.** `discipline init` never overwrites a file; batch 0 decides what happens to what is already
there before anything is copied. Don't backfill: the spec, decisions and history start from today,
link to what exists, and grow as areas are worked on.

Background, read when a step needs it: [`reference/setup.md`](reference/setup.md) (the reviewers and
when they run, designing review units, the gate, the usage guard) and
[`reference/review-loop.md`](reference/review-loop.md) (running the review loop).

1. **Check the prerequisites.** `discipline --version` must work (the plugin puts it on the PATH;
   it needs Python 3.10+, or uv to fetch one). The repository must be a git repository. If it is
   already set up and you are a new teammate, don't bootstrap: run `discipline work` on your branch and
   create your `.agents/USER.local.md` (`discipline init` adds it, and nothing else that exists).
2. **Survey what exists:** `discipline init --survey` (copies nothing). It lists uncommitted changes,
   the size of the code, and what the repository already has that the method also covers: agent
   instructions, specs, decision records, architecture notes, status or roadmap files, a gate and CI,
   agent configuration, and the template files that would be kept because a file of that name exists.
   - **Uncommitted changes:** stop and ask whether to commit or stash them first (recommended) or to
     go on anyway, so bootstrap's files don't mix with work in progress.
   - **Anything found, or code exists:** read what was found (skim long files), then ask **batch 0**
     (below) before copying anything. Ask only the questions whose row applies, naming the files.
   - **Nothing found and no code:** a fresh setup; go on.
3. **Copy the templates:** `discipline init --dry-run`, then `discipline init`. It writes the rules
   into `AGENTS.md` (every agent tool reads it), a `CLAUDE.md` that imports it (`@AGENTS.md`) with what
   only Claude Code needs, the configs `.discipline/project.yaml` and `.discipline/units.yaml`, and
   `.agents/` and `docs/`; in a repository already set up before 0.9 (the configs and records in
   `.claude/review/`, the rules in `CLAUDE.md`) it keeps that layout and moves nothing. On that layout,
   read the steps below with the old places: `AGENTS.md` is `CLAUDE.md`, and `.discipline/project.yaml`
   and `.discipline/units.yaml` are `.claude/review/project.yaml` and `.claude/review/units.yaml` (or
   their `.json` files); create neither new place (moving is `discipline migrate`'s job, through
   /discipline:upgrade). Existing files
   are kept and listed as "kept"; deal with each as batch 0 decided, never by merging on your own; a kept
   `CLAUDE.md` without the import is named, with the line to add. A merge the
   user chose is shown as a diff before it is written. It also enables the plugin for the repository
   in `.claude/settings.json` (adding keys, never changing existing ones), so everyone who opens it
   gets the same reviewers and workflow, writes the pipeline files `.discipline/pipelines/build.yaml`
   and `review.yaml` (what the CLI's runner executes, filled from `.discipline/project.yaml`; an
   existing one is kept; they are committed), and adds the `.gitignore` lines that keep the review
   loop's scratch files and the runner's `.discipline/runs/` and `.discipline/worktrees/` out of git.
4. **Ask the product questions** (batch 1 below). If code exists, look at it first and propose the
   answers it implies, for the user to confirm or correct.
5. **Choose the reviewers:** write the answers into `.agents/profile.yaml` and run
   `discipline lenses apply`. Show the user its output (each lens, on or off, and why) and change the
   profile until they agree.
6. **Ask the stack questions** (batch 2). Use /discipline:stack: its criteria S1–S7, shapes and
   capability checklist shape the recommendations.
7. **Ask the working questions** (batch 3).
8. **Fill in the texts:** every file `discipline init` listed as still to adapt.
   - `docs/SPEC.md` section 0 "Purpose": the problem, the users, the success measures and the
     non-goals from batch 1, in the user's terms. On an existing project, as batch 0 decided: link
     the existing specs, requirements and architecture notes from the sections they cover, and write
     rules into the spec only as areas are worked on (a change starts by writing down the rules it
     touches), never as a backfill.
   - `AGENTS.md`: the product, the layout, the commands, the domain rules. Delete the rules that don't
     apply (the translation rule when localisation is off, the national-rules rule for one market,
     the AI rule when the product calls no models). If the project had its own `CLAUDE.md` or `AGENTS.md`, do what
     batch 0 decided; its text stays the team's own.
   - Decision records kept elsewhere: their folders in `.agents/profile.yaml` `decisionsElsewhere`,
     then `discipline decisions index`.
   - `.agents/USER.md`: the user and their preferences, in their words.
   - `.agents/ENVIRONMENT.md`: what you know about the machine.
   - `.agents/WORKING.md`: the git policy from batch 3.
9. **The review context:** fill the sections of `.agents/review-context.md` for the lenses that are on
   (layering, isolation model, test commands, expected sizes, package ecosystems, contracts,
   languages, AI features) and delete the sections of the lenses that are off. The checklists
   themselves are generic and live in the plugin.
10. **Review units:** replace the example units in `.discipline/units.yaml` (see "Designing units"
   in `reference/setup.md`). On existing code, follow its existing structure. Where the product has
   billing, user data, security, logging in or credentials, suggest marking those units `human: true`
   (a person approves every commit of a task that changes them) and let the user choose.
11. **The workflow's settings:** fill `.discipline/project.yaml`: the gate, the affected gate (batch
    2, or empty), the fixer's gate, how to find affected tests, files to check by diff, and the
    `delivery:` block from batch 3's question 1c, only as the user answered it. The stack
    examples show a complete one. The pipeline copies `discipline init` wrote keep the `build` values
    they were written with: when this step changes `build.maxTasks`, `build.batch` or
    `build.concurrency`, delete the untouched `.discipline/pipelines/build.yaml` and run `discipline
    pipelines init` again (`discipline check` warns while a copy and the settings differ).
12. **The gate:** create the gate command for the stack ("The gate" in `reference/setup.md`), or on an
    existing project add to the gate it has (batch 0), and make it run `discipline check`, pinned to the
    plugin's version so local runs and CI agree:
    `uvx --from "git+https://github.com/chaordic-io/discipline@v<version>#subdirectory=plugins/discipline" discipline check`,
    where `<version>` is what `discipline --version` prints. Run the gate. On existing code, any check
    that fails because of code that was already there is not fixed as part of setup: list those checks
    with their counts and ask, as one batch, whether to ratchet each (recommended), fix it as planned
    work, or leave it out ("Existing code" under "The gate" in `reference/setup.md`). Then run the gate
    until it passes, and make CI run the same gate command on every push and pull request (the CI
    system from batch 2), so the gate holds whether or not an agent ran it.
13. **Optional usage guard:** `discipline init --statusline`, then the settings change in "The usage
    guard" (`reference/setup.md`).
14. **Record:** a first decision (`discipline decisions new "Working method set up with discipline <version>"
    --kind technical --by together --people <who answered>`) with the profile, the lenses that are on and off and why, and the stack part by part with the
    selection criteria it rests on (S1–S7), the alternatives turned down, and any engineering
    principle (E1–E10) the stack makes hard; on an existing project also the batch 0 answers and any
    ratchet with its figures; then the roadmap and the team in `.agents/STATUS.md`,
    and the continuation point in this branch's work file (`discipline work`).
15. **First review:** on existing code, as batch 0 decided: `discipline review baseline --reason "<the
    answer>"` for the units not to be reviewed now, then `/discipline:review-loop` on the units chosen
    for review, if any. On a new project, run `/discipline:review-loop`. Either way with the user's
    go-ahead, which batch 3 may have given as a standing permission; then the gate. Tell the user which files are new, for them to commit unless
    batch 3 said agents may.

## Bootstrap questions

### Batch 0: what exists (only on an existing project; before anything is copied)

Ask only the rows that apply, naming the files `discipline init --survey` found.

| # | Question | Options (recommended first) |
|---|---|---|
| 1 | Agent instructions exist (`CLAUDE.md`, `AGENTS.md`, `.cursorrules`, …). How should the method's rules join them? | **Add, don't touch:** the method's rules go into `AGENTS.md`, which other agent tools read themselves and Claude Code reads through the `@AGENTS.md` line of `CLAUDE.md`; your `CLAUDE.md` stays word for word with that line added at its top; an `AGENTS.md` of your own stays word for word and the rules are added below it as their own section, "Working method (discipline)"; other agents' files stay and `CLAUDE.md` imports them (`@GEMINI.md`) instead of copying them. **Merge** into one text, shown as a diff before it is written. **You merge:** the template is written as `AGENTS.discipline.md` and you combine them yourselves. |
| 2 | Specs, requirements or architecture notes exist. How do they relate to `docs/SPEC.md`? | **Link:** `docs/SPEC.md` gets section 0 "Purpose" and links to your documents from the sections they cover; rules are written into it as areas are worked on. **Move** your spec into `docs/SPEC.md` (one `git mv`, history kept), then add section 0. |
| 3 | Decision records exist (an ADR folder, a decision log). | **Keep them where they are:** listed in the profile's `decisionsElsewhere`, linked from the index and searched by `discipline decisions search`; new decisions go in `docs/decisions/`. **Migrate** them into `docs/decisions/` (renamed by their date, `git mv`, with front matter added: kind, who decided, area; `discipline decisions migrate` converts entries in discipline's older bullet format). If `docs/decisions/` itself holds files named differently, one of these is needed: the gate fails on them. |
| 4 | Status, roadmap, to-do or history notes exist. | **Link:** they stay; `.agents/STATUS.md` links to the roadmap and `.agents/HISTORY.md` starts today (a `CHANGELOG.md` stays the release log). **Fold** the open items into `.agents/STATUS.md` and retire the old file. |
| 5 | The existing code has never been reviewed by the loop (about <files> files, <lines> lines in <units> units, so a full review is about <units × lenses> reviewer calls plus verification and fixes). How should it start? | **Baseline:** accept today's code as it is (`discipline review baseline`); from now on every change is reviewed, as a diff. **Riskiest first:** a full review of the units that handle security, money or tenant data, then baseline the rest. **Full audit:** review everything, a few units per run; expect many findings and questions about behaviour nobody wrote down. |
| 6 | A gate or CI exists (`Makefile`, CI workflows, …). | **Extend it:** `discipline check` becomes one more step of your existing gate, and `project.yaml`'s `gate` is your command. **A new gate** command next to it. (Checks that today's code fails are asked about in step 12, once the gate has run.) |

### Batch 1: the product (decides the reviewers)

| # | Question | Goes into | Recommendation |
|---|---|---|---|
| 1 | What is the product, and who is it for? What problem does it solve, how will you know it works (two to four success measures), and what is it deliberately not (non-goals)? | `profile.product`, `AGENTS.md`, `docs/SPEC.md` section 0 "Purpose" | (free text; propose success measures and non-goals from the description for the user to confirm) |
| 2 | What kind of product is it? Several may apply: `web-app`, `mobile-app`, `desktop-app`, `internal-tool`, `static-site`, `public-api`, `backend-service`, `library`, `cli`, `data-pipeline`. | `profile.kinds` | From the description and the code. |
| 3 | Which languages do its users read, at launch and within the next year? | `profile.languages` | One language unless a market needs another at launch. Adding one later is a profile change and one command. |
| 4 | Which interfaces does a separately built or released part depend on? Several may apply: `frontend-backend`, `mobile-backend`, `public-api`, `service-to-service`, `published-library`, or none. | `profile.interfaces` | From the kinds: a web app with its own API → `frontend-backend`; a mobile app → `mobile-backend`; an API for third parties → `public-api`; several services → `service-to-service`; a published package → `published-library`; a static site or a CLI → none. |
| 5 | How much does performance matter? `critical` (budgets are part of the product), `normal` (must stay fast at expected sizes), `minor` (small data, few users). | `profile.performance` | `normal` for apps, services and pipelines; `minor` for static sites, CLIs and small internal tools. |
| 6 | What sensitive data does it hold? Personal data, payments, health data, several tenants' data, or none. | `profile.data`, the security section of the review context, `AGENTS.md` domain rules | (from the description) |
| 7 | Does the spec carry business rules worth pinning to tests by ID (calculations, permissions, lifecycles, legal rules)? If so, which files are tests? | `profile.specRules` | Yes for apps with business rules: a mapping whose `tests:` lists the test file globs. No (`null`) for content sites, CLIs and thin wrappers. |
| 8 | Does the product call AI models, and how? Any of `rag` (answers from retrieved documents), `assistive` (suggests or drafts; a person decides), `agentic` (acts through tools in several steps), or none. | `profile.ai` | From the description. An agent that searches documents is `rag` and `agentic`. |
| 9 | Should any reviewer be on or off against the rules above, and why? Does the project need a review lens of its own (a regulation, a house standard, a domain risk none of the lenses above covers)? | `profile.overrides`; `discipline lenses new <name> --why <reason>` for a lens of its own | No overrides and no lenses of its own. |

### Batch 2: the stack (decides the gate and the tools)

| # | Question | Goes into | Recommendation |
|---|---|---|---|
| 1 | Is there code already? If so, the stack is what is there: confirm it, and ask only about the gaps. | `AGENTS.md` layout | (from the repository) |
| 2 | Which languages, frameworks and data stores, part by part? | `AGENTS.md`, the gate, `project.yaml`, `docs/decisions/` | Apply /discipline:stack: the shape for the profile's kinds, then one or two options per part, each with the criteria it rests on and checked against the capability checklist. What the team knows well comes first unless a criterion rules it out (S1). |
| 3 | Which data stores and external services (database, queue, mail, object storage, third-party APIs)? | real-service tests, `ENVIRONMENT.md` | Each one runs as a container in tests (testcontainers or the stack's equivalent), never mocked (E5). |
| 4 | Only if contracts are on: how is each contract written (OpenAPI, protobuf, GraphQL, JSON Schema, a library's exports), which way does generation go, and which consumers stay on old versions? | the contracts section of the review context, `units.yaml` context, the gate | Generate the contract from the code and the clients from the contract, and commit both; a breaking-change check against the main branch in the gate (E2). |
| 5 | Which package ecosystems, which CI system, and how is it shipped (container images, app stores, a package registry, static hosting)? | the supply-chain section of the review context, the dependencies unit, the gate | Lockfiles committed; CI installs from them; CI actions and base images pinned by digest (E6). |
| 6 | Where are tool versions pinned, and what is the gate command called? | `ENVIRONMENT.md`, `AGENTS.md`, `project.yaml` (`gate`) | One version file for every tool (e.g. `mise.toml`), used by CI too; `make check`. |
| 7 | Can the gate run only the checks a change affects, and what is that command? Builders and fixers run it while building (`discipline gate --affected`); the full gate still runs before every commit. | `project.yaml` (`affectedGate`) | The stack's own tool, given the changed files as `{files}` or on standard input (the capability checklist in /discipline:stack has examples); none when the stack has no such tool or the full gate is already fast: leave it empty. |
| 7b | Only when the product has something to run (`web-app`, `backend-service`, `public-api`, `internal-tool`, `mobile-app`, `desktop-app`; not a library, a static site or a pipeline with nothing to start): is there a command that starts the product and checks it from outside? `discipline tasks built --strict` and `discipline build commit` run it after the gate, and the commit's `Verified:` line names it. | `project.yaml` (`smoke`: the command, or a mapping with `command:` and `timeout: <seconds>`, 300 s by default) | A short check of the running product (/discipline:stack lists examples: an HTTP health check after start-up, a browser script, a run of the CLI); lint and tests stay the gate. Leave it empty when nothing runs, or until there is something worth starting. |
| 8 | Where do traces, metrics, logs and client error reports go, and who looks at them? | `ENVIRONMENT.md` "Deployment", `AGENTS.md` | OpenTelemetry from every server process and job to one backend the team already runs or can host where the data may live; client errors through the product's own endpoint (E9). |
| 9 | Only if `ai` lists a mode: which models and providers, under which data terms (retention, training, processing location), where prompts and eval sets live, which eval runner, and which thresholds block a change? | `profile.aiEvals`, the ai section of the review context, `docs/decisions/`, `AGENTS.md` | Prompts in `prompts/`, one file each; eval sets in `evals/<prompt>/` with the facets of the mode (E10); models pinned to exact versions behind one client interface; a provider whose terms fit the profile's `data`. |

### Batch 3: how we work

| # | Question | Goes into | Recommendation |
|---|---|---|---|
| 1 | Who commits and pushes? **The user commits** (agents leave work uncommitted); **agents commit as the user** (the configured git identity, no `Co-Authored-By` trailer) **and the user pushes**; or **agents commit and push**. With **agents commit and push**, ask next: may agents push the default branch? | `.agents/WORKING.md` "Git" (the chosen policy, dated, under the fixed rule that nothing is committed unless the gate passes, and with agents pushing, whether they may push the default branch), `.agents/USER.md`, `.discipline/project.yaml` `commits.by` (agent when agents commit) and `commits.push` (agent only when agents commit and push; user otherwise; `commits.pushDefault: true` only when the user answered yes to the follow-up): `discipline check` fails when they disagree with the policy in "Git" | Agents commit as the user, the user pushes: every gated change is saved as it is made, and nothing leaves the machine without the user. The user commits, if they review every diff before it is saved. Follow-up: no, agents don't push the default branch (`pushDefault` left out); say that then `discipline build push` refuses on the default branch, so the build loop stops after its first commit there and its pushes only work on another branch. |
| 1b | Commit per task or per proposal? Per proposal means a branch per proposal, a commit per task on it, squash-merged. It can change later (a dated entry). | `.agents/WORKING.md` "Git", `.discipline/project.yaml` `commits` (`granularity`, `since`, and `by`: agent when agents commit) | Per task, on the working branch, while most proposals are a few tasks; per proposal when proposals run long and the history should show one commit each. |
| 1c | Does every commit on the target reach users? First run `discipline delivery detect` (the target is `delivery.target`, else the branch checked out; `--target BRANCH` names another) and show what it found, each with its file and line: "deploys on every push to <target>", "releases on tags", or "can't tell". Ask the question in these words ("Does every commit on <target> reach users?") only when it says "can't tell"; otherwise show the `delivery:` block it gives and ask the user to confirm or correct it. | `.discipline/project.yaml` `delivery:`, written only with the user's answer: every commit ships: `unit: proposal`, `via: pr`; tags ship (or releases by hand): `unit: run`, `via: merge`; no answer: `unit: proposal`, `via: pr`, with a YAML comment above the block saying why (no answer to the question, so the safe side: unfinished work never reaches the target). Set `commits.granularity` to match (`proposal` with `unit: proposal`, `task` with `unit: run`): `discipline check` warns when they disagree. `.agents/WORKING.md` "Git" (the answer, dated) | What detection found, confirmed. `via: pr` pushes the run's branch, so it needs `commits.push: agent` (question 1) and a git remote: when either is missing, say so (`discipline check` refuses `via: pr` with no remote, and a run without `commits.push: agent` stops before building) and let the user choose between agents pushing and `unit: proposal`, `via: merge` (a proposal's work lands on the target only when its last task is done, nothing pushed). |
| 2 | Which standing preferences should agents follow here (pace, tests, autonomy, status updates, tools, language of the docs)? | `.agents/USER.md` (the team's), `.agents/USER.local.md` (one person's) | Only what the user says, in their words, with the date; propose nothing as a default. The template's comment lists the kinds worth asking about. |
| 3 | May agents run the review loop on their own, at the end of each phase or sizeable feature, without asking each time? And the build loop on accepted proposals (`/discipline:build-loop`, up to `build.maxTasks` tasks a run)? For everyone, or per person (each grants it in their own `.agents/USER.local.md`)? Any limits (units per run; a usage stop if capacity must be kept for other work)? | `AGENTS.md` "Review loop" and "Build loop" (each standing permission, with the date and any limits) | Review loop: yes, for everyone, with the default 8 units per run and no usage stop: the loop is incremental, so runs are cheap when little changed. Build loop: yes on accepted proposals, up to `build.maxTasks` (8) tasks per run, since accepting a proposal already approves its build. Per person when people pay for their own usage. |
| 4 | Who works in this repository, and who answers review questions and product decisions? | `.agents/USER.md` (people and roles), `AGENTS.md` "Review loop", `.agents/STATUS.md` | One named product owner answers product questions; with several areas, the owner of each area. Each person keeps their own preferences in `.agents/USER.local.md`, which is not committed. |

## When the product changes

A second language, a mobile client, a public API, a first AI feature: edit `.agents/profile.yaml`, run
`discipline lenses apply`, add the newly enabled lens to the units where it applies, fill its section
of `.agents/review-context.md`, and add a decision in `docs/decisions/`. Until then the gate fails, which
is the point. The same goes for a lens of the project's own: `discipline lenses new`, then fill in its
checklist and context section, `discipline lenses apply`, and add it to the units where it applies.

Project overlay: if `.agents/overlays/bootstrap.md` exists, read it and apply it on top of this guide; it only adds, and where it contradicts the fixed rules (the gate, tests for everything, the bar for blocking questions), the fixed rules win.
