---
name: tasks
description: Turn an accepted proposal's build steps into tasks in docs/tasks/ - first checking that it says why it is wanted and, for each step, what to build, where and what done looks like, and returning it to its author (`discipline proposals return`) when it doesn't. Use when a proposal has been accepted and has no tasks yet, or when the build loop asks for it.
---
# From proposal to tasks

Accepting a proposal (`discipline proposals accept`, on a person's word) approves building all of it.
This guide turns its "Build steps" into tasks, `docs/tasks/<proposal>/<NN>-<slug>.md`, that builders can
build without asking. Splitting the steps is technical work: no second approval. But a builder can only
build what the proposal says, so it starts with a check, and a proposal too thin to build from goes back
to its author instead of being guessed at.

Change only `docs/tasks/<name>/` and, for a return, the proposal's own file. Don't commit: whoever runs
this guide commits the tasks, or the return, on their own.

## 1. Read

The proposal (`docs/proposals/<name>.md`), the `docs/SPEC.md` sections it names, section 0 of the spec
(the purpose), the decisions it names and those in force for its area (`discipline decisions list --area
<area>`, `discipline decisions search <words>`), and the code its steps touch. Check it has no tasks yet:
`discipline tasks list --proposal <name>`.

## 2. The substance check

The structure check (`discipline proposals accept` refuses empty sections) catches an empty template,
not a vague proposal. Before writing any task, check the substance:

- **The proposal as a whole:** it says why it is wanted, and how that serves the purpose in
  `docs/SPEC.md` section 0.
- **Each build step:** it says
  - **what** to build;
  - **where**: the spec section, or the files or the area of the code;
  - **what done looks like**, precisely enough to write an acceptance test for it.

What the spec, the decisions and the code already settle counts as said: a step "the `list` command
gets `--json`, like the others" says what and where through the code, and what done looks like
through the other commands' `--json` tests. Don't fail a step for wording, or for a choice a builder can make and report as an
assumption; fail it only when a builder would have to invent what to build.

**When the proposal fails as a whole** (no why, or no step that passes): write no task. Return it:

```
discipline proposals return <name> --reason "<section or build step>: <what is missing>" [--reason …] \
  --question "<question, with options and a recommendation>" [--question …]
```

One `--reason` per gap (for example `"Build step 2: what done looks like"`, `"Purpose fit: how it
serves docs/SPEC.md section 0"`), then one `--question` per gap, each with options and the recommended
one first where you can give one. Add `--check structure` when what failed is the structure (a required
section empty) rather than the substance. The command sets `status: proposal` and `returned` (today),
keeps `accepted-by`, adds a "Returned" section with the reasons and the questions, and prints the commit
to make. It refuses unless the proposal is `accepted` with no task files. A person answers the questions
and accepts it again (`discipline proposals accept`), and it is sliced as any other. Report the return
and its reasons; nothing else is done for this proposal.

**When only some steps fail:** slice the rest (below), and write each failing step as a `--draft` task
whose brief starts with the reason ("Draft: <what is missing>") and the question to settle; a draft
waits for a session with a person and is never built as it is.

## 3. Write the tasks

Turn the "Build steps" into tasks, one per step, or a split where a step can't pass the gate on its own:

```
discipline tasks new "<title>" --proposal <name> --owns <paths> [--depends-on <id> ...] \
  [--spec <section> ...] [--acceptance <test> ...] [--exclusive] [--alone] [--draft]
```

- `--owns` names the paths the task changes (files or folders); tasks whose paths don't overlap can be
  built at the same time. Include the tests it adds or changes. A task may also update `docs/`.
- `--depends-on` in two cases: where a task builds on another's code, and between tasks of one proposal
  that own the same path (or one a folder of the other's path). The task then waits until the other is
  built and reviewed; elsewhere that is needless between tasks one builder does in order. Tasks of one
  proposal that share a path must be ordered, directly or through another task: `discipline check`
  reports an unordered pair, and the build loop refuses a slicing that leaves one. Tasks of different
  proposals are left to the plan, which keeps overlapping tasks apart.
- `--spec` the `docs/SPEC.md` sections it rests on; `--acceptance` the tests (or spec rules) that show it
  works, which must exist and change with the task.
- `--exclusive` marks one that must run alone (a rename across the code, a dependency upgrade);
  `--alone` one the build loop commits in a batch of its own (a migration, shared configuration, the
  gate itself).
- A task still being worked out, or a step that failed the substance check, is `--draft`.

Then fill in each task's brief in its file: what to build, precisely enough for an agent that knows
nothing else; the proposal's step and the spec sections and decisions it rests on; and what done looks
like (the acceptance tests, and the kinds of test it needs: property tests for parsers and invariants,
tests against the real service for code that talks to one, a regression test for a fix). Leave the
"Built" section for the builder.

## 4. Check

- `discipline tasks list --proposal <name>`: every step has its task, in order, with the right
  statuses (ready, or draft with the reason).
- `discipline check`: the task files are valid (front matter, ids, dependencies).

Report the tasks written, the drafts with their reasons, or the return with its reasons.

Project overlay: if `.agents/overlays/tasks.md` exists, read it and apply it on top of this guide; it only adds, and where it contradicts the fixed rules (the gate, tests for everything, the bar for blocking questions), the fixed rules win.
