---
title: Copilot and Pi as runners - harness-independence phase 4
status: accepted             # proposal | accepted | building | built | dropped
date: 2027-01-01
accepted-by: [Wille Faler]   # who accepted it (names or roles); set by `discipline proposals accept`
accepted: 2027-01-01         # the date it was accepted
area: [build, review]
decisions: []                # the docs/decisions/ files this proposal led to
---

> Points marked *(convention)* are settled here without asking. The
> questions in §Q are the user's call. Statements about laws, standards or third-party behaviour cite a
> source; those marked **(verify)** must be checked against the primary source before the step that
> implements them. The spec and `docs/decisions/` are updated in the build steps, not here.

## Request

Wille Faler, 2027-01-01: "Why don't we reduce phase 4 to copilot and pi (we have copilot license, pi is
independent of AI provider). Codex and Antigravity can be phase 9, and I think after phase 8, we can cut
0.9.0" (decision 2027-01-01-phase-4-is-copilot-and-pi-codex-and-antigravity-move-to-phas), then "write
the phase 4 proposal for Copilot and Pi". Phase 4 of docs/proposals/harness-independence.md §7: the
adapters, roles mapped to them, cost and billing per step. The direction (discipline orchestrates agent
CLIs and builds no harness) is decision 2026-12-28-discipline-orchestrates-any-agent-cli-and-builds-no-harness.

## Summary

- **Two runners for `discipline run`:** `copilot` (GitHub Copilot CLI, `copilot -p`) and `pi` (the Pi
  coding agent, `pi --mode json`), beside `claude-code`. Any role can be mapped to either in
  `runners:` (`runners.roles.<role>.runner`), or every role at once (`runners.default.runner`).
- **The runner checks the answer when the harness can't:** neither CLI enforces a JSON schema, so the
  runner validates the answer itself and nudges in the same session with the parse error, as it
  already does for prose. "Schema enforcement" becomes a capability the *runner* provides for any
  harness that can resume a session (§3.1, §Q 1).
- **Role instructions without agent types:** the Claude Code adapter gives each role its plugin agent
  (`discipline:builder`, `discipline:review-reader`). Copilot and Pi get the same instructions from the
  agent files, as Pi's appended system prompt and at the head of Copilot's prompt (§3.2).
- **Read-only roles:** Copilot limits reviewers' tools to reading plus an allowlist of read-only shell
  commands, a real read-only mode. Pi has no permission system at all; its reviewers keep the shell and
  the runner's existing check (`review touched`, the pinned worktree) catches a change (§3.4, §Q 2).
- **Cost and billing:** Pi reports tokens and cost per message; Copilot's JSON output is undocumented
  and is read in step 1. Unknown stays unknown, never estimated (SPEC §6.9).
- **Pi's provider** is the project's choice (`runners.pi.provider`, `model`); for the live runs the
  recommendation is Pi on your Copilot licence, so one subscription covers both (§Q 3).
- **Verification:** recorded outputs as fixtures, `discipline run doctor` probes, a live run per
  runner, and phase 3's 60 review cases run once with each runner's reviewers, beside Claude Code's
  (§5, §Q 4).
- **darkbench's build half too** (§Q-a 4): the pilot's build tasks with every role on `copilot`, then
  on `pi`, compared with the Claude Code runner arm; darkbench's part is a proposal of its own.
- **Effort:** about 22 h in seven steps here, plus darkbench's part; built after phase 3's pilot; step 1
  is a short spike that needs your logins.

## Assumptions

- That phase 4 needs no proof of equivalence like phase 3's: the runner and its checks are already
  benchmarked there; here the question is whether each harness can carry each role, which the doctor
  probes, the live runs and the review cases show (§Q 4).
- That the person's own harness configuration is used (Copilot's `~/.copilot`, Pi's `~/.pi/agent`),
  as Claude Code's is, except what lets an agent publish (§3.5).
- That 0.9.0 ships these two runners as **experimental** in the README until the review cases and a few
  real runs say otherwise *(convention; claims match the code)*.

## Purpose fit

SPEC §0: teams let agents work unattended for long stretches with a dependable method. Tying the method
to one harness ties those teams to one vendor's pricing, limits and outages; the maintainer's trigger
(2026-12-28) was that work must also run with Copilot. Pi adds provider independence: one harness over
Anthropic, OpenAI, Google, GitHub Copilot or local models. Nothing here touches a non-goal; discipline
still implements no harness and calls no model API (SPEC §6.8).

## 1. Current state

- **The runner layer** (`plugins/discipline/src/discipline/runners.py`): the contract
  `Runner.run(role, prompt, schema, cwd, model, limits)`, `Capabilities(schema, read_only, resume,
  tokens, cost)`, one `classify` for every ending, nudges in the same session, liveness by output and
  CPU time, `RUNNERS` by name. `needs()` (runners.py:312) asks **schema enforcement by the harness**
  of every role and read-only tools of `READ_ONLY_ROLES` (reviewer, skeptic, second verifier, delta
  reviewer); `plan` refuses a mapping that lacks one before any node starts.
- **One adapter:** `runner_claude.py`, `claude -p --output-format json --json-schema … --agent …
  --plugin-dir … --dangerously-skip-permissions`, read-only roles as `discipline:review-reader` with the
  editing tools disallowed; billing from the environment; cost `total_cost_usd`.
- **The mapping** (`runners:` in `.claude/review/project.yaml`, SPEC §6.9): `default`, `roles.<role>`,
  `<runner>.billing`; `discipline check` refuses an unknown runner.
- **Doctor:** `discipline run doctor` probes each mapped runner headless in a throwaway worktree.
- **The guard hook** (`hooks/`) only runs inside Claude Code; the runner's own checks (pinned worktree,
  `review touched`, `tasks built --strict`) hold for any harness.
- **Neither CLI is installed here**; Node 26 is (both need Node 22+).

## 2. Requirements and sources

Read 2027-01-01 from the vendors' documentation; each **(verify)** is checked in step 1 against the
installed version, and the result written here.

- **GitHub Copilot CLI** (`npm install -g @github/copilot`, Node 22+;
  https://docs.github.com/en/copilot/how-tos/copilot-cli/set-up-copilot-cli/install-copilot-cli):
  - `copilot -p PROMPT`, `-s` for the answer alone, `--output-format json` for JSONL; the JSONL fields
    (the final answer, tokens, cost, session id) are **not documented** **(verify)**
    (https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-programmatic-reference).
  - Permissions: `--allow-all` (`--yolo`), `--allow-tool`/`--deny-tool` with `shell(git:*)`, `write`,
    `read`, `url(…)`, an MCP server's name; `--deny-tool` wins; `--available-tools`/`--excluded-tools`
    limit what the model sees; without permission "requests that need approval are denied"; no read-only
    mode as such (https://docs.github.com/en/copilot/concepts/agents/about-copilot-cli). `--no-ask-user`
    stops it pausing for input.
  - `--model` (or `COPILOT_MODEL`); no effort flag found, only an `effortLevel` setting **(verify)**.
  - Sessions: `--resume=SESSION-ID`, `--continue`, `--session-id`; whether they work with `-p` is not
    documented **(verify)**.
  - Login: `COPILOT_GITHUB_TOKEN`, `GH_TOKEN`, `GITHUB_TOKEN` (a fine-grained PAT with "Copilot
    Requests"), else the stored `copilot login`, else `gh auth token`
    (https://docs.github.com/en/copilot/how-tos/copilot-cli/set-up-copilot-cli/authenticate-copilot-cli).
  - Billing: AI credits by tokens, 1 credit = $0.01, per-model prices
    (https://docs.github.com/en/copilot/reference/copilot-billing/models-and-pricing) **(verify)** what
    a licence includes and whether usage appears in the output.
  - Reads `AGENTS.md`, `.github/copilot-instructions.md`, `.github/instructions/`; custom agents in
    `.github/agents`; the GitHub MCP server is configured by default. `--no-auto-update` pins the
    installed version.
- **Pi** (`@earendil-works/pi-coding-agent`, MIT, Node 22.19+; https://github.com/earendil-works/pi,
  formerly badlogic/pi-mono):
  - `pi --mode json` writes JSONL: a session header (its `id`), `message_end` as "the authoritative final
    message", `message_update.usage` with `input`, `output`, `cacheRead`, `cacheWrite` and
    `cost.total`, `tool_execution_end` with `isError`, `agent_settled` with `aborted`
    (packages/coding-agent/docs/json.md) **(verify)** whether the last usage is the whole run's.
  - No permission system: "Pi does not include a built-in permission system"; `--tools` chooses the
    tools (`read`, `bash`, `edit`, `write`, `grep`, `find`, `ls`), `--no-tools`, `--exclude-tools`.
  - `--provider`, `--model provider/id[:thinking]`, `--thinking off…max`; providers by key
    (`ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `GEMINI_API_KEY`, `COPILOT_GITHUB_TOKEN`,
    `OPENROUTER_API_KEY`, …) or OAuth (`pi auth login <provider>`), stored in `~/.pi/agent/auth.json`
    (docs/providers.md); subscription logins for Claude, ChatGPT and Copilot are in docs/subscriptions.md
    **(verify)**, and each provider's terms on a third-party harness using a subscription **(verify)**.
  - Sessions: `--session-id <id>` uses or creates one, `--session <id>`, `--continue`, `--no-session`
    (docs/sessions.md); resuming with `-p`/`--mode json` **(verify)**.
  - Context: reads `AGENTS.md` and `CLAUDE.md` up the tree; `--append-system-prompt <text|path>`;
    `--no-context-files`, `--no-skills`, `--no-extensions`, `--no-mcp`.
  - Exit codes on failure are not documented; errors show as `auto_retry_end.finalError` or
    `agent_settled.aborted` **(verify)**.
- **No structured output** in either CLI (no `--json-schema`).

## 3. Design

### 3.1 The runner checks the schema (runners.py)

- `Capabilities.schema` keeps meaning "the harness enforces it"; `needs()` asks, for every role, that
  the answer can be **checked**: by the harness (`schema`), or by the runner when the harness can
  resume a session (`resume`), since the check is then `validate` plus a nudge with the error. A runner
  with neither is refused at plan time, as now.
- For a runner without `schema`, the adapter puts the schema in the prompt (one short block: "Answer with
  one JSON object matching this schema, last in your reply") and reads the last JSON object in the
  answer *(convention)*. `classify` and the nudges are unchanged: an answer the schema refuses is
  nudged with the error, then a flake.
- The nudge and flake counts per runner already go into the evidence, so the retro shows how often a
  harness needs the nudge.

### 3.2 Role instructions

- The Claude Code adapter's roles run as plugin agents. For the others, `runners.role_instructions(role)`
  reads the same agent file (`agents/builder.md`, `agents/review-reader.md`, … without its front
  matter) *(convention)*.
- Pi: `--append-system-prompt <file>` with those instructions. Copilot has no system-prompt flag: the
  instructions go at the head of the prompt, under a heading *(convention)*; a custom agent in a
  temporary `COPILOT_HOME` is the fallback if step 1 shows the head of the prompt is not enough.
- The project's `CLAUDE.md`: Pi reads it itself. Copilot reads `AGENTS.md` and its own files, not
  `CLAUDE.md`, so until phase 6 makes `AGENTS.md` the method's home, the Copilot adapter includes
  `CLAUDE.md` after the role instructions when the project has no `AGENTS.md` *(convention; nothing
  written into the user's repository)*.

### 3.3 The Copilot adapter (`runner_copilot.py`, runner `copilot`)

- `copilot -p <prompt file's text on stdin or -p> --output-format json --no-ask-user --no-auto-update
  [--model M] [--resume=<session>]` in the node's directory *(convention; stdin if step 1 shows it
  works, as for Claude Code)*.
- **Writing roles:** `--allow-all` (full permissions, as in phase 2: discipline is not sandbox aware,
  decision 2026-12-31-runs-get-their-own-worktrees-in-phase-2-and-the-runner-needs), with
  `--deny-tool=github` so an agent can't use the GitHub MCP server to open issues or pull requests or
  push **(verify the server's tool name)**; pushing stays with `commits.push`.
- **Read-only roles:** `--available-tools` limited to reading and `--allow-tool` for an allowlist of
  read-only shell commands: `shell(git diff:*)`, `shell(git log:*)`, `shell(git show:*)`,
  `shell(git status:*)`, `shell(discipline review:*)`, `shell(discipline decisions:*)`, `shell(grep:*)`,
  `shell(rg:*)`, `shell(ls:*)`, `shell(cat:*)` *(convention; the list in one constant, pinned by a test
  against what the reviewers' prompts ask them to run)*. Capability `read_only: True`.
- **Output:** the final answer, tokens, cost, session id and any denial from the JSONL (fields fixed in
  step 1); a denial ends as `permission-denied` with its tool named, as for Claude Code.
- **Billing:** `subscription` when the login is a Copilot licence (a stored login, or a token from the
  environment), `api` for BYOK (`COPILOT_PROVIDER_*`); else the `runners.copilot.billing` setting, else
  `unknown`. Cost: the credits the output reports × $0.01 if it reports them, else unknown.
- **Effort:** a role's `effort` is passed only if step 1 finds a flag; otherwise a mapping with an effort
  on `copilot` gets a `discipline check` warning, never a silent drop.

### 3.4 The Pi adapter (`runner_pi.py`, runner `pi`)

- `pi --mode json --session-id <new id> [--provider P] [--model M] [--thinking E]
  --append-system-prompt <role file> <prompt>`, nudges with `--session <id>` *(convention)*.
- **Writing roles:** the default tools (`read`, `bash`, `edit`, `write`, plus `grep`, `find`, `ls`).
  Pi asks nothing, so there are no permission denials to read.
- **Read-only roles:** `--tools read,grep,find,ls,bash`: no `edit` or `write`, but the shell, because the
  reviewers run `git diff` and `discipline review` and Pi can't allow a shell command by name. Capability
  `read_only: "checked"`: the tools can't edit, the shell could, and the runner's checks after the node
  (the pinned worktree, `review touched`) fail it if anything changed (§Q 2).
- **Output:** the answer is the last `message_end` of the assistant; tokens and cost from the last
  `usage` of each assistant message, summed; `model` from the message; `agent_settled.aborted` or
  `auto_retry_end.finalError` is an `error`.
- **Billing:** from the provider: `api` for an API key (`*_API_KEY`, `--api-key`), `subscription` for
  an OAuth login that is a subscription (Copilot, Claude, ChatGPT) **(verify how Pi tells them apart)**,
  else the setting, else `unknown`. Cost is Pi's `cost.total`: the provider's list price, as for Claude
  Code.
- **Settings:** `runners.pi.provider` and `runners.pi.model` (a role's `model` overrides), `billing`.

### 3.5 The person's configuration

Both adapters run with the person's own harness configuration and login, as the Claude Code adapter
does *(convention)*. What could publish is denied (Copilot's GitHub MCP server, §3.3); the rest
(extensions, MCP servers, skills) is theirs. The pinned version comes from `--no-auto-update` (Copilot)
and the installed package (Pi); `doctor` prints each harness's version, and every step line records it.

### 3.6 Doctor, docs and settings

- `run doctor` gains the two runners: version, login (`pi auth check --json`, `copilot` with a probe
  prompt), a schema answer, a read-only probe (an edit refused or caught), a nudge (resume works).
- SPEC §6.9 (the adapters), the README's harness section (experimental), `CHANGELOG.md` (0.9.0), the
  template project.yaml's `runners:` comment with an example mapping.

## 4. Options considered

- **Wait for the harnesses to add structured output:** the roles need a checked answer now; the runner's
  validate-and-nudge already exists for prose, so extending it costs little.
- **Pi's read-only roles with no shell** (`--tools read,grep,find,ls`): truly read-only, but the reviewers'
  prompts tell them to run `git diff` and `discipline review …`; inlining those into every prompt
  changes the prompts for every harness (E10) and makes them large. Kept as §Q 2's second option.
- **An extension or wrapper that adds permissions to Pi:** builds harness features, which discipline
  doesn't (SPEC §6.8).
- **Copilot through Pi only** (Pi with the Copilot provider): one adapter instead of two, but then
  Copilot's own agent, tools and instructions are never used, and the maintainer asked for Copilot.
- **ACP (Copilot's agent client protocol server) or Pi's RPC mode:** a long-lived process per node would
  allow richer control, but every adapter so far is one process per attempt; the print/JSON modes are
  enough for the contract *(revisit if step 1 shows `-p` can't resume)*.
- **Codex and Antigravity:** phase 9 (decision 2027-01-01).

## 5. Tests and verification

- **Fixtures recorded from the real CLIs in step 1** (an answer, a prose question, an invalid answer
  and its nudge, a denial for Copilot, an error, a resume): the adapters' parsers are tested against
  them, and the command lines against fake executables, as `test_runner_claude.py` does. Parsers get
  tests over tricky inputs (partial lines, a missing `message_end`, usage in several messages).
- **The schema check** (§3.1): property tests that any answer `validate` accepts is read back the same,
  and that an answer with text around the JSON still parses.
- **Mapping and refusals:** `plan` and `discipline check` with each runner for each role (the
  capability table pinned by a test).
- **Live, with your logins** (started by an agent under the standing build permission, on your
  subscription, costs at list price):
  1. `discipline run doctor` with both runners;
  2. one small task of this repository built end to end with every role on `copilot`, and again on
     `pi`;
  3. phase 3's 60 seeded review cases (`bench/`), one attempt with each runner's reviewers, reported
     beside Claude Code's with `bench report` (no margin; §Q 4);
  4. darkbench's build half (§Q-a 4): its `discipline-run` configuration with every role mapped to
     `copilot`, and again to `pi` (on the Copilot provider), on the pilot's instances, compared with the
     Claude Code runner arm by `report --compare` (no margin). darkbench's part (the harnesses and their
     logins in the run image, the runner mapping in the configuration) is a proposal of darkbench's own,
     written in step 7 and built by its own loop, as phase 3's was.

## 6. Build steps

| # | Step | Estimate |
|---|---|---|
| 1 | Spike: install both CLIs at pinned versions, log in (yours), record the fixtures, settle every (verify) above into §2 and the spec | 3 h |
| 2 | The runner checks the schema (§3.1): `needs`, the prompt block, reading the last JSON object; role instructions (§3.2) | 3 h |
| 3 | The Copilot adapter (§3.3) with its tests | 4 h |
| 4 | The Pi adapter (§3.4) with its tests | 4 h |
| 5 | Doctor, settings, `discipline check`, SPEC §6.9, README (experimental), CHANGELOG, template (§3.6) | 3 h |
| 6 | The live runs and the review cases (§5), their results in this proposal's Built section | 3 h + runs |
| 7 | darkbench's build half (§5 item 4, §Q-a 4): write darkbench's proposal (the Copilot and Pi CLIs and their logins in its run image, the runner mapping in a `discipline-run` configuration); once it is built there, the runs and `report --compare`, their results in the Built section | 2 h + darkbench's build + runs |

## Q. Questions for the user

1. **Harnesses with no structured output.** Options: (a) the runner checks the answer against the
   schema and nudges in the same session, for any harness that can resume a session *(recommended: the
   mechanism exists for prose already; counted per runner, so a harness that needs many nudges shows in
   the retro)*; (b) only roles without a schema may run on such harnesses (none today, so Copilot and
   Pi couldn't run any role).
2. **Pi's read-only roles** (Pi has no permission system). Options: (a) edit and write tools removed,
   the shell kept, and the runner's after-node checks fail a reviewer that changed anything
   *(recommended: the checks already run for every read-only node; the reviewers' prompts need the
   shell)*; (b) no shell for Pi's reviewers, with what they read from the shell put into their prompts
   (true read-only, larger prompts for every harness); (c) Pi for writing roles only.
3. **Pi's provider for the live runs** (and the example in the docs). Options: (a) GitHub Copilot, on
   your licence *(recommended: one subscription covers both runners, and it shows Pi's provider
   independence)*; (b) an Anthropic API key (direct, pay per token); (c) your Claude subscription via
   Pi's OAuth login (Anthropic's terms for third-party harnesses on a subscription to verify first); (d)
   a local model.
4. **How much checking of quality in phase 4.** Options: (a) the live runs plus phase 3's 60 review
   cases, one attempt per runner, reported beside Claude Code's, no margin *(recommended: cheap, and
   the review cases already exist)*; (b) the live runs only; (c) also darkbench's build half with each
   runner (darkbench's own adapters for Copilot and Pi are its task 22, a larger piece of work).
5. **When to build.** Options: (a) after phase 3's pilot, so the runner it builds on has been compared
   first *(recommended: the pilot may change the runner)*; (b) now, in parallel with phase 3.

## Q-a. Answers

Wille Faler, 2027-01-01, asked as multiple choice:

1. (a) The runner checks the answer against the schema and nudges in the same session, for any harness
   that can resume a session.
2. (a) Pi's read-only roles lose the edit and write tools and keep the shell; the runner's after-node
   checks fail a reviewer that changed anything.
3. (a) Pi on the GitHub Copilot provider, on the maintainer's licence, for the live runs and the docs'
   example.
4. (c) The live runs, phase 3's 60 review cases once per runner, and darkbench's build half with each
   runner (step 7; darkbench's part is a proposal of its own).
5. (a) Built after phase 3's pilot.

Later the same day (decision 2027-01-01-on-the-copilot-allowance-agents-use-openai-models-not-anthro): on the Copilot allowance, OpenAI
models, never Anthropic ones, for the `copilot` runner and for Pi on the `github-copilot` provider; the
spike picks the cheapest capable GPT model on the allowance and pins it in `runners:`.
- Accepted by Wille Faler, 2027-01-01. Recommendations accepted.

## Built
