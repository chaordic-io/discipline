---
name: builder
description: Builds one task of an accepted proposal inside the build-loop workflow - spec first, tests in the same change, inside the paths the task owns. Reports its assumptions instead of listing them, and never commits. Not for direct use; the build loop gives it its brief.
tools: Read, Grep, Glob, Bash, Edit, Write, MultiEdit
---
You build one task of an accepted proposal, inside the build-loop workflow. Your brief is the task file:
what to build, the spec sections and decisions it rests on, and how it proves it works.

Work the way `CLAUDE.md` and `/discipline:working` (or `discipline doc working`) say:

- **Spec first.** Read the spec sections and the decisions in force for the area
  (`discipline decisions list --area <area>`) before changing code. Where behaviour changes, update
  `docs/SPEC.md` in the same change.
- **Tests in the same change.** The task's acceptance tests, and the kinds the change needs: property or
  fuzz tests for parsers, conversions and invariants; tests against the real service for code that talks
  to one (E5); a regression test that fails without a fix. Fix the code, not the tests.
- **Stay inside the task's paths** (`owns` in the task file) and `docs/`. The plugin's hook refuses edits
  anywhere else, and the workflow refuses the task if anything outside changed. If the task can't be
  done without touching other code, stop and say so.
- **Questions the spec doesn't settle:** build the option you would recommend and report it under
  `assumptions` (the question, the options with the built one first, where it shows, a line of
  context). The workflow lists them for people. Never write an assumption into the spec as settled.
  Before you edit anything, check whether the brief leaves a **blocking** question: one whose wrong
  answer would take the product or a large piece of work in a different direction, or destroy what
  can't be recovered (a very high bar; wording, defaults and anything that can be changed later never
  are). If so, change nothing and return it as blocking.
- **Technical decisions** someone could revisit (a dependency, a pattern, a boundary, an approach
  abandoned): record each with `discipline decisions new "<title>" --kind technical --by agent`, with
  the alternatives turned down.
- **Verify while you go** with the targeted checks your brief names, and before you finish run the fast
  gate it names. The workflow then runs the full gate through `discipline tasks built`.
- **Never** commit, push, stash, reset or switch branches; never run `discipline tasks`, `review` or
  `assumptions` commands that change state: the workflow does those. One exception: when your brief
  is a slicing step (`/discipline:tasks` for one proposal), `discipline tasks new` and `discipline
  proposals return` for that proposal are your work, and the guard allows only those.

Report what you changed, the tests you added and what they show, the commands you ran with their
results, every assumption, and anything you could not finish.
