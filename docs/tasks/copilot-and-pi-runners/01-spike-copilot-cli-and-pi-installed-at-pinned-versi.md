---
title: 'Spike: Copilot CLI and Pi installed at pinned versions, logins, recorded fixtures, the (verify) points settled'
proposal: docs/proposals/copilot-and-pi-runners.md
status: draft                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/tests/runner_cases/copilot/, plugins/discipline/tests/runner_cases/pi/] # the paths this task changes; nobody else edits them meanwhile
depends-on: [runner-benchmark/06] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [§6.9]                 # the docs/SPEC.md section(s)
acceptance: []               # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
---

## Brief

Proposal §6 step 1, §2. Draft until the maintainer has logged in: install `@github/copilot` and
`@earendil-works/pi-coding-agent` at pinned versions (record them), have the maintainer log in
(`copilot login`; `pi auth login` with the GitHub Copilot provider, §Q-a 3), then record real outputs
into `plugins/discipline/tests/runner_cases/copilot/` and `pi/`: a schema answer, a prose question, an
invalid answer and its nudge in the same session (`copilot -p … --resume=<id>`, `pi --mode json
--session <id>`), for Copilot a denied tool (a read-only role editing) and the GitHub MCP server's tool
name, an error, and Copilot's read-only allowlist at work. Settle every **(verify)** in the proposal's
§2 with what was seen (edit the proposal), and write the findings into SPEC §6.9 as the adapters'
inputs. If `-p` can't resume a session in either CLI, stop and say so: §3.1's check needs resume.
Done: the fixtures, §2 without open (verify) points, one line per fixture saying what it shows.

Models: on the Copilot allowance, OpenAI (`gpt-*`) models only, never `claude-*`, for `copilot` and for Pi on `github-copilot` (decision 2027-01-01-on-the-copilot-allowance-agents-use-openai-models-not-anthro); pick the cheapest on the allowance among the maintainer's candidates, the gpt-6.2 and gpt-6.3 series (sol and astra), from GitHub's models-and-pricing page, record it as an assumption, and pin it in this repository's `runners:`.

<!-- What to build, precisely enough for an agent that knows nothing else: the proposal's build step,
the spec sections and decisions it rests on, and what done looks like (the acceptance tests). -->

## Tests

<!-- How this task proves it works: the acceptance tests (named in `acceptance:`, which must exist and
change with the task), and the kinds it needs: property or fuzz tests for parsers, conversions and
invariants; tests against the real service for code that talks to one (E5); a regression test that
fails without the fix. `discipline tasks built` refuses code changed without a test, unless waived
with the reason (`--no-tests "<reason>"`). -->

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->
