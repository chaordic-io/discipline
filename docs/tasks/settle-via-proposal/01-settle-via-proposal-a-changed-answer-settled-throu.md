---
title: 'settle --via-proposal: a changed answer settled through a proposal, with no task'
proposal: docs/proposals/settle-via-proposal.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/src/discipline/assumptions.py, plugins/discipline/tests/test_assumptions.py, plugins/discipline/tests/test_plugin.py, plugins/discipline/skills/answers/SKILL.md, docs/SPEC.md, README.md, CHANGELOG.md] # the paths this task changes; nobody else edits them meanwhile
depends-on: []               # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [6.5]                  # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_assumptions.py, plugins/discipline/tests/test_plugin.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
started: '2026-12-30T21:22:16.148Z'
base: aff86b1b41a032c43e1b4f87ef7a60a8611fa38b
built: '2026-12-30T21:30:48.451Z'
built-tree: 44881092b73184ccc37fdf15227c1ba3262e1630
units: [cli, feedback, gate, method, records, review-loop]
blocked-by:
---

## Brief

Build step 1 of docs/proposals/settle-via-proposal.md (§3 Design, §5 Tests). Why: a changed answer
whose change is a whole proposal (harness-independence#a10 → docs/proposals/project-owned-lenses.md)
can't be settled today without a task, and a task under an unaccepted proposal would be built at once.
The maintainer chose this option on 2026-12-30 (proposal §Request, §Q-a).

**The code** (`plugins/discipline/src/discipline/assumptions.py`):

- `settle(..., via_proposal: str = "")` (today at line ~499). When `via_proposal` is given, before
  anything is written:
  - the item's state must be `changed` (refuse a `confirmed` answer: nothing to change);
  - `owns` must be empty (refuse: no task is made);
  - `docs/proposals/<name>.md` must exist (accept a name or a path, as `--proposal` does:
    `Path(x).stem`).
  Each refusal is an `AssumptionError` with a message that says what to do, and leaves the checklist,
  `docs/tasks/` and everything else unchanged.
- With `via_proposal`, no task is made and none is appended to: skip the whole `needs_work` branch
  (`carrier`, `tasks.new`, `tasks.append_brief`). The decision's `from` is set as it is today.
- The Settled entry keeps the exact text ` (changed from what was built)` and adds the proposal after
  the decision, the way `(task …)` and `(answer task …)` are added:
  `- A10. <question> → <answer> (changed from what was built) (<who>, <date>) → docs/decisions/<file>
  (via docs/proposals/<name>.md)`. This differs from the proposal's wording (the note *inside* the
  changed parentheses) on purpose: `signals.py` `_SETTLED_LINE` and `trace.py` (line ~180) recognise a
  changed answer by the exact `(changed from what was built)` text, and putting the note inside it would
  make retro count the answer as confirmed. Report this as an assumption (the question, this placement
  first, the in-parentheses one second, where it shows: the Settled lines in docs/assumptions/).
  `signals.py` and `trace.py` are outside this task's paths and must not change.
- The CLI (`st = sub.add_parser("settle")`, line ~658): `--via-proposal NAME`, in a mutually exclusive
  group with `--owns` (argparse's `add_mutually_exclusive_group`), with help text saying the change is
  built by that proposal once it is accepted and no task is made. Pass it through in the `a.cmd ==
  "settle"` branch; the printed output says the item was settled via the proposal and names no task.
- Update the module docstring's usage lines (top of the file) with the flag.

**The prompt** (`plugins/discipline/skills/answers/SKILL.md`, the "Settle it" step): when a changed
answer asks for a change too large for one task, write it as a proposal (`docs/proposals/<name>.md` from
the template, `status: proposal`, citing the answer) and settle with `--via-proposal <name>`; the
proposal's acceptance, not the answer, approves building it. Prompts are code (E10): say only what the
CLI does.

**Docs:** `docs/SPEC.md` §6.5 (Accepting a proposal): one paragraph on settling a changed answer through
a proposal (the three refusals, no task, the via note, acceptance approves the work), citing the
proposal. `README.md`: the assumptions paragraph (~line 508, "a change becomes a task ...") and the
command table row for `discipline assumptions ... settle` (~line 1040) mention `--via-proposal`.
`CHANGELOG.md` Unreleased: one line for the new flag (backward compatible: no migration).

## Tests

Acceptance, in the same change:

- `plugins/discipline/tests/test_assumptions.py` (use the existing settle tests' temporary repositories,
  around `test_settle_into_another_proposal`; nothing written outside the temporary folder):
  - a changed answer settled with `--via-proposal` moves to Settled with `(changed from what was built)`
    and `(via docs/proposals/<name>.md)`, leaves no open item, and creates no task file (also when the
    item's question held back a task: that task's brief is unchanged);
  - `signals.assumption_items` reads that settled line as `changed` (pins the format reason above);
  - refused, with the checklist byte-for-byte unchanged and no task made, when: the answer is confirmed;
    the proposal file is missing; `owns` is also given (the function) and `--owns` with `--via-proposal`
    on the CLI (argparse exits 2);
  - the CLI path: `discipline assumptions settle <ref> --decision <f> --via-proposal <name>` exits 0.
- `plugins/discipline/tests/test_plugin.py` `AnswersSkillTest`: the answers skill names
  `--via-proposal`, and `discipline assumptions settle --help` lists it.

Run while building: `cd plugins/discipline && python3 -m unittest tests.test_assumptions
tests.test_plugin`; the fast gate before finishing: `make lint` and those tests.

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->
