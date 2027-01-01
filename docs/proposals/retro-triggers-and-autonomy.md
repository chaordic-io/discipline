---
title: The retro runs itself, sizes itself and earns autonomy - harness-independence phase 7
status: accepted             # proposal | accepted | building | built | dropped
date: 2027-01-01
accepted-by: [Wille Faler]   # who accepted it (names or roles); set by `discipline proposals accept`
accepted: 2027-01-01         # the date it was accepted
area: [method, build]
decisions: []                # the docs/decisions/ files this proposal led to
---

> Points marked *(convention)* are settled here without asking. The
> questions in §Q are the user's call. Statements about laws, standards or third-party behaviour cite a
> source; those marked **(verify)** must be checked against the primary source before the step that
> implements them. The spec and `docs/decisions/` are updated in the build steps, not here.

## Request

Wille Faler, 2026-12-28, answering docs/proposals/harness-independence.md (§Q-a 5): the retro "runs
automatically after large builds, or builds that add up to large, and sets its own size and
frequency; escaped defects and recurring findings, shifted left into principles where they fit; loop
time optimised with correctness. Autonomy earned and configurable by operators: 'suggest and human
approves' or 'suggest and implement automatically, until told otherwise', with both the approvals and
the 'told otherwise' recorded. `auto` never weakens a check; a revoke lists the changes made rather than
undoing them." Phase 7 of that proposal's §7 ("the retro's triggers and self-sizing, loop-time signals,
the shift-left ladder, autonomy levels"), its design in §3.12. On 2027-01-01 the maintainer asked for
the phase 5-8 proposals to be written while phase 3's pilot runs. The direction is settled; this
proposal is the detail and the questions that detail raises.

## Summary

- **The retro runs as the last stage of a build run, when enough has happened:** `discipline retro due`
  measures the work since the last retro (tasks built, changed code lines) against a threshold; below
  it the stage is skipped and logged; above it a `retro` agent runs `/discipline:retro`'s procedure and
  writes its proposal (§3.1).
- **It sizes itself:** each retro sets the next threshold, larger when its data was thin, smaller when
  people took up what it proposed, within bounds (§3.2, §Q 4).
- **Loop time becomes a signal:** a `loop` signal trends each node kind's duration and each run's total
  against its budget; `run status` flags, while a run runs, a node slower than its kind's usual and a
  run heading past its minute budget (§3.3).
- **The shift-left ladder, tracked:** for a recurring kind of finding or an escaped defect, the retro
  proposes the cheapest rung that would stop it (a gate check, then the builder's brief or a principle,
  then a lens overlay) and, once a rung is in, whether the kind came back; if it did, the next rung up
  (§3.4).
- **Autonomy per kind of change,** `suggest` (a person accepts the retro's proposal) or `auto` (accepted
  by the level itself and built as tasks through the gate and the review, like any proposal), set only
  by a person, recorded as decisions; `auto` may add checks and tune speed, never remove or loosen a
  check, and never touches the fixed rules (§3.5).
- **Nothing is stored that the records already say:** who accepted what, what was applied by a level,
  and what a revoke lists are read from proposals, decisions and git (as the signals are, E2).
- **For the runner only:** the Claude Code workflows are deprecated by phase 3; `/discipline:retro` by
  hand keeps working as today.
- **Effort:** about 22 h in six steps.

## Assumptions

- That an `auto` change still goes through a proposal and tasks (accepted by the level instead of a
  person), so it is gated, reviewed, traced and revertable like any change (§Q 2).
- That the retro's own agent step counts against the run's budget, and a run whose budget is spent skips
  it (logged) *(convention)*.
- That a level is per project, not per person or per branch *(convention)*.

## Purpose fit

SPEC §0: teams let agents work unattended for long stretches. The feedback loop (0.7.0) made the method
able to change where a project's records show it should, but only when someone runs `/discipline:retro`
and accepts its proposal; unattended stretches are exactly when nobody does. This phase closes the loop
under the bounds the maintainer set: the records decide when, people decide how far agents may go, and
the fixed rules stay out of reach. It touches no non-goal.

## 1. Current state

- **Signals** (`plugins/discipline/src/discipline/signals.py`, SPEC §6.1): `discipline retro [--since]
  [--json]` computes findings, kinds (`repeated`), assumptions, tasks, flakes, rework, flow, coverage,
  cost with per-step figures (`steps_signal`, signals.py:431), gates (growth, signals.py:475), quality
  (which proposes a smaller or larger batch, `advise`, signals.py:522), verified, and escaped defects
  (signals.py:1028), each with a `status` of `ok`, `little` or `none` against `MINIMUM` (signals.py:127).
  Nothing is stored; everything is read from history, ledger, runs log, tasks, proposals and git.
- **The retro skill** (`plugins/discipline/skills/retro/SKILL.md`): run by hand; picks signals with
  `status: ok` (step 2, SKILL.md:18), reads the records behind them (step 3), may change only the
  project's own files (step 4, SKILL.md:46), never loosens the fixed rules (step 5), writes
  `docs/proposals/retro-<date>.md` with upstream lessons drafted, never sent (step 6). Its table already
  maps `kinds` and `escaped` to "a gate check first, then the builder's brief or a principle, then an
  overlay": the ladder exists as advice, not as something tracked.
- **Overlays** (`overlays.py:1`): the project's text on top of a lens, `builder` or a skill; they only add.
- **The runner** (SPEC §6.9): pipelines of stage kinds (`pipelines.py:35` `KINDS`; optional stages
  `answers` and `push`, pipelines.py:41); roles from `discipline prompt` (`prompt.py:56`, no `retro`
  role); `kind: step` and `kind: run` lines in `.claude/review/runs.jsonl`; `run status` with an ETA from
  each node kind's median and p90 (`eta.py:52`); idle and ceiling limits (`runners.py:57`); budgets in
  steps, minutes and dollars.
- **Settings:** `retro.reworkDays` and `retro.escapedDays` (`config.py:547`); `build.batch`,
  `maxTasks`, `concurrency` set by people (or a retro proposal people accept).
- **No retro has been run in this repository** (no `docs/proposals/retro-*.md`, no `.agents/overlays/`).
- **Decisions in force:** escaped defects read from blame and review trees, never stored
  (2026-12-29-escaped-defects-are-read-from-blame-and-the-review-trees-nev); their own window
  (2026-12-30-…-retro-escapeddays-90-d); per-step figures inside `cost`
  (2026-12-28-the-per-step-figures-go-inside-the-cost-signal-of-retro-json); agents start the build loop
  without asking (2026-12-16-agents-start-the-build-loop-without-asking); harness-independence §4 turned
  down "a retro that changes the method unattended from the start".

## 2. Requirements and sources

- The maintainer's answers in harness-independence §Q-a 5 (quoted in the Request) are the requirements.
- CLAUDE.md's fixed rules: the gate before every commit, tests for everything, the bar for blocking
  questions; "the user decides anything user-visible, money, permissions". Levels are permissions, so
  only a person sets them.
- No third-party behaviour is involved.

## 3. Design

### 3.1 When the retro runs: `discipline retro due` and the `retro` stage

- `discipline retro due [--json]`: since the last retro (the newest `docs/proposals/retro-*.md`, by its
  commit), the tasks built and the changed lines of code (records under `docs/`, `.agents/`,
  `.claude/review/` aside, as `rework` counts) against the threshold (§3.2). Prints `due` or `not due`
  with the numbers; exit 0 either way *(convention)*.
- A new optional stage kind `retro` at the end of the build pipeline, after `record` and before `push`
  *(convention)*: a command node runs `retro due`; when due, an agent node with the new role `retro`
  (`discipline prompt retro`: the skill's procedure, the `retro --json` output since the last retro, the
  levels in force) writes or updates `docs/proposals/retro-<date>.md`, committed on its own like the
  slicer's tasks ("records only"). Not due: a `kind: retro` line with `skipped` and the numbers, so the
  report shows how often it ran.
- Also at most once a day, and never twice on the same records *(convention)*.
- `/discipline:retro` by hand keeps working and counts as a retro for the threshold.

### 3.2 Self-sizing

- The threshold is N tasks or M changed code lines, whichever comes first. Each retro records in its
  proposal's front matter the threshold it sets for the next (`next-retro: {tasks, lines}`), read back
  by `retro due`, so it lives in the record it came from *(convention)*.
- The rule (§Q 4): thin data (half or more of the signals `little` or `none`) doubles it; half or more
  of the previous retro's changes accepted halves it; otherwise it stays; bounded between a floor and a
  ceiling.
- **Self-sizing the loops too:** the signals that already propose a number (`quality`'s batch,
  `gates`' growth, the ETA's p90 for ceilings) become proposals of the `settings` kind (§3.5); under
  `auto` they are applied through the same path as any change. A setting that checks less (a larger
  batch, a narrower affected gate) must show from the `escaped` signal that no more got through; without
  enough escaped data it stays a `suggest` whatever the level *(convention; harness-independence
  §3.12)*.

### 3.3 Loop-time signals

- **In the retro:** a `loop` signal from the runs log: per node kind, the median and p90 of the earlier
  and later half of its steps and the change (as `gates` does), growing when the later median is at
  least 1.25x; per run, its minutes against its minute budget where one was set; nudges, idle and
  ceiling endings and flakes per runner and model (the phase 4 evidence). Judged like every signal
  (`status`, `minimum`).
- **During a run:** `run status` marks a running node past its kind's p90 as `slow` (not stalled: it is
  still working), and a run whose ETA's upper end passes its minute budget as `over budget` *(convention:
  shown, never acted on; the limits already act)*. The run's events record both, so the retro sees how
  often runs run slow.
- The retro's "Optimising time" changes (the affected gate, batch and concurrency, a lens that never
  finds anything, a slow unit split) cite this signal with the time saved and the risk.

### 3.4 The shift-left ladder

- **Rungs, cheapest and most deterministic first:** (1) a gate check (a lint rule, a test, a check
  script in the project's gate); (2) the builder's brief (a `builder` overlay) or a principle of the
  project's own in `.agents/ENGINEERING.md` (E14 on); (3) an overlay of the lens that should catch it.
- **Candidates:** a kind in `kinds.repeated` and the events of `escaped`. For each, the retro says which
  rung it proposes and why the cheaper ones don't fit (a naming convention can't be a lint rule in every
  stack).
- **Tracked:** a `ladder` entry in `retro --json` per kind the retro acted on: the rung applied (read
  from the proposal that applied it, by a `shift-left: <kind>` line in its design), when, and the
  findings of that kind since. A kind that comes back twice after its rung is proposed for the next rung
  up (§Q 5).
- **Upstream lessons** stay drafts for the plugin's maintainers, never written into the plugin by a
  project's retro (SKILL.md step 6); a lesson that holds in any project is flagged, not applied, at any
  level.

### 3.5 Autonomy levels

- **Kinds of change** *(convention; each retro design item names its kind)*:
  `overlays` (lens overlays, the `builder` overlay, skill overlays, `.agents/review-context.md`),
  `principles` (`.agents/ENGINEERING.md`, lessons in `.agents/WORKING.md`), `gate` (adding a lint rule,
  a test or a check), `settings` (batch, concurrency, maxTasks, the affected gate, run limits, retro
  windows), `pipelines` (the project's pipeline copies), `lenses` (adding a project lens).
- **Levels:** `suggest` (the default) or `auto`, in `retro.autonomy: {<kind>: suggest | auto}` in the
  project settings.
- **Only a person sets a level:** `discipline retro autonomy <kind> auto|suggest --by <person> --reason
  …` writes the setting and a decision (`--by people`). `discipline check` fails when a kind is `auto`
  without a decision by people naming that kind and level (§Q 3). The agent role `retro` is refused that
  command *(convention: by the guard and the runner's command nodes)*.
- **What `auto` does:** the retro's proposal is split: the items of `auto` kinds are accepted by the
  level (`accepted-by: autonomy (<kind>, docs/decisions/<file>)`) and sliced into tasks, built by the
  next build run through the gate and the review like any task (§Q 2); the rest waits for a person as
  today. A person can still revert an auto-applied change like any commit.
- **What `auto` never does:** remove or loosen a check (dropping a lens, a gate step, a checklist item, an
  overlay's line; raising a batch or narrowing the affected gate without §3.2's escaped evidence), touch
  the fixed rules, change the plugin, or change a level. Such items are always `suggest`; `discipline
  check` fails an autonomy-accepted proposal that holds one *(convention: a rule on the item's kind and
  a `loosens: true` mark the retro must set, checked against the diff of its tasks by the review's
  behaviour lens)*.
- **Records and revoke:** `discipline retro changes [--kind K] [--json]` lists, from proposals, decisions
  and git, every method change: proposed, accepted (by whom or which level, when), built (its commits),
  reverted. `discipline retro autonomy <kind> suggest --by … --reason …` is the revoke: it drops the
  level, writes the decision, and lists that kind's auto-applied changes with their commits, undoing
  none (§Q-a 5 of harness-independence).
- **Promotion:** after N accepted changes of a kind by people, none reverted, the retro suggests `auto`
  for that kind in its proposal's questions; a person decides with the command above (§Q 1).

### 3.6 Docs

SPEC §6.1 (the trigger, self-sizing, `loop`, the ladder, autonomy), §6.9 (the `retro` stage and role),
the retro skill (the split proposal, the kinds, `loosens`, the ladder), the working skill ("Tasks and the
queue": the retro runs itself), README, CHANGELOG (0.9.0), the template project.yaml's `retro:` comment.

## 4. Options considered

- **An `auto` change applied directly by the retro agent in its own commit:** fastest, but skips the
  builder's confinement, the review and the task trace; and a retro that edits what it judges grades its
  own work. Turned down for proposal plus tasks (§Q 2 keeps it as an option).
- **A store of method changes (a `changes.jsonl`):** one more thing to keep in step with the proposals
  and decisions that already say it all; read instead (E2, as escaped defects are).
- **Time-based triggers (weekly):** run whether or not anything happened; the maintainer asked for size
  ("large builds, or builds that add up to large"). A daily cap is kept to bound bursts.
- **Autonomy earned automatically** (promotion without a person): harness-independence §3.12 and §Q-a 5
  say "a person decides"; not reopened.
- **Levels per person or per branch:** more to explain and check for little gain; per project.
- **Loosening under `auto` with strong evidence:** the maintainer's "`auto` never weakens a check";
  not reopened.

## 5. Tests and verification

- `retro due`: the threshold read from the last retro proposal, tasks and lines counted since its
  commit, records aside, against real temporary git repositories (`tests/test_team.py` `Repo`).
- Self-sizing: property tests of the rule (doubling and halving stay within the bounds; thin data never
  shrinks it).
- `loop`: golden cases from recorded runs logs; `run status` `slow` and `over budget` from scripted
  events.
- Ladder: a kind acted on, the rung read from the proposal, recurrence counted; the next rung proposed
  after two recurrences.
- Autonomy: `check` fails `auto` without a person's decision; the split of a retro proposal; an
  autonomy-accepted proposal with a `loosens` item fails; `retro changes` and the revoke listing
  against real repositories; the `retro` role refused `retro autonomy`.
- The `retro` stage with the fake runner: skipped below the threshold (the `kind: retro` line), run above
  it, the proposal committed records-only.
- **Live:** one build run of this repository with the `retro` stage on, once enough has been built since
  the first retro; the proposal it writes reviewed by the maintainer.

## 6. Build steps

| # | Step | Estimate |
|---|---|---|
| 1 | `discipline retro due`, the threshold in the retro proposal's front matter, self-sizing (§3.1, §3.2) | 3 h |
| 2 | The `loop` signal and the report's chart; `run status` `slow` and `over budget` (§3.3) | 4 h |
| 3 | The ladder: `ladder` in `retro --json`, the `shift-left:` line, recurrence and the next rung (§3.4) | 4 h |
| 4 | Autonomy: `retro.autonomy`, `discipline retro autonomy` with its decision, the check, the split and `accepted-by: autonomy`, `loosens`, `retro changes` (§3.5) | 6 h |
| 5 | The `retro` stage kind and role (`discipline prompt retro`), the skill rewritten for it, SPEC, README, CHANGELOG, template (§3.1, §3.6) | 4 h |
| 6 | The live run (§5) and its results in the Built section | 1 h + the run |

## Q. Questions for the user

1. **Starting levels, and when the retro suggests promotion.** Options: (a) every kind `suggest` in new
   projects and here; after 5 changes of a kind accepted by people with none reverted, over at least two
   retros, the retro asks whether to make it `auto` *(recommended: autonomy earned, as §Q-a 5 says)*;
   (b) `settings` `auto` from the start (speed tuning only; checks stay `suggest`); (c) the same as (a)
   with 3 changes instead of 5.
2. **How an `auto` change lands.** Options: (a) as the retro's proposal, accepted by the level, sliced
   into tasks and built by the next run through the gate and the review *(recommended: confined,
   reviewed, traced and revertable like any change)*; (b) applied by the retro agent in its own commit,
   after the gate (faster; unreviewed, and the retro judges its own change).
3. **Who may set a level.** Options: (a) only through `discipline retro autonomy … --by <person>`, which
   writes a decision by people; `discipline check` fails an `auto` level without one *(recommended:
   levels are permissions, the user's to decide)*; (b) editing `retro.autonomy` in the settings is
   enough.
4. **The trigger's numbers.** Options: (a) start at 10 tasks built or 2,000 changed code lines since the
   last retro, whichever first; thin data doubles it, half or more of the last retro's changes accepted
   halves it; between 5 tasks / 1,000 lines and 80 tasks / 16,000 lines; at most one retro a day
   *(recommended)*; (b) a fixed threshold you set, no self-sizing; (c) the same rule with a weekly
   retro whatever the size.
5. **The ladder's climb.** Options: (a) a kind that comes back twice after its rung is proposed for the
   next rung up *(recommended)*; (b) once; (c) no tracking, as today (each retro starts fresh).
6. **Loop time during a run.** Options: (a) `run status` shows `slow` and `over budget`, recorded for the
   retro, nothing acted on *(recommended: the idle, ceiling and budget limits already act)*; (b) also
   stop a run predicted to exceed its minute budget before starting its next task; (c) the retro's
   `loop` signal only.
7. **The `retro` stage by default.** Options: (a) in the default build pipeline, the trigger skipping most
   runs *(recommended: "runs automatically" is the answer already given; a project drops it from its
   copy like any optional stage)*; (b) off by default, added by a project that wants it.

## Q-a. Answers

Wille Faler, 2027-01-01, asked as multiple choice.

1. (a) Every kind starts at `suggest`; after 5 changes of a kind accepted by people, none reverted, over
   at least two retros, the retro asks whether to make it `auto`.
2. (a) An `auto` change lands as the retro's proposal, accepted by the level, sliced into tasks and
   built through the gate and the review.
3. (a) Only `discipline retro autonomy … --by <person>` sets a level, writing a decision by people;
   `discipline check` fails an `auto` level without one.
4. (a) The self-sizing trigger: 10 tasks or 2,000 changed code lines to start, doubled on thin data,
   halved when half or more of the last retro's changes were accepted, bounded, at most one a day.
5. (a) A kind that comes back twice after its rung is proposed for the next rung up.
6. (a) `run status` shows `slow` and `over budget`, recorded for the retro; nothing acted on.
7. (a) The `retro` stage is in the default build pipeline, the trigger skipping most runs.
- Accepted by Wille Faler, 2027-01-01. Recommendations accepted.

## Built
