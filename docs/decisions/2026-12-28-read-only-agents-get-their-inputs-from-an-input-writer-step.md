---
title: Read-only agents get their inputs from an input-writer step
date: 2026-12-28
kind: product                # product | technical
decided-by: people           # agent | together | people
people: [maintainer]         # who decided (names or roles); empty when an agent decided alone
area: [review]               # one or two of the spec's areas, e.g. invoicing
spec: ["6.6"]              # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_review.py, plugins/discipline/tests/test_prompt.py] # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: 'harness-independence#a1' # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

docs/assumptions/harness-independence.md#a1: the maintainer confirmed the option built (the recommended one), answered in a session on 2026-12-28.

## Decision

Before each read-only agent of the review loop (skeptic, second verifier, delta reviewer), a low-effort `input:<step>` agent writes the inputs only the workflow has to a JSON file under `.claude/build/prompts/`; the read-only agent then runs `discipline prompt <role> --input FILE`. About one extra cheap agent per verifier or delta call.

## Alternatives turned down

- Pasting the inputs into the reader's prompt after the CLI's text: no extra agent, but the prompt is split between the CLI and the workflow and the prompt hash doesn't cover what the agent saw.
- Letting readers write their own input file: weakens the read-only guard the review loop relies on.
