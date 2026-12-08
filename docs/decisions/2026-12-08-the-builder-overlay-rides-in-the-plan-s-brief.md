---
title: 'The builder overlay rides in the plan''s brief'
date: 2026-12-08
kind: technical              # product | technical
decided-by: agent            # agent | together | people
people: []                   # who decided (names or roles); empty when an agent decided alone
area: [method]               # one or two of the spec's areas, e.g. invoicing
spec: []                     # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_overlays.py]                    # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: feedback-loop/05       # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

Build step 5 of docs/proposals/feedback-loop.md: "`discipline build prepare` adds the `builder` overlay
to the brief it hands the builder (and `workflows/build-loop.js` passes it on if needed)". The workflow
takes the builder's brief from `discipline build plan` (each selected task's `brief`), not from
`prepare`, whose result passes through an agent with a small schema (`ok`, `path`, `error`).

## Decision

One function, `build.brief(task_file)`, makes the brief: the task file, then the project's
`.agents/overlays/builder.md` (front matter left out) under "## This project", with a line that it only
adds and the fixed rules win. `build plan` uses it for each selected task's `brief`, and `build prepare`
(also with `--resume`) returns the same `brief` in its JSON for builders run by hand. The workflow passes
the plan's brief on unchanged, to the repair builder too; it needed no code change, only a design note.

## Alternatives turned down

- Pass the brief through `prepare`'s result in the workflow: the prepare agent would have to copy the
  whole text into its structured output, and the plan already carries the brief that way.
- Have the builder prompt tell the builder to read `.agents/overlays/builder.md` itself: not
  deterministic (the agent may skip it) and not testable from the CLI.

## Conventions taken during the build

- Overlays are `*.md` files only; other files in `.agents/overlays/` are ignored, not errors.
- An empty overlay adds nothing (no empty "This project" section).
- A lens overlay is valid for every lens the plugin knows and every custom lens in the profile, whether
  the profile turns it on or not.
