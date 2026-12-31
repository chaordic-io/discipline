---
name: retro
description: Read the method's signals (`discipline retro --json`) and write a proposal of changes to the project's own files - review context, overlays, project lenses, the gate, engineering principles, lessons, templates - each change citing the signal behind it. Use at the end of a proposal, when the user asks how the method is working for the project, or on a schedule with `/loop`.
---
# Retro: adapt the method to what the records show

The repository already records how the method works for it: review findings and their outcomes, the
runs of both loops, tasks, assumptions and their answers, decisions and git. `discipline retro` turns
those records into signals. This skill reads them, looks behind the ones worth acting on, and writes a
**proposal** of changes. It changes nothing else: accepting the proposal approves the changes, and they
are built as its tasks, like any other proposal's.

1. **Since when.** The last retro is the newest `docs/proposals/retro-<date>.md`. Run
   `discipline retro --json --since <its date>` (no `--since` for the first one), so this retro looks at
   what happened since. Coverage is always as of now. If an earlier retro proposal still has
   `status: proposal` (nobody answered it yet), update that file instead of writing a second one, and
   say which of its points the new data changes.
2. **Pick the signals worth acting on.** Only signals with `status: ok`: one with `little` or `none` has
   too little data for a conclusion; name it under "Current state" with its `note`, and propose nothing
   from it. Each signal names its `action`; typical changes:

   | Signal | Worth acting on when | Change to propose |
   |---|---|---|
   | `findings` | a lens with a high `refutedShare`; a lens in `silent` over many reviews | sharper review context or an overlay for that lens; drop a lens the profile doesn't need (its `overrides`, with the reason) |
   | `kinds` | a kind in `repeated`, especially one fixed again and again | a lint rule, a test or a gate check that catches it ("review finds, the gate enforces"); the review then stops spending on it |
   | `assumptions` | an area with a high `changedShare`; long `openDays` | spec text for that area, a lesson for builders, or a note in `.agents/WORKING.md` on who answers |
   | `tasks` | a high `repairRate`; ids in `failing` | smaller build steps or clearer acceptance in `docs/proposals/TEMPLATE.md`, a `builder` overlay |
   | `flakes` | flakes concentrated on one lens or step | an overlay that makes that prompt's expected output clearer |
   | `rework` | many lines reworked after the same tasks | what the process missed: a test, a spec rule, a lens |
   | `flow` | review waiting much longer than build | run the review loop more often (`.agents/WORKING.md`) |
   | `coverage` | old `stale` or `never` pairs | a review run on those units (say so; it needs no proposal) |
   | `cost` | agents or minutes per fixed finding rising; in `steps` (judged on its own, with its own `status`), a role whose `failed`, `medianSeconds` or `p90Seconds` stand out | the lenses that cost the most for what they find; for a role whose steps fail or run long, a `builder` overlay (builders and repairers) or the reviewed lenses' overlays (reviewers) that make the expected output clearer, and for a role with no overlay an upstream lesson (step 6); `untimed`, `noTokens` and `noCost` are what the runtime didn't report, never a cost to cut |
   | `gates` | `growing` true (the later runs' median at least 1.25x the earlier runs') | make the gate faster (parallel tests, caching, a slow check made cheaper) in the gate's own files; for the checks while building, an `affectedGate` in `.claude/review/project.yaml` (the checks the changed files affect, from the stack's own tools; builders and fixers run it through `discipline gate --affected`) or a narrower one when it is set but slow; the full gate stays before every commit |
   | `quality` | `batch.propose` is `smaller` or `larger` | `build.batch` in `.claude/review/project.yaml` (`tasks: N` and `lines: M`, one task by default): `smaller` lowers `tasks` (back to 1 if one task at a time is the only healthy size), `larger` raises it by one, citing `batch.why`, and the plan stage's `batch` in `.discipline/pipelines/build.yaml` to the same numbers when the project has that copy (`discipline run` reads the copy; `discipline check` warns while they differ); a batch is one task without an `affectedGate`, so a project without one proposes the `affectedGate` first and leaves `build.batch` as it is |
   | `escaped` | `events` (fixes of reviewed lines, findings in code the same lens passed before), several from one lens or one kind of fix | the cheapest check that would have stopped it: a gate check first, then the builder's brief (a `builder` overlay) or a principle in `.agents/ENGINEERING.md`, then an overlay of the lens that passed it; a large `untold` is a note that the records can't place findings, not a change |
   | `verified` | a low `verifiedShare`; many `none` or `missing` | a note in `.agents/WORKING.md` that every commit passes the gate first and people stamp their own (`discipline build stamp`, `Verified: none (<reason>)` when nothing ran); the `reasons` say what skipped the gate |

3. **Look at the records behind each one** before proposing anything: the findings themselves
   (`discipline review show <unit>`, `discipline review evidence --since <date>`,
   `.claude/review/history.jsonl` filtered by lens or kind), the tasks and their assumptions
   (`discipline trace <proposal>/<NN>`, `discipline assumptions --json`), the rework commits
   (`discipline trace <file>`, `git show <sha>`). A signal is a pointer, not a finding: propose a change
   only where the records show a cause, and say what they show. Check what was turned down before
   (`discipline decisions list --area method`, `discipline decisions search <words>`); a change an
   earlier decision rejected is proposed only with why its reason no longer holds.
4. **What it may change: only the project's own files.** The review context
   (`.agents/review-context.md`); overlays (`.agents/overlays/<name>.md`, where `<name>` is a lens,
   `builder` or a skill: they add to the plugin's text, never remove or replace it); the project's own
   lenses (`discipline lenses new <name> --why <reason>`) and the profile's `overrides`; the gate (its
   lint configuration, tests, the checks it runs); the build loop's batch size (`build.batch`) and the
   `affectedGate` in `.claude/review/project.yaml`; `.agents/ENGINEERING.md`; `.agents/WORKING.md`
   (lessons); the templates in `docs/`. Never the plugin's files. A project's own lessons and principles
   go in `.agents/WORKING.md` and `.agents/ENGINEERING.md` (read at session start); an overlay for the
   `working` or `engineering` skill only adds to that skill's own procedure.
5. **Never loosen the fixed rules,** whatever a signal shows: the gate rule (nothing broken is committed;
   the gate passes before work is done), tests for everything, and the bar for blocking questions. A
   noisy check is made sharper, never switched off to make the numbers better; a lens is dropped only
   where the profile shows it can't find anything.
6. **Write the proposal** `docs/proposals/retro-<YYYY-MM-DD>.md` (today's date) from
   `docs/proposals/TEMPLATE.md`, `status: proposal`, `area:` always `method` plus the spec areas the
   changes touch (the decisions it leads to take `--area method` too, so the next retro's
   `discipline decisions list --area method` in step 3 finds them):
   - "Request": the retro, the period (`--since`) and who ran it.
   - "Current state": each signal in one line, with its numbers and status.
   - "Design": one item per change, **each citing its signal** (name, the numbers, the records you read)
     and naming the file it changes.
   - "Build steps": one step per change or a small group of them, so each becomes a task.
   - "Questions for the user": every change that is a choice (which lens to drop, a new rule's
     strictness), with options and a recommendation.
   - **"Upstream lessons"** (a section of its own, before "Q"): a lesson that would hold in any project
     (a lens checklist that misses something everywhere, a skill step that misleads) is drafted as an
     issue text for the plugin's maintainers: title, what the records show, the suggested change. The
     skill never sends it; the person who accepts the proposal decides whether to.
   If no signal is worth acting on, write no proposal: report the signals in a few lines and stop.
7. **Run the gate's checks** (`discipline check`) and report: the proposal's path, the changes it
   proposes with their signals, the signals with too little data, and any upstream lesson drafted.

Project overlay: if `.agents/overlays/retro.md` exists, read it and apply it on top of this guide; it only adds, and where it contradicts the fixed rules (the gate, tests for everything, the bar for blocking questions), the fixed rules win.
