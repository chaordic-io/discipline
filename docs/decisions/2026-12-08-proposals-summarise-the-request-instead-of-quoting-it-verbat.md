---
title: Proposals summarise the request instead of quoting it verbatim
date: 2026-12-08
kind: product                # product | technical
decided-by: together         # agent | together | people
people: [maintainer]         # who decided (names or roles); empty when an agent decided alone
area: [method]               # one or two of the spec's areas, e.g. invoicing
spec: []                     # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_trace.py]
superseded-by:               # set later: the file of the decision that replaced it
from:                        # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

Reading the feedback-loop proposal, the maintainer asked: "Why do we have "request (verbatim)" in
proposals? I'm not sure we should have this here.. Maybe summarize the request." (2026-12-08)

## Decision

A proposal's "Request" section summarises what was asked and why, with who asked and when, in a few
lines. It quotes the user only where their exact words settle the scope or a choice. Accepting the
proposal confirms that reading of the request, so the summary carries the user's approval. Changed in
the plugin's proposal template, `/discipline:working`, the behaviour checklist and the README;
`discipline trace` reads both the old "Request (verbatim)" heading and the new one. Existing proposals
are left as they are. Briefs for subagents still carry the request verbatim: they are not kept, and the
agent has no other way to see it.

## Alternatives turned down

- **Keep the verbatim quote** (the reason it existed: a paraphrase can drift toward the agent's reading
  of the request). Turned down: whole chat messages read poorly in a document people pass around, and
  the person accepting the proposal checks the summary anyway.
- **Both, a summary above the verbatim quote.** Turned down: the quote is the part that read poorly;
  keeping it makes the section longer, not clearer.
