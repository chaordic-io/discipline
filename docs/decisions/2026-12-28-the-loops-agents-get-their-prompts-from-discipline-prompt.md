---
title: 'The loops'' agents get their prompts from discipline prompt'
date: 2026-12-28
kind: technical              # product | technical
decided-by: agent            # agent | together | people
people: []                   # who decided (names or roles); empty when an agent decided alone
area: [build, review]        # one or two of the spec's areas, e.g. invoicing
spec: ["6.6"]                # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_prompt.py, plugins/discipline/tests/test_build_loop.py, plugins/discipline/tests/test_review.py]
superseded-by:               # set later: the file of the decision that replaced it
from: harness-independence/01 # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

Build step 1 of docs/proposals/harness-independence.md (§3.3, "Prompts are the CLI's"): the prompts of
both workflows move into the CLI, so the DAG runner of phase 2 and every harness adapter give agents the
same text the workflows give. Claude Code's workflow runtime has no shell and no file access of its own:
every CLI call goes through an agent. The task asked for the way the workflows obtain the CLI's prompt to
be chosen and recorded.

## Decision

- `discipline prompt <role>` (`plugins/discipline/src/discipline/prompt.py`) builds the prompt of every
  agent the two workflows spawn: builder, repairer, batch-repairer, slicer (build loop); reviewer,
  skeptic, second-verifier, fixer, delta-reviewer (review loop). The text is the workflows' templates'
  wording, unchanged; `--json` adds its SHA-256 (`prompt.prompt_hash`), for step 2's evidence.
- Each agent's prompt in the workflows is a short pointer: run `discipline prompt <role> ...` from the
  repository root first and follow what it prints; if it exits non-zero, change nothing and say so (a
  reviewer or delta reviewer returns a `no prompt:` skip, and the workflow counts it as a failed review,
  never as a review).
- What the CLI can read from the repository it reads there: the task file and builder overlay (the brief
  `build plan` gives), the loop's settings (`build.loop_settings`, which `build plan` uses too), the
  proposal of a slicing; for the review loop, `review plan` saves the project's settings with the run in
  `run.json` (`project`), next to the selected units and their review context, so every agent of a run
  gets the plan's settings, as when the workflow held them.
- What only the workflow has (a failed check's output, the findings to verify or fix, the delta
  reviewer's lists) goes in a JSON file under `.claude/build/prompts/` (git-ignored by `discipline init`
  already) that the command reads with `--input FILE`; never in a shell argument. It is written by the
  bookkeeping step just before the agent where there is one (`resume:` before a repair, `confine:` before
  a batch repair), by the fixer itself (it may write), and, for a read-only agent, by an `input:<label>`
  step before it. The file names the review run (`run`, the plan's start time, which `review plan` now
  prints): one left from another run is refused, so a failed input step never feeds a reader stale
  findings. A failed input step does not stop the reader from starting: its command refuses, it reports
  that it got no prompt, and the loop handles it as an agent that returned nothing.
- The small bookkeeping steps (plan, prepare, integrate, touched, record, commit, push, quota, listing
  assumptions) stay in the workflows: they only run a command and return its output.

## Alternatives turned down

- **The plan step returns the prompts:** covers only the prompts whose inputs exist at plan time (builders,
  reviewers); repairs, verifiers, the fixer and the delta reviewer get theirs from inputs that only exist
  later, so the workflows would keep their templates for those (two copies, E2).
- **A read-only agent's inputs on the command's stdin through a heredoc:** the read-only guard reads the
  whole command text, so findings that contain `>`, `git add` or `rm` (common in this repository's own
  findings) would be refused as writes, and the verifier would fail; the builder guard does the same for
  a repair input that quotes `discipline tasks built`.
- **The inputs as a command-line argument (JSON or base64):** the task forbids it; argument length limits;
  an agent transcribing long encoded text is error-prone.
- **Letting the read-only agents write their own input file:** needs the guard to allow writes to readers,
  weakening the read-only phase the review loop relies on.
- **A read-only agent's inputs pasted into its prompt after the CLI's text:** no extra agent, but the
  prompt would be split between the CLI and the workflow, the describing of findings duplicated in
  JavaScript, and the runner's hash would not cover what the agent saw.

## Conventions taken during the build

- The input files are named after the step (`.claude/build/prompts/verify-core.json`), one per step and
  run; they are left in place (git-ignored), each run overwriting its own.
- Values are rendered as the JavaScript templates rendered them (a missing field reads `undefined`), so
  the text an agent acts on is byte for byte the same; checked against the templates before they were
  removed on 98 prompts covering every role.
