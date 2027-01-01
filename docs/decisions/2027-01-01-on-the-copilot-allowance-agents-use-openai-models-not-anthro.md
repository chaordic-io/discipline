---
title: 'On the Copilot allowance, agents use OpenAI models, not Anthropic ones'
date: 2027-01-01
kind: product                # product | technical
decided-by: people           # agent | together | people
people: [Wille Faler]        # who decided (names or roles); empty when an agent decided alone
area: [build]                # one or two of the spec's areas, e.g. invoicing
spec: ['§6.9']               # the docs/SPEC.md section(s)
tests: []                    # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: docs/proposals/copilot-and-pi-runners.md # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

The maintainer, 2027-01-01, after logging in to Copilot CLI: "For copilot allowance usage, please don't
use anthropic models, use openai models, as these are cheaper on the allowance."

## Decision

Whatever runs on the maintainer's Copilot allowance uses OpenAI models (Copilot's `gpt-*` models),
never Anthropic ones (`claude-*`):

- the `copilot` runner's model in this repository's mapping, and in its live runs and review cases
  (copilot-and-pi-runners/06), and darkbench's build half on Copilot (copilot-and-pi-runners/07);
- Pi on the `github-copilot` provider (copilot-and-pi-runners §Q-a 3) the same.

The candidates are the maintainer's, from experience (2027-01-01): "The 6.2 and 6.3 series (both sol
and astra) have been capable": `gpt-6.2-sol`, `gpt-6.2-astra`, `gpt-6.3-sol` (if offered) and
`gpt-6.3-astra`. Which of them: the spike (copilot-and-pi-runners/01) picks the one with the lowest cost on the
allowance among Copilot's current top GPT models for coding (GitHub's models-and-pricing page, read
then, not from memory), records it as an assumption for the maintainer to confirm, and pins it in
`runners:` rather than leaving Copilot's default, which may be an Anthropic model. This is the
maintainer's setting, not the plugin's: the adapters take any model; the template's example mapping may
show an OpenAI model on Copilot with a comment that the choice is the project's.

## Alternatives turned down

- Copilot's default model, or Anthropic models on the allowance: more expensive on it.
