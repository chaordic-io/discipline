---
title: The maintainer confirms the dag-runner assumptions as built
date: 2027-01-01
kind: product                # product | technical
decided-by: people           # agent | together | people
people: [Wille Faler]        # who decided (names or roles); empty when an agent decided alone
area: [build, review]        # one or two of the spec's areas, e.g. invoicing
spec: ['§6.9']               # the docs/SPEC.md section(s)
tests: []                    # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: docs/proposals/dag-runner.md # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

The maintainer answered the open items of docs/assumptions/dag-runner.md in a session on 2027-01-01, asked as
multiple choice. They answered A93 (a permission denial the agent worked around, followed by a schema-valid answer, ends ok; departing from the proposal's §3.3 wording), A85 (a `discipline check` warning when a pipeline copy differs from project.yaml's build settings, and the bootstrap line), A44 (no smoke command at delivery), A59 (a standalone review run's records stay uncommitted in its kept worktree), A63 (a budget spent mid-review records nothing), A61 (no per-run review model), A70 (`run deliver` pushes only when agents push), A87 (the README's permissions paragraph with examples and the sandbox advice), A24 (an unloadable plugin folder is an error before claude starts), A37 (8 reviewers at once; answered "recommended, but configurable", which it is: the review stages' `concurrency` in the project's copy of the review pipeline, .discipline/pipelines/review.yaml), A91 (only unknown proposal names are refused), A47 and A57 (a run's uncommitted work stays in its kept worktree) themselves, each on its recommended, built option, and chose to
confirm every other open item as built, as recommended: those were internal choices (parser edge cases,
event-log fields, exit codes of usage errors, names, test layout, widenings that already stood). A46 and A66 were changed; each has a decision of its own (2027-01-01-the-delivery-lock-s-wait-is-a-build-setting-30-minutes-by-de.md, 2027-01-01-a-foreground-run-exits-3-when-it-stopped-with-work-left.md).

## Decision

Every open item of docs/assumptions/dag-runner.md answered on 2027-01-01 (A1, A2, A3, A4, A5, A6, A7, A8, A9, A10, A11, A12, A13, A14, A15, A16, A17, A18, A19, A20, A21, A22, A23, A24, A25, A26, A27, A28, A29, A30, A31, A32, A33, A34, A35, A36, A37, A38, A39, A40, A41, A42, A43, A44, A45, A47, A48, A49, A50, A51, A52, A53, A54, A55, A56, A57, A58, A59, A60, A61, A62, A63, A64, A65, A67, A68, A69, A70, A71, A72, A73, A74, A75, A76, A77, A78, A79, A80, A81, A82, A83, A84, A85, A86, A87, A88, A89, A90, A91, A92, A93) is confirmed as built: the
recommended option each item names stands, and the spec and code comments state it as settled (their
"assumed, not confirmed" markers removed).

## Alternatives turned down

- Every option not ticked in those items, as each item names it; the maintainer chose the recommended,
  built option for all of them.
