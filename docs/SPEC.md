# discipline: product and technical specification

The source of truth for behaviour. Read the relevant section before changing behaviour; update it in
the same change. `docs/decisions/` records why each rule exists.

## 0. Purpose

Why the product exists, above the level of features. It guides the judgement calls no rule settles, and
every proposal is checked against it. Keep it to a few lines; change it only with the user, and record
the change in `docs/decisions/`.

- **Problem:** coding agents write code fast but don't bring the discipline around it (remembering
  decisions, knowing what done means, checking their work with fresh eyes, asking instead of guessing,
  leaving the repository resumable), so their speed turns into drift.
- **Users:** teams (and solo developers) using Claude Code who let agents work for long stretches on
  products that live and change.
- **Success looks like:** agents work unattended for days on accepted proposals without drift; every
  change is reviewed and leaves evidence; a new session resumes without being briefed; moving to a new
  version is a documented migration `/discipline:upgrade` can apply.
- **Non-goals:** building an agent harness: discipline calls no model API and runs no agent's tool
  loop; it orchestrates harnesses (Claude Code, Codex, Copilot, Pi, ...) through their command lines
  (docs/decisions/2026-12-28-discipline-orchestrates-any-agent-cli-and-builds-no-harness.md); choosing a stack for the user (it gives criteria, the user chooses); replacing the
  team's tracker (it links to one); throwaway prototypes (more process than they need).

The method itself (the request loop, the gate, the review loop, tasks, assumptions, handover) is
specified by the plugin's skills, `plugins/discipline/skills/`, and the README; this spec links to them
rather than repeating them, and gains sections as areas are worked on.

## 1. Glossary

<!-- Every domain term, defined once. Code, UI and docs use these words. -->

## 2. Roles and permissions

<!-- A table: action × role. -->

## 3. Domain rules

<!-- One numbered subsection per area (e.g. 3.1 Money, 3.2 Currency, 3.3 Time units, …). For each:
the rules, the validation (with error codes), the API endpoints, the edge cases, and the tests that pin
them. Mark country- or customer-specific behaviour as configuration or a module, never a branch.
Write each rule so that a reviewer can check the code against it: the condition, the result, the
boundaries, and a worked example with numbers where there is arithmetic. When `specRules` is on in
.agents/profile.yaml, start each rule with its ID in bold (R-<section>.<number>, e.g. the second rule
of 3.2 gets the ID R- followed by 3.2.2), never reuse an ID, and name the ID in every test that pins
the rule; the gate fails on a rule no test names. -->

## 4. Architecture

<!-- Layers and what each may import; data stores; jobs; deployment. -->

## 5. Conventions

<!-- UI patterns, formats, localisation, error shapes. -->

**Config files** (docs/proposals/configs-in-yaml.md; decision
docs/decisions/2026-12-30-configs-people-edit-are-yaml-read-by-our-own-strict-subset-p.md). The files
people edit are YAML: the profile `.agents/profile.yaml`, the project's settings
`.claude/review/project.yaml` and the review units `.claude/review/units.yaml` (project-owned lenses and
the pipelines are to be YAML from the start), and the plugin's lens catalogue `lenses.yaml` (§6.7). What
machines write stays JSON or JSONL: the ledger, history, runs and trees logs
(`.claude/review/*.jsonl`), the gate cache (in git's common directory, §6.1), the run state `.claude/review/run.json`, a task's `task.json`, every
`--json` output, and the files whose format Claude Code fixes (`plugin.json`, `settings.json`). The
paragraphs below are the whole of it: the YAML subset and its typing, writing a new file and editing one
in place; the loader with its schema per file, the older JSON files read until 1.0 with a `discipline
check` warning, and both formats present an error; what `discipline init` copies; and `discipline config
migrate`. Comments are welcome anywhere in these files: the CLI's edits keep them.

**The config format (YAML subset).** The config files people edit are YAML, read and written by
`yamlconf.py` (standard library only; docs/proposals/configs-in-yaml.md §3.2, §3.4, Q2 (a)). Every
document it accepts means what it means under YAML 1.2.2; whatever falls outside the subset is an error
naming the file and the line, never a value read some other way.
- **Accepted:** block mappings and block lists (lists of mappings included, and a list at its key's own
  indentation), indented with spaces; keys that are identifiers (letters, digits, `_`, `-`, `.`, `/`,
  starting with a letter or `_`) or quoted strings; flow lists of scalars on one line (`[a, 'b c']`,
  `[]`) and the empty mapping `{}`; plain, `'single'` and `"double"` quoted scalars on one line, with
  YAML 1.2's escapes; `|` and `>` text blocks with the default (clip) chomping, where the end of the
  file counts as a line break; comments on their own line and after whitespace (`a#b` is a string); an
  optional `---` on the first line.
- **Typing:** the YAML 1.2.2 core schema (§10.3.2). `true`/`false` in their three cases are booleans;
  `null`, `Null`, `NULL`, `~` and an empty value are null; decimal, `0o` and `0x` integers are
  integers; numbers with a point or an exponent, `.inf` and `.nan` are floats; every other plain scalar
  is a string, so `yes`, `no`, `on`, `off` and `NO` stay strings. A float where a file's schema wants a
  string is that schema's error, never a coercion.
- **Refused** with `<file>:<line>: <what> is not supported in discipline's YAML`: tabs in a line's
  leading whitespace (blank and comment lines included) and after `-`, anchors and aliases, tags,
  merge keys, directives, `---` after the first line and `...`, complex keys (`?`), flow mappings other
  than `{}`, nested flow collections, plain keys that aren't identifiers, a scalar continued over
  several lines, the block scalar indicators (`|-`, `|+`, `|2`), and a key twice in one mapping.
- **Writing a new file** gives one canonical form: two-space indentation, block style except a list of
  scalars that fits on one 80-column line, mapping order kept, a string quoted whenever it would read
  back as anything else, a multi-line string as a `|` block when that reads back the same (else
  double-quoted), and comments from the caller before their keys. Writing and reading back gives the
  same value.
- **Editing a file a person wrote** (`lenses apply`, `lenses new`, `init`'s version stamp;
  docs/proposals/configs-in-yaml.md §3.4, Q3 (a)): commands edit a YAML config in place, by key path
  (`yamlconf.set`), and keep the rest byte for byte. Only the lines of the value they change are
  rewritten, in the canonical form at the value's indentation (a list of scalars stays a block list
  when it was one); comments (the one on the key's own line too), blank lines, key order, the other
  values as written, the line endings and the final newline or its absence stay. A key that is
  missing goes at the end of its mapping, at its indentation, and a missing parent mapping is created
  the same way. Where a value can't be edited so (a comment inside it, a text-block line starting with
  `#`, a flow list over several lines, mixed line endings), the command refuses with the file and the
  line and what to change by hand, and writes nothing. The result is read back before it is written and
  must be the old value with only that path changed. The whole file is never rewritten.

**Where discipline's files are.** One table of named locations, `paths.py`
(docs/proposals/agents-md-and-discipline-home.md §3.1, Q-a 3 (a), Q-a 5 (a)), gives each location its new
place and its old (pre-0.9) one:

| Name | New | Old |
|---|---|---|
| `instructions` | `AGENTS.md` | `CLAUDE.md` |
| `project` (config) | `.discipline/project` | `.claude/review/project` |
| `units` (config) | `.discipline/units` | `.claude/review/units` |
| `review` (records) | `.discipline/review/` | `.claude/review/` |
| `build` (scratch) | `.discipline/build/` | `.claude/build/` |
| `profile` (config) | `.agents/profile` | unchanged |

- **The place in use** (`paths.get(name, root)`): the new place if the location exists there, else the old
  one if it exists there, else the new one (where a new file goes). A config exists when its `.yaml` or its
  `.json` file does; the loader's YAML-first rule below applies inside the folder chosen. Through 0.9.x
  every reader falls back to the old place; 0.10.0 stops reading old places, with a migration note. One
  exception: the build scratch in neither place follows the review records, so it is made in
  `.claude/build/` while the records are in `.claude/review/`, where the guard hook reads `task.json` until
  §6 step 5 (docs/decisions/2027-01-02-the-build-scratch-in-neither-place-follows-the-review-record.md).
- **The pre-0.9 warning:** a repository reading any of `instructions`, `project`, `units` or `review` from
  its old place gets one `discipline check` warning (section "layout"), however many are there: "this
  repository uses the pre-0.9 layout: run `discipline migrate`" (docs/proposals/agents-md-and-discipline-home.md
  §3.5). The build scratch and the profile don't count.
- **Both places:** a config or the review records present in both places is a `discipline check` problem
  (section "layout") naming both, the new one being the one read: "move the rest with `discipline
  migrate`". The old records folder `.claude/review/` holding only the old configs is not a second place
  for the records. `CLAUDE.md` beside `AGENTS.md` and the build scratch in both places are not problems
  (assumed 2027-01-02, not confirmed; `CLAUDE.md` stays as the file that imports `AGENTS.md`, and the
  scratch is git-ignored and recreated).
- `config.CONFIGS` and the loader are built from the table, and the CLI's readers and writers of the review
  records, the build scratch and the configs go through `paths` (§6 step 2); the hooks still name the old
  places until §6 step 5.
- **The layout `discipline init` writes** (§3.2, §3.3, §6 step 3): in a new repository the 0.9 one:
  `AGENTS.md`, the project's rules, from `AGENTS.template.md`, and a `CLAUDE.md` of `@AGENTS.md` followed
  by a short "Claude Code" section (the plugin, its workflows and hooks), from `CLAUDE.template.md`; the
  configs `.discipline/project.yaml` and `.discipline/units.yaml`; the `.gitignore` and `.gitattributes`
  lines on `.discipline/review/` and `.discipline/build/`. A repository whose configs or review records are
  in their old place (`.claude/review/`) keeps the old layout: init writes its configs and lines there, and
  the rules into `CLAUDE.md` with the Claude Code section after them; it never moves anything (no migration
  as a side effect, configs-in-yaml#a12). A `CLAUDE.md` alone doesn't make a repository old: it may be a
  person's own, and is kept with `AGENTS.md` written beside it; init then names it when it has no
  `@AGENTS.md` line, with the line to add (assumed 2027-01-02, not confirmed;
  docs/assumptions/agents-md-and-discipline-home.md#a8). An existing `AGENTS.md` is kept, and a new `CLAUDE.md`
  imports it. Lines init appends never rewrite a person's line, as before.
- **The instruction files' handover budget:** `AGENTS.md` 200 lines; `CLAUDE.md` 20 lines once the
  repository is migrated (an `AGENTS.md` exists and `CLAUDE.md` imports it with the line `@AGENTS.md`), 200
  where it is still the rules (the pre-0.9 layout, even beside a person's own `AGENTS.md`); a project's `handoverBudgets`
  override both.

**The config files and their loader.** The three configs people edit are read through one loader,
`config.py` (docs/proposals/configs-in-yaml.md §3.3, §3.5, §3.6; Q1 (a), Q4 (a)): the profile
`.agents/profile.yaml`, the project's settings `.discipline/project.yaml` (before 0.9
`.claude/review/project.yaml`) and the review units `.discipline/units.yaml` (before 0.9
`.claude/review/units.yaml`), each in the place "Where discipline's files are" gives. No other module
reads them, names their paths or parses them itself.
- **YAML first:** `<name>.yaml` is read; while it is missing, the older `<name>.json` is read, until 1.0,
  and `discipline check` warns "`<file>.json` is the old format: run `discipline config migrate`" (a
  warning, never a failure). Both present is an error naming both ("two sources of truth"). Neither
  present is the reader's default (no units: nothing configured). Messages name the file in use.
- **At a git tree** (the checks that come from before the change, §6.3): the YAML file in that tree,
  else its JSON file there, in the config's new place in that tree, else in its old one, so a base from before a project migrated and a working tree after it compare
  by value: the migration alone edits no check and makes no unit stale.
- **Read on use:** the units are read when a command first needs them, not at import, so a broken file
  is reported by the command (the file and the line) and by `discipline check`, never as a traceback.
- **A schema per file**, in code, checked on load and by `discipline check`: each key's type, the
  required keys and the allowed values; nothing is coerced (`0.10` where a string is wanted is an error
  saying to write `'0.10'`). An error names the file, the line (from YAML), the key, what it must be and,
  for YAML, what to write. Keys starting with `_` are comments of the older JSON files. A wrong type
  the code can't use stops the load; a setting whose reader falls back on a malformed value keeps falling
  back, and `discipline check` reports it (the `build` and `retro` numbers as warnings; the DAG runner's
  `runners` and `run` as problems, §6.9). The profile's
  lens settings get their types from the schema and their values from the lens catalogue (§6.7).
- **The session hooks** test only that `profile.yaml` or `profile.json` exists; nothing is parsed.
- **What `discipline init` copies** (docs/proposals/configs-in-yaml.md §3.1, §3.4, Q1 (a)): the three
  configs as YAML templates, each setting explained by a comment before its key (what it does, its
  allowed values, its default), loading to the value the JSON templates had without their `_comment`
  keys; the profile's first key is `discipline:`, which init's version stamp replaces in place. The
  `ADAPT` and `<PROJECT>` markers stay, so init lists the files to adapt and `discipline check` warns
  that the profile is still the template. A config already there under either name is kept: init never
  adds the YAML file beside an older JSON one (that would be two sources of truth), and leaves the JSON
  one as it is, neither stamped nor converted, saying "`discipline config migrate` converts it". It also
  writes the pipeline files, `.discipline/pipelines/build.yaml` and `review.yaml` (§6.9 "Pipeline files").
- **`discipline config migrate [--dry-run]`** (docs/proposals/configs-in-yaml.md §3.5, Q4 (a)): for
  each config that has only its JSON file, it checks the JSON against the schema, writes `<name>.yaml`
  (`yamlconf.dumps`) and checks that it loads, schema included, to the JSON's value without its
  `_comment` keys; only then does it delete the JSON file. Comments: a top-level `_comment` becomes the
  comment at the top of the file (a string wrapped to 100 columns, a list of strings a line each),
  deeper ones a comment before their mapping (or list item), and the plugin's YAML template's comment
  for a key is added before each key the file has (keys the template doesn't comment get none). It
  prints a line per file: written, deleted (with "git still has it" when HEAD has the file as it was,
  else that git doesn't have it), already YAML, or kept with the reason ("nothing written"). Both files
  present is the loader's "two sources of truth" error for that config, and nothing is written for it; a
  JSON file that doesn't parse, fails the schema or doesn't round-trip is kept. `--dry-run` prints the
  YAML it would write and the files it would delete, and changes nothing. Exit 0 when every config was
  migrated or already YAML, 1 otherwise. A run on migrated files is a no-op. Since a tree's configs
  compare by value (above), the migration alone makes no unit stale and edits no check (§6.3).
  `/discipline:upgrade` runs it, `--dry-run` first, shown to the user.
- **`discipline migrate [--dry-run]`** (docs/proposals/agents-md-and-discipline-home.md §3.4, Q-a 2 (a); §6
  step 4): a repository on the pre-0.9 layout moved to the 0.9 one ("Where discipline's files are"), a line
  per step, nothing written with `--dry-run`:
  1. **Refusals** (exit 2, nothing changed): while a run is live (another run's claims, a DAG run whose
     process runs, a review run in progress by its `run.json`; the run named by `DISCIPLINE_RUN`, the one
     the command works for, doesn't count), and while the files it would move or edit (the configs, the
     review records, `CLAUDE.md`, `.gitignore`, `.gitattributes`) have uncommitted changes, untracked
     ones not ignored included; changes elsewhere don't refuse (assumed 2027-01-02, not confirmed).
  2. `discipline config migrate`, as above, when a config has only its JSON file.
  3. The project and units configs moved to `.discipline/`, the review records to `.discipline/review/`,
     with `git mv` for what git tracks (history follows: `git log --follow`); untracked files there (the
     per-run scratch) and the build scratch `.claude/build/` are moved as they are (assumed 2027-01-02,
     not confirmed: the proposal allowed leaving the scratch to be recreated). The old folders emptied are
     removed. A new place already taken is left for a person, and nothing is moved over it.
  4. With no `AGENTS.md`, `CLAUDE.md` moved to `AGENTS.md` with `git mv` and a new `CLAUDE.md` written from
     the plugin's `CLAUDE.template.md` (`@AGENTS.md` and the Claude Code section); `AGENTS.md` keeps all
     the moved text. With an `AGENTS.md` and a `CLAUDE.md` that doesn't import it, neither is touched and
     the merge to do by hand is printed.
  5. In `.gitignore` and `.gitattributes`, each line `discipline init` wrote for an old place (recognised
     by its text) gets the new place, or is dropped when the new line is there already; any other line
     naming an old place is listed and left.
  6. The units' globs that start with an old place (`globalExclude`, a unit's `include`, `exclude`,
     `context`) get the new one (a config's path before the records folder's: `.claude/review/units.yaml`
     becomes `.discipline/units.yaml`), each list rewritten in place by `yamlconf.set`'s checked edit; a
     list it can't edit so (a comment inside it) and a glob naming an old place elsewhere in it are listed
     and left.
  7. The result read back (no location read from its old place, none in both, the configs load), what it
     changed staged (assumed 2027-01-02, not confirmed), and the commit to make printed; it commits
     nothing, and names changes staged before it that the commit would take along.
  Exit 0 on the 0.9 layout (with `--dry-run`: would be), 1 when something was left for a person, 2 for a
  refusal. A second run finds nothing to do ("already on the 0.9 layout").

## 6. Quality workflow

The gate, the slow suites and the review loop (see CLAUDE.md and /discipline:working). What discipline
does and leaves to the agent harnesses that run its loops is §6.8.

Text in this section marked "confirmed by the maintainer 2026-12-14" was built on an assumption and
confirmed as built: the gate-speed items in
docs/decisions/2026-12-14-the-maintainer-confirms-the-gate-speed-assumptions-as-built.md, the feedback-loop
items in docs/decisions/2026-12-14-the-maintainer-confirms-the-feedback-loop-assumptions-as-bui.md, and
the rest in docs/decisions/2026-12-14-the-maintainer-confirms-the-remaining-build-workflow-traceab.md.

### 6.1 The feedback loop

The method reads its own records back, so it can change where a project shows it should
(docs/proposals/feedback-loop.md; decision
docs/decisions/2026-12-08-feedback-loop-overlays-in-this-release-evals-separate.md). Four parts, each
below: the loops **record** a finding's kind and each run; **`discipline retro`** computes the signals
from the records; **`discipline report`** draws them; the **retro skill**
([`skills/retro/SKILL.md`](../plugins/discipline/skills/retro/SKILL.md), `/discipline:retro`) turns them
into a proposal of changes to the project's own files, among them **overlays**, the project's own text
on top of the plugin's checklists, builder brief and skills. Eval sets built from the review history
are not part of it (a later proposal). `discipline init` adds `.claude/report.html` to `.gitignore`;
the method's guides point to the retro at the end of a proposal
([`skills/working/SKILL.md`](../plugins/discipline/skills/working/SKILL.md), "Tasks and the queue") and
keep overlays out of upgrades ([`skills/upgrade/SKILL.md`](../plugins/discipline/skills/upgrade/SKILL.md)).

**What the loops record** (docs/proposals/feedback-loop.md §3, "Recording"):
- Every review finding has a `kind`: a short kebab-case slug the reviewer chooses (at most 40
  characters), with suggestions in each lens checklist, so repeats can be counted. Whether it is a defect
  or a question is its `type` (`defect` | `question`). `discipline review record` keeps both in
  `.claude/review/history.jsonl`, normalising the kind to a slug; a row without a kind reads as
  `unknown`, and a row from before `type` existed that carries `kind: "question"` is an open question
  of unknown kind (docs/decisions/2026-12-08-a-finding-s-kind-is-a-slug-defect-or-question-moves-to-type.md).
  `discipline review show` prints each earlier finding's kind after its lens (`tests/missing-test`).
- `.claude/review/runs.jsonl` gets one line per loop run: `run` (the loop and its start, to the
  millisecond), `loop` (`review` | `build`), `started` and `finished` (milliseconds since the epoch),
  `agents` (spawned by that loop itself, its record step included; a review loop called by the build
  loop logs its own line), `units` (review) or `tasks` (build: the tasks it started), `repairs` (review:
  fix passes after the first; build: repair attempts) and `flakes` (review: findings no verifier gave a
  verdict on, twice, and refuted critical/high findings no second verifier gave a verdict on, twice: both
  go to the fixer, as nobody refuted them for good; build: steps whose agent returned nothing). `discipline review record` logs the run
  `discipline review plan` started, once, taking the counts from `{"outcomes": [...], "run": {...}}`
  (a plain list of outcomes still works, with nothing counted). `discipline build record FILE` logs a
  build run, once, from `{started, agents, tasks, repairs, flakes}`; the build workflow calls it as its
  last step, with the first `discipline build plan`'s `now` as the start. A review run that ends before
  its Record step (nothing to review, the usage guard at the plan) is not logged.
- Every gate run gets a line of its own in `runs.jsonl` (docs/proposals/gate-speed.md §3.1; decision
  docs/decisions/2026-12-14-gate-runs-get-their-own-line-in-the-runs-log.md):
  `{kind: "gate", started, seconds, passed, scope: "full" | "affected" | "smoke", tree, tasks, step}`, where
  `tree` is the working tree the gate ran on (snapshotted before it runs), `tasks` what it verified or
  committed and `step` `verify` (`discipline tasks built`: the one task) or `commit` (`discipline build
  commit`: every task of the commit, the batch). Failing runs are logged too. The line is appended when
  the gate ends, inside a loop or outside one, so the log stays append-only and union-merge safe; a log
  that can't be written loses the timing, never decides the gate. Loop-run readers skip these lines.
  `build commit` commits the line with the tasks, and a commit whose only change would be that line is
  "nothing to commit". (Convention built: one line per gate run rather than a field of the loop run's
  line, which is written only when the loop ends, and `tasks`/`step` added to tie a run to its batch;
  confirmed by the maintainer 2026-12-14; docs/assumptions/gate-speed.md#a4,
  docs/assumptions/gate-speed.md#a5.)
- Every agent step of a loop run gets a line of its own in `runs.jsonl`, written with its run's line
  (docs/proposals/harness-independence.md §3.9, build step 2; decision
  docs/decisions/2026-12-28-agent-steps-get-their-own-lines-in-the-runs-log.md):
  `{kind: "step", run, role, label, model, promptHash, inputs, result, started, seconds, tokens, cost,
  billing}`. `run` is its run's id; `role` the agent's `discipline prompt` role (§6.6), `command` for a
  bookkeeping step; `label` the workflow's step label (`build:<task>`, `review:<unit>`); `model` the
  model the workflow asked for (`reviewModel`), else `default`; `promptHash` the SHA-256 of its prompt,
  which the agent returns from `discipline prompt … --json`, run right after it reads its brief and
  before it changes any file (a builder's brief holds the task file it then edits) (null for a
  bookkeeping step, or a hash that isn't one); `inputs` references, never contents (the task id, the unit and its lenses, the finding ids,
  the input file; `review record` adds the run's tree); `result` `failed` when the agent returned
  nothing, else the step's own outcome where its schema has one (`finished`, `unfinished`, `blocking`,
  `tasks`, `returned`, `no-prompt`, `no-verdicts`, `gate-failing`, `not-ok`), else `ok`; `started` (ms)
  and `seconds` as the runner timed the call. Claude Code's workflow runtime gives a script no clock
  (`Date` throws there; `tests/run_workflow.js` does the same), so its loops send both as null: the
  step takes its run's start and its `seconds` stay null, unknown and never estimated, as are a role's
  seconds when none of its steps was timed, until the phase 2 runner times its own nodes. Claude Code's workflow `agent()` resolves to the agent's
  result only, with no usage, so `tokens` and `cost` are null and `billing` is `unknown` (cost unknown,
  never an estimate; `api` and `subscription` are for runners that report it). The steps are every agent
  the run spawned but its record step, which writes them (`agents` still counts it). `discipline build
  record` takes them as `steps` in its file and `discipline review record` as `run.steps`; each refuses a
  malformed step with a message and writes nothing, and recording again writes neither the run nor its
  steps twice. Loop-run readers (`runs()`) and gate readers (`gates()`) skip these lines, so a log
  written before them reads as it did. A step line belongs to a run that was logged: a review run not
  logged (ended before Record) logs no steps.
- `discipline init` marks `runs.jsonl` for git's union merge, like the history.
- **The gate cache** (docs/proposals/gate-speed.md §3.2; decision
  docs/decisions/2026-12-14-gate-cache-keyed-by-a-hash-of-the-code-entries-skipped-gates.md): every passing gate run is remembered in
  `discipline/gate.jsonl` in git's common directory (`git rev-parse --git-common-dir`, `.git/` in a
  plain clone; since docs/proposals/dag-runner.md §3.6, task dag-runner/06), shared by every worktree of
  the repository so a pass in one counts in all, as `{tree, command, at}`, where `tree` is the code tree (the working tree
  snapshotted before the run, with everything under `docs/`, `.agents/`, `.claude/review/` and
  `.claude/build/` left out) and `command` the gate command as run. When the same command already
  passed on the same code tree, `discipline tasks built` and `discipline build commit` don't run it
  again and say "the gate passed on this code at <at>"; `build commit` therefore reuses the pass of
  `tasks built` when the review changed no code. Only passes are kept; `--no-cache` on either command
  runs the gate anyway; a missing or unreadable file, or a line that isn't a row, means a run; a cache
  that can't be written loses time, never decides the gate; outside a git repository there is no cache.
  The file is local (a pass on one machine says nothing about another's environment) and outside every
  tree. Its earlier place, `.claude/review/gate.jsonl`, is read while the new file is missing, for one
  release, and never written: `discipline init` still adds it to `.gitignore`, and in a repository that
  doesn't ignore it yet it is never a task's change (`tasks built --strict`) nor part of a commit. An old
  file git already tracks (committed before it was ignored) holds other clones' passes, so it is not read,
  and its changes stay out of `build commit`'s commits (confirmed by the maintainer 2026-12-14;
  docs/assumptions/gate-speed.md#a16); this machine's own passes, in the new file, still count. Conventions built (confirmed by the maintainer 2026-12-14; docs/assumptions/gate-speed.md, task
  gate-speed/03): a skipped gate is not logged in `runs.jsonl` (nothing ran, and a zero-second pass
  would skew gate time); the code tree is a SHA-256 over the snapshot's entries (mode, object, path)
  outside the records, not a git tree object; `tasks built --json` carries `gateReused` (the time of
  the pass reused, "" when the gate ran).
- **The affected gate** (docs/proposals/gate-speed.md §3.3; decision
  docs/decisions/2026-12-14-the-affected-gate-gets-code-files-only-deletions-run-the-ful.md): `affectedGate` in
  `.claude/review/project.yaml` is an optional command that runs only the checks the changed files
  affect, from the stack's own tools; the plugin never works out what is affected. It gets the changed
  files in place of `{files}` (space separated, each shell quoted; standard input closed) or, without
  `{files}`, on standard input, one per line. Backticks around it are dropped, and a value starting
  with `<` (a template placeholder), `""` or `null` is no affected gate; any other non-string is a
  `discipline check` problem. `discipline gate [--affected [--since <rev>]] [--no-cache] [--json]` runs
  the full gate, or with `--affected` the affected one over the files changed between `<rev>` and the
  working tree; `<rev>` defaults to the base of the task being built (the builder's
  `.claude/build/task.json`, or else the one task building), else `HEAD`. `--since` without `--affected`
  is refused (exit 2; confirmed by the maintainer 2026-12-14; docs/assumptions/gate-speed.md#a25). Without an `affectedGate`, `--affected` runs the full gate and says so; so does a
  `{files}` command longer than the system's argument limit allows (over 100,000 bytes), while a command
  reading the files on standard input has no such limit
  (confirmed by the maintainer 2026-12-14; docs/assumptions/gate-speed.md#a24). `discipline tasks built --affected` uses the affected gate,
  over the files changed since the task's base, in place of the full one (for batches, §3.4). Both
  scopes are timed in `runs.jsonl` with their `scope`, and cached in `gate.jsonl` by scope (a row
  without `scope` is the full gate's); an affected pass is keyed by the command and the files it was
  given, so it is reused only on the same code with the same files. `discipline build plan` passes the
  setting to the build loop, whose builders are told to run `discipline gate --affected` as their fast
  gate; the review loop's fixer is told the same, instead of `fixGate` and `affectedTests`. Exit status:
  0 passed, 1 failed, 2 not run (no gate command, an unknown `<rev>`, `--since` without
  `--affected`). Conventions built (confirmed by the maintainer 2026-12-14;
  docs/assumptions/gate-speed.md, task gate-speed/04): the files given are the code files, the records
  under `docs/`, `.agents/`, `.claude/review/` and `.claude/build/` left out as from the cache's code
  tree; deleted files are not given, and when the only changes are deletions the full gate runs; with
  no changed code files nothing runs, it passes and nothing is logged.
- **Batches** (docs/proposals/gate-speed.md §3.4; decision
  docs/decisions/2026-12-14-one-commit-per-batch-every-commit-passes-the-full-gate.md, and how a batch
  closes: docs/decisions/2026-12-14-a-batch-is-closed-by-the-plan-and-by-the-loop-a-batch-whose-.md): `build.batch` in
  `.claude/review/project.yaml`, with `tasks: N` and `lines: M`, is how much the build loop builds before it
  reviews and commits: N tasks (default 1, today's behaviour) and, when set, M changed lines of code
  (`git diff --numstat` from each task's base to the tree it was verified at, added plus deleted, the
  records left out as from the gate's code tree). A value that isn't a positive whole number is the
  default. Without an `affectedGate` a batch is one task whatever the setting. When a batch may hold
  more than one task, each task is verified with `discipline tasks built --strict --affected`, whose
  `--json` carries the task's `lines`. A task may be `alone: yes` in its front matter (optional, no when
  absent; `discipline tasks new --alone`): it is never picked beside another task nor while a batch is
  open (`discipline build prepare <id> --batch <ids>` refuses it too), and its batch holds only it. `discipline build plan --batch <ids>` plans with the open batch
  (built, uncommitted tasks): a task depending on one of them may start (dependent tasks share a batch
  once the earlier one verified), at most one task is picked and it is built in place
  (`discipline build prepare <id> --batch <ids>`; a worktree is refused, as the batch's work is not
  committed), and `batch.close` says why the batch closes now: a task in it stands alone, it holds N
  tasks, it changed M lines or more, the next task stands alone, nothing more is ready, or the usage
  limit is reached (`build.batch_closes`, in that order). The build loop also closes it after a
  verification that fills it, when a task fails, and at the task limit. Closing: one review of the
  batch's units, then `discipline build commit` with every task (the full gate, cached when the code is
  unchanged, then one commit). A closing review that doesn't complete stops the loop, the batch
  reported uncommitted: its work stays in the tree, and the next task's commit would take it in. So `discipline build commit` takes along every other built task whose build isn't committed (built in this tree, not in a worktree, not waiting for a person, and HEAD's copy of its task file without this `built` stamp): its `Task:` and `Proposal:` trailers go in with its work, `--reviewed` refuses while it is not reviewed since it was built, as for the tasks named, and the command's `committed <sha>: <ids>` line names it after them, `(<ids> came along: ...)` (fixed 2026-12-30: two reviewed tasks went in under a third task's trailer). A task building in this tree, not in a worktree, refuses the commit: its changes are unverified. A batch's commit subject names its tasks (`<n> tasks: <id>, <id>`) and
  its body lists each with its title, before every task's `Task:` and `Proposal:` trailers. When the
  commit's gate fails (its message starts `nothing committed: the gate`), one repair builder gets the
  gate's output and every task's brief, confined to their joint paths (`discipline build repair
  <ids>`, which writes the builder's task file with the tree before the repair; `--end` removes it,
  adds the units of the files the repair changed to every task of the batch, so `build commit
  --reviewed` waits for their review, and prints them as JSON, `{units, tasks}`); the review runs again
  over the batch's units and those (only what the repair changed is stale), then the commit. Still
  failing: nothing is committed, `discipline build reopen <ids>` puts the tasks back to `building`
  (their base kept, `built` and `built-tree` cleared, so the tasks that depend on them don't start on
  code failing the gate; each records its batch-mates as `batch:`, and `discipline tasks built
  --strict` allows their paths too, as its base predates their work and the repair), and the loop
  stops. Conventions built (confirmed by the maintainer 2026-12-14; docs/assumptions/gate-speed.md,
  task gate-speed/05): the lines limit closes a batch once it is reached (a task's lines are known only
  after it is built); `build.concurrency` still applies to the first round of a batch (parallel
  worktrees), later tasks join one at a time in place; a failing commit gate gets the repair whatever
  the batch size, one task included; the repair is reviewed before it is committed; a commit that fails
  for another reason gets no repair. At the usage limit the open batch is neither reviewed nor committed
  (the review would stop at once under the same usage guard): the loop stops with it reported
  uncommitted, to be reviewed and committed before building on (confirmed by the maintainer 2026-12-14;
  docs/assumptions/gate-speed.md, review finding review-loop#3). A batch repair's assumptions name the
  task they belong to and are listed under its proposal (the batch's first task when they name none).
- **Who pushes** (docs/proposals/gate-speed.md §3.6; decision
  docs/decisions/2026-12-14-build-push-names-the-remote-and-upstream-branch-explicitly-r.md): `commits.push` in `.claude/review/project.yaml`
  is `user` (also when absent) or `agent`; `commits.pushDefault` is false unless set to `true`.
  `discipline check` fails when `commits.by` or `commits.push` disagrees with the policy
  `.agents/WORKING.md` "Git" states (the bold name of a bullet in that section, outside HTML comments):
  "The user commits" is `by` user and `push` user, "Agents commit as the user" agent and user, "Agents
  commit and push" agent and agent; and when either is not `user` or `agent`, or `pushDefault` not a
  boolean. With a "Git" section stating no policy or more than one (the template before bootstrap),
  there is nothing to compare. With no `commits` setting nothing fails; a stated policy that lets agents
  commit is then a warning, since the tools read user and user (confirmed by the maintainer 2026-12-14;
  docs/assumptions/gate-speed.md, review finding gate#1). Bootstrap batch 3 question 1 writes both
  settings with the policy; with agents pushing it asks whether they may push the default branch
  (recommended no) and writes `pushDefault` from the answer (confirmed by the maintainer 2026-12-14;
  docs/assumptions/gate-speed.md, review finding method#1). `discipline build push` pushes the current branch to the remote branch it
  tracks (`git push <remote> refs/heads/<branch>:<upstream>`, never `--force`, no terminal prompt);
  it refuses (exit 2, nothing pushed) a detached HEAD, a branch without an upstream on a remote
  (saying `git push --set-upstream <remote> <branch>` sets one), and the default branch (the branch
  or the one it tracks is the default: `origin/HEAD`, else `main` or `master`, and the remote's own
  `HEAD`) unless `pushDefault` is true; a push git rejects is reported the same way. When `push` is
  `agent`, the build loop runs it after each successful commit; a failed push is reported, stops the
  loop, and the commit stays. Conventions built (confirmed by the maintainer 2026-12-14;
  docs/assumptions/gate-speed.md, task gate-speed/07): `discipline check` compares `commits.by` as
  well as `commits.push`; a branch tracking the default branch under another name counts as the
  default branch; a `WORKING.md` stating more than one policy is not compared.
- **Review-pending tasks first** (docs/proposals/gate-speed.md §3.7): `discipline build plan` lists the
  tasks built but not yet reviewed in `reviewPending`, each with its `pairs` still due and, for the build
  loop, its `title`, `file`, `proposal`, `owns`, recorded `units`, `brief` and `reviewing` (the units of
  these a live review run holds). When a round's plan lists
  any (outside the loop's open batch), the build loop closes them as a batch of their own before building
  anything new: the review loop over their recorded units (the units of their pending pairs when none
  are recorded), then, when agents commit, `discipline build commit <ids> --reviewed` (the batch repair
  when its gate fails) and `discipline build push` when agents push; then it plans again. A review that
  doesn't complete stops the loop with nothing built, saying why. Conventions built (confirmed by the maintainer 2026-12-14; docs/assumptions/gate-speed.md, task gate-speed/08): a task still pending after this
  run reviewed it stops the loop (named in `reviewPending` of the result) rather than being reviewed
  again, and the stop names `discipline review requeue` for its pending pairs (they may have been
  reviewed before the task was marked built, so the review loop finds them current); with the review
  off (`review: false`) they are left as they are; they don't count towards the task limit. A task whose
  units a live review run holds (`reviewing`) is left to that run for the round, and the loop builds on;
  when the loop stops in a round that held any, the result names them in `reviewHeld` and the stop says
  which review run each awaits (confirmed by the maintainer 2026-12-14; docs/assumptions/gate-speed.md#a47).
- **New files and units.yaml** (docs/proposals/gate-speed.md §3.7): `discipline tasks built --strict`
  accepts a change to the units (`.claude/review/units.yaml`, or the older `units.json`; compared by
  value whichever file the base and the working tree have, §5; a task that owns one of the two names owns
  the other) outside the task's paths when it only adds paths
  covering files the task added (files absent from its base): a path or glob added to an existing
  unit's `include`, or a new unit, each added path matching at least one of those files and no other
  file of the repository. Any other change (a unit removed, renamed or reordered, a path removed, a
  unit's lenses, exclude or context changed, another setting changed, a path also matching a file the
  task didn't add) still needs the task to own the file, and the refusal says which change it was. A
  task that owns it may change it as before. Conventions built (confirmed by the maintainer 2026-12-14;
  docs/assumptions/gate-speed.md, task gate-speed/09): a new unit may set only `id`, `include` and
  `lenses` (no `exclude` or `context`), and its `lenses` must be every lens units.yaml lists; an added
  path may not move a new file out of the unit that covered it at the task's base; a path matching none of the task's new files, and a rewrite
  that adds no path, are refused; the allowance applies to verifying a task, not to `build integrate`'s
  check of what changed meanwhile. `discipline tasks built` (with and without `--strict`) makes that
  change itself (docs/proposals/tasks-cover-their-files.md §3.4): before its checks and the gate, the
  files the task added (changed since its base and absent from it) that no unit covers go into a unit
  by `discipline review cover`'s rule, the working tree is taken again so the units change is part of
  what is verified, and the change then goes through the rule above. It prints a line per file added
  (the file, the unit, the path added and what decided it), lists them in `covered` (`{path, unit,
  why, include}`) with `--json`, and notes each in the task's Built section. Where the rule can't
  choose (a tie, or nothing covered up to the root) it fails, the task staying building, naming each
  file, the candidate units and `discipline review cover <file> --unit <id>`; the builder's guard lets
  builders and repairers run that command (not a slicing agent, which may run only its `--dry-run`),
  and their prompts say so; editing the units file itself still needs the task to own it.
- **Which unit covers a new file** (docs/proposals/tasks-cover-their-files.md §3.1-§3.3, task
  tasks-cover-their-files/01; decision
  docs/decisions/2026-12-31-a-new-file-goes-to-the-unit-with-most-files-in-its-nearest-f.md):
  `discipline review cover [FILE ...] [--unit ID] [--dry-run] [--json]` puts files under the `roots`
  that no unit covers (with no files, every one `discipline check` reports uncovered) into a unit. The
  rule: the unit that covers most of the covered files in the file's own folder; a folder with no
  covered files defers to its parent, up to the folder of the file's `roots` entry. A tie, nothing
  covered up to there, or a chosen unit whose `exclude` leaves the file out chooses nothing: the file is
  left open, with the candidate units and the command to run with `--unit`. `--unit` chooses for every
  file named, overriding the rule. What is added is the file's exact path, appended at the end of the
  unit's `include`, or `<folder>/**` once for the outermost new folder whose files are all being covered
  and all go to the same unit, so no added path matches a file the change didn't add. The units file
  (units.yaml, or units.json while that is read, §5) is edited in place, every other line kept; a second
  run changes nothing. It prints a line per file (the file, the path added, the unit and what decided
  it, such as "3 of 4 covered files in src/ are in records"), `--dry-run` writes nothing, and it exits 1
  when a file is left open. It refuses, writing nothing, exit 2: a file already in a unit, outside the
  roots, left out by `globalExclude`, missing or ignored by git, and an unknown `--unit`. `discipline
  tasks built` runs it for the task's new files (above).
- **Tasks that share a path are ordered** (docs/proposals/tasks-cover-their-files.md §3.7, task
  tasks-cover-their-files/03): two unfinished tasks (neither done nor dropped nor built with the build committed; drafts count) of one
  proposal whose `owns` overlap (a path equal to or under the other's, a config file's two names being
  one path) must be ordered by `depends-on`, directly or through other tasks. `discipline check`
  reports each unordered pair as a problem, naming both tasks, the shared path and the `depends-on` that
  orders them; the build loop refuses a slicing that leaves one (§6.5). Tasks of different proposals are
  left to the plan, which keeps overlapping tasks apart. (The function is `tasks.unordered_overlaps`,
  as `tasks.overlaps` already compares two lists of paths; a pair is a failing problem, not a warning.)
- **Widening a task's paths** (docs/proposals/tasks-cover-their-files.md §3.6, task
  tasks-cover-their-files/04): the builder's and repairer's results may name `needsPaths`, `[{path,
  why}]`, the files the task must change and doesn't own; their prompts ask for it only after trying
  inside the task's paths, and say the loop runs the command. The build loop then runs `discipline
  build widen <id> --why=TEXT -- <path>...` (the reason as one token and the paths after `--`, so a
  reported path that looks like an option is read as a path, and refused as one), which adds the paths to a building task's `owns` and records
  them (`widened:`), once per task. It refuses, writing nothing, with the reason: a second widening;
  the gate's own definition (the checks of §6.3: the units, profile and project configs under both
  their names, `.agents/overlays/`, `.agents/review-context.md`, the profile's project lens
  checklists); the loop's state (`.claude/review/`, `.claude/build/`); `docs/`, open to every builder
  already; a path outside the roots, or one the task owns already; a path a task that is building, or
  built and neither reviewed nor committed (`tasks.unfinished`: a committed build is finished, whatever
  later edits to its units make of its review), owns. The tasks of the same proposal not started yet (draft, ready,
  blocked) that own a widened path get the task in their `depends-on`, refused when that would make a
  cycle. Each widening is an assumption in `docs/assumptions/<proposal>.md` naming the task, the paths
  and the reason, with the options "confirmed" (built), "should have been a task of its own" and
  other, and a line in the task's Built section. The loop then builds the task once more (the
  repairer's prompt with what was widened and why), verified as after a repair, and the one repair
  still follows when that verification fails. A refused widening, or a second request, stops the loop
  with the reason, the task staying building. The batch repair widens nothing. (Blocked tasks ordered
  too, docs/ and owned paths refused, and the build after a widening counted among `repairs`.)
- **`Verified:` on every commit** (docs/proposals/gate-speed.md §3.8; decision
  docs/decisions/2026-12-14-the-verified-line-is-worked-out-from-the-records-never-from-.md): every commit says how it was
  verified in a `Verified:` line, what actually ran on the committed tree: `gate` (`gate (cached)` when
  the commit reused the full gate's pass on the same code), `review`, `smoke` (the project's smoke
  command, gate-speed/12), `affected` (the affected checks a batch's tasks were verified with), in that
  order and comma separated; or `none`, `none (<reason>)` with a reason. `discipline build commit` writes
  it after the `Task:` and `Proposal:` trailers: `gate` or `gate (cached)` always (nothing is committed
  without the gate), `review` with `--reviewed`, `smoke` when the project's smoke command ran (and
  passed) before the commit, `affected` when the latest passing verification of any
  of its tasks since it started ran the affected gate (its line in `runs.jsonl`). `discipline build stamp
  [--none "<reason>"]` prints the line for a person's own commit, running nothing: from the records about
  the working tree as it is, `gate` when the full gate (the project's `gate` command) passed on this code
  (the gate cache), `review` when every unit the tree changes since HEAD has every lens current in the
  ledger at its content (a baseline is not a review), `smoke` when the project's smoke command passed
  on this code (the gate cache, scope `smoke`), `affected` when the affected gate passed on this
  code; `none (<reason>)` when none did. Reading a line, the key and the names are case-insensitive and
  extra spaces don't matter; a reason may hold commas and parentheses; a name the plugin doesn't know is
  kept (a project may add its own); a line naming nothing is no line. `discipline check` warns (never
  fails) about commits since `commits.since` (merges aside) without one, as for commits without task
  trailers; `discipline trace` shows each commit's line, or that it has none; `discipline retro` counts
  commits by it (the `verified` signal) and `discipline report` draws the share verified. Conventions
  built (confirmed by the maintainer 2026-12-14; task gate-speed/11: docs/assumptions/gate-speed.md#a63 to
  docs/assumptions/gate-speed.md#a69): with
  `--none` while the records show checks ran on the tree, `stamp` names the checks and says on standard
  error that the reason was not used; `stamp` reads the working tree (what the gate ran on), not the
  index; a line naming `none` beside other names reads as `none`; a reason written by the tools is kept to
  one line, its parentheses made brackets; the retro counts commits from the first one carrying a line
  (history from before a project stamped says nothing), while `discipline check` warns from
  `commits.since` like the trailer warning.
- **`Fixes:` on a fix** (docs/proposals/harness-independence.md §3.12, build step 4): a commit that
  fixes earlier work names it in a `Fixes: <commit | task id>` trailer, one value or more, comma
  separated like `Task:`, in the message's final paragraph. `trace.log` reads it beside `Task:`,
  `Proposal:` and `Verified:` (the one reading of trailers): the key in any case, each value stripped
  and its spaces collapsed, a commit name (4 to 64 hexadecimal characters) lower case and a task id in
  its one spelling, duplicates dropped, several lines read as one. A value is a commit when it resolves
  to a commit of the repository (abbreviated or full), a task id when it has the form
  `<proposal>/<NN>`, whether or not the task file is still there (decision
  docs/decisions/2026-12-30-a-fixes-value-of-the-form-proposal-nn-is-a-task-id-whether-o.md), and anything else is kept and
  flagged as unresolved; `discipline trace` shows each commit's values, an unresolved one marked
  "(unresolved)". `discipline build commit` writes it, after the `Proposal:` trailers and before
  `Approved-by:` and `Verified:`, one line per fix task of the commit. A fix task names what it fixes in
  its front matter (`fixes:`, optional, written only when given: `discipline tasks new --fixes <ref>
  ...`), or builds an answered assumption or review question (`from:`) whose settled line says it was
  "changed from what was built": it then fixes the task that built the guess, as the checklist names it
  (no `Fixes:` line when it names none). A task building an answer where nothing was built (a blocking
  question), and one whose answer kept the guess, fix nothing (decision
  docs/decisions/2026-12-30-a-fix-task-has-fixes-in-its-front-matter-or-builds-an-answer.md). The working skill
  and the `.agents/WORKING.md` template tell people and agents to add it to a fix they commit by hand.
- **The smoke command** (docs/proposals/gate-speed.md §3.8, build step 12; decision
  docs/decisions/2026-12-14-the-smoke-command-runs-in-its-own-process-group-is-never-reu.md): `smoke` in
  `.claude/review/project.yaml` is an optional command that starts the product and checks it from
  outside (an HTTP health check after start-up, a browser script, a run of the CLI), for products with
  something to run; lint and tests stay the gate. Unset (absent, `null`, `""`, or a template
  placeholder starting with `<`), nothing changes. It is a command (a string; backticks around it
  dropped, as for `gate`) or `{"command": "<command>", "timeout": <seconds>}`; the timeout is 300 seconds
  unless set to a positive number. `discipline check` fails on any other type, a `command` that isn't a
  string, a `timeout` that isn't a positive number, or another key. Set, `discipline tasks built
  --strict` runs it after the gate passes (the `smoke` of the task's base, §6.3), and `discipline build
  commit` after the gate (the working tree's); a failure, or a run past its timeout, refuses the task
  (it stays building) or the commit (`nothing committed: the smoke command (`<command>`) fails:` or
  `didn't finish within <n> s:`, then the last 25 lines of its output, standard error included). The
  build loop treats a commit refused by it as one refused by the gate: the batch repair, told which of
  them failed (for the smoke command, to run it before it finishes); a stop after the repair names it too. Each run is timed in `runs.jsonl` as a gate run with `scope: smoke`
  (its step, its tasks, the tree it ran on), and a pass is remembered in the gate cache with scope
  `smoke` and the command, for `discipline build stamp`; `tasks built --json` carries `smoke`
  (`{passed, command, seconds, timeout, timedOut}`, null when none ran); `discipline build plan`
  passes it to the build loop as `settings.smoke`, whose builder and batch-repair prompts name it.
  Bootstrap asks for it (batch 2 question 7b) only for products with something to run, and
  /discipline:stack gives examples. Conventions built (confirmed by the maintainer 2026-12-14;
  docs/assumptions/gate-speed.md, task gate-speed/12): `smoke.timeout` is read from the object form, a
  plain string taking the default; a smoke pass is never reused (the product is started and checked
  again at the commit, unlike the gate's cached pass); `tasks built` runs it only with `--strict` (and
  with `--affected` too); it runs in a process group of its own, its standard input closed and its
  output in a temporary file (a server it starts may hold pipes open), the whole group is killed at the
  timeout, and what is left of the group is stopped when it ends (what it starts outside the group,
  such as containers or detached daemons, the command stops itself); its runs keep their `step` (verify or
  commit) in the runs log, while the affected-gate check of `Verified:` ignores them.

**What the records show: `discipline retro [--since YYYY-MM-DD] [--json]`** (docs/proposals/feedback-loop.md
§3, "Signals"; `plugins/discipline/src/discipline/signals.py`): the signals of the §3 table, computed
from the history, ledger, runs log, tasks, assumption checklists, proposals and git, never stored and
never by a model. Markdown for people, JSON (stable keys, listed in the module's docstring) for
`/discipline:retro` and `discipline report`. Each signal names what it is computed from and the action
it points at, and has a `status`: `none` (no data, with a note saying what is missing), `little` (fewer
data points than its minimum: its ratios are null) or `ok`. Trends are ISO weeks with no gaps.
`--since` keeps what happened on or after that day (UTC); coverage is always as of now. Rework counts
lines a commit without a `Task:` trailer changed or deleted that a task's commit wrote at most
`retro.reworkDays` days before (`.claude/review/project.yaml`, default 14). Conventions built
(confirmed by the maintainer 2026-12-14; docs/assumptions/feedback-loop.md#a11; docs/assumptions/feedback-loop.md#a12; docs/assumptions/feedback-loop.md#a13; docs/assumptions/feedback-loop.md#a14; docs/assumptions/feedback-loop.md#a15; docs/assumptions/feedback-loop.md#a16; docs/assumptions/feedback-loop.md#a17):
rework leaves out files under
`docs/`, `.agents/` and `.claude/review/`, where people answer and record rather than rework; a
finding rejected with a reason starting `fixer:` is rejected by the fixer, any other rejection counts as
refuted; a task is accepted when its file was first committed; cost per fixed finding and per built task
counts only what was fixed or built since that loop's first logged run.

**Time and cost per agent step** (docs/proposals/harness-independence.md §3.9, build step 2): the `cost`
signal carries `steps`, judged on its own like a signal (its `status`, `note`, `n` and `minimum`, 5
steps) from the step lines of the runs log, so `cost`'s own figures keep their meaning. Per role: the
number of steps, their seconds in total, the median and the 90th percentile (nearest rank) once the role
has 5 timed steps, the steps that failed (no result: the flakes), and the tokens and cost the runtime
reported, summed, with how many steps reported none (`noTokens`, `noCost`; null sums when none did), and
how many steps have no time (`untimed`: Claude Code's workflow runtime gives a script no clock). The
retro and the report say how many steps have no time, their time unknown, and say a median needs 5 timed
steps only for a role that has some timed steps but too few. `--since`
counts the steps started on or after that day. `discipline report` draws it in the cost section, under
the cost's charts: the median and the 90th percentile per role as bars, and a table per role. It is
nested in `cost`, not a signal of its own.

Two signals read the gate runs (docs/proposals/gate-speed.md §3.1; decision
docs/decisions/2026-12-14-gate-speed-answers-reviewers-always-know-why-code-changed.md):
- **`gates`, gate time:** the median seconds of the passing full-gate runs (a failing run stops early),
  per ISO week, and the trend: the median of the later half of those runs over the earlier half's. It
  needs 6 passing runs; at 1.25 or more it is growing, and says to act (run only the affected checks
  while building, make the gate faster). Affected-only runs are shown apart. (The 6 runs and the 1.25
  ratio: confirmed by the maintainer 2026-12-14; docs/assumptions/gate-speed.md#a6.)
- **`quality`, first-time quality per batch size:** for each batch size (the number of tasks one
  `build commit` gate committed; 1 without one), the share of tasks whose first verification gate
  passed, confirmed findings per task (fixed, or rejected by the fixer; counted for the task built
  last into the finding's unit before it was raised), the share of batch gates passing first time and
  reworked lines per task. A size's ratios need 3 tasks (its batch share 3 batches). It proposes a
  smaller batch when the current size is worse than one task at a time, and a larger one only after 10
  batches at the current size, none worse (the decision above); otherwise it says how far it is.
  "Worse" is a share 0.1 lower, or findings or reworked lines per task 25% and 0.5 higher (confirmed by the maintainer
  2026-12-14; docs/assumptions/gate-speed.md#a7; which task a finding counts against:
  #a8; a task's batch size and larger batches at size 1: #a9).

`discipline report` draws the gate time as a line over weeks, and first-time quality as bars by batch
size with a table of the counts.

One signal reads the commits' `Verified:` lines (docs/proposals/gate-speed.md §3.8):
- **`verified`, commits verified:** the commits (merges aside) from the first one carrying a
  `Verified:` line, counted as verified (it names a check), `none`, or missing (no readable line); the
  share verified (over all of them, from 5 commits), the commits per line as written, the checks named,
  the reasons given with `none`, and the counts per ISO week. The report draws the counts and the share
  as bars, the commits per line, and the weeks as lines. (The first stamped commit as the start and the
  5 commits: confirmed by the maintainer 2026-12-14; docs/assumptions/gate-speed.md, task gate-speed/11.)

One signal counts the defects that got past review (docs/proposals/harness-independence.md §3.12,
build step 4):
- **`escaped`, escaped defects:** two kinds of event, each naming the fix, what it escaped from, the
  lens where known and the days between, within the escaped-defect window, `retro.escapedDays`, 90 days
  by default (`.claude/review/project.yaml`; a whole number of days of at least 1, else 90; decision
  docs/decisions/2026-12-30-escaped-defects-have-their-own-window-retro-escapeddays-90-d.md). It is apart
  from the rework window: `retro.reworkDays` limits rework only. `discipline retro --json` reports it as
  `escapedDays` beside `reworkDays`, and `discipline report` names it on the escaped-defect chart.
  (a) A fix of reviewed lines: a commit (merges aside) carrying `Fixes:`, or whose `Task:` trailer names
  a fix task (in a commit that also names tasks that are not fix tasks, only the files the fix tasks
  own are blamed; a commit whose tasks are all fix tasks, or that has only a hand-written `Fixes:`, is
  blamed whole (decision docs/decisions/2026-12-30-only-the-files-a-batch-commit-s-fix-tasks-own-count-as-its-f.md)),
  whose changed or deleted lines (records aside, as for rework) blame to a commit the
  records show reviewed before the fix: its `Verified:` line names `review`, or a task its `Task:`
  trailer names had every lens of its units reviewed after it was built (the ledger, as `discipline
  tasks` judges it). One event per (fix, commit escaped from), with the lines, and the fix counted once
  however many commits it escaped from; its lens is unknown (a commit's review names none). Only the lines a fix changes count: a fix that only adds lines blames
  nothing (decision docs/decisions/2026-12-30-a-fix-that-only-adds-lines-blames-nothing.md).
  (b) A finding in code the same lens passed before: a confirmed defect (fixed, or rejected by the
  fixer; questions aside) whose first row records its file, its line and the tree it was raised on
  (`run`; `discipline review record` pins it, as it does the bases, so `git gc` keeps it), within the
  window after the latest real review of its (unit, lens) before it was raised (a baseline or requeue
  is none), where the tree that review passed, the unit's trees.jsonl row written with it (the same
  time), or, when it wrote none, that of the latest earlier pass of the lens that did, already held the
  line (it is not among the lines changed from the passed tree to the raised one). The
  event names the commit whose tree it is (none when the lens passed an uncommitted state) and the
  tree. The line is judged by position, so a finding about new code that points at an unchanged line
  counts (decision docs/decisions/2026-12-30-a-finding-is-placed-in-code-a-lens-passed-by-its-line-positi.md). Where the
  records can't tell, the finding is counted apart (`untold`, by why: no file and line, no raised tree
  or it is gone, no tree known for any earlier pass) and never guessed. The pinned trees are local to
  the clone (`refs/review/trees/` is never pushed), so another clone counts those findings apart too.
  Its data points are the fixes looked at and the findings placed; `escaped` counts the fixes and the
  findings that escaped, and `share` (escaped over the data points, at most 1) needs 5.
  Per lens, the events, and ISO weeks of each kind. `discipline report` draws the counts and the share as
  bars, escaped per lens, the events as a table and the weeks as lines.

**The visual report: `discipline report [--since YYYY-MM-DD] [--out PATH]`** (docs/proposals/feedback-loop.md
§3; `plugins/discipline/src/discipline/report.py`): the same data as `discipline retro --json`, written
as one self-contained HTML file, `.claude/report.html` in the repository unless `--out` says otherwise.
Charts are CSS and inline SVG written by the standard library: bars per lens, kind, area, task or step;
lines over ISO weeks with a table of the values under each; the findings funnel per lens (fixed,
refuted, rejected, questions, open); and a units × lenses grid of the review coverage, each cell the
pair's state and days since it was last reviewed. The file has no JavaScript and no external URL, and
fetches nothing. Each signal has a section with its title, its charts, one line on what it is computed
from and one on the action it points at; a signal without data says so instead of drawing a chart, and
one with too little data says that above its charts. It prints, follows the reader's light or dark
setting (`prefers-color-scheme`), and every chart is an image named by its SVG title, with the values
written next to the bars or in a table. Record text (lens names, kinds, task ids) is escaped, never
markup. `--since` is as for `retro`; a date that isn't one exits 2, an output it can't write exits 1.
`discipline init` adds `.claude/report.html` to `.gitignore` (it is regenerated from the committed
records), under the heading of the block it already writes, so a repository set up with 0.6.0 gets only
the new line.

**The retro skill: `/discipline:retro`** (docs/proposals/feedback-loop.md §3 and §Q-a 2, 4;
[`skills/retro/SKILL.md`](../plugins/discipline/skills/retro/SKILL.md), also `discipline doc retro`):
run at the end of a proposal (/discipline:working says so) or on a schedule with `/loop`. It reads
`discipline retro --json`, looks at the records behind each signal worth acting on, and writes
`docs/proposals/retro-<YYYY-MM-DD>.md`, a proposal whose every change cites its signal; accepting it
approves the changes, which are built as its tasks. It writes nothing else. A change may touch only the
project's own files (review context, overlays, project lenses and the profile's `overrides`, the gate,
`.agents/ENGINEERING.md`, `.agents/WORKING.md`, templates in `docs/`), never the plugin's, and never
loosens the fixed rules: the gate rule, tests for everything, the bar for blocking questions. A lesson
that would hold in any project is drafted in the proposal as an issue text for the maintainers; the
skill never sends it. Conventions built
(confirmed by the maintainer 2026-12-14; docs/assumptions/feedback-loop.md#a22; docs/assumptions/feedback-loop.md#a23; docs/assumptions/feedback-loop.md#a24; docs/assumptions/feedback-loop.md#a25; docs/assumptions/feedback-loop.md#a26; docs/assumptions/feedback-loop.md#a27):
no signal worth acting on means no proposal; an unanswered earlier retro proposal is updated rather
than a second one written; the period is since the last retro proposal's date; signals with too little
data drive no change; the model may invoke the skill; what is worth acting on is judged from the
skill's table of typical triggers, not fixed thresholds.

**Project overlays: `.agents/overlays/<name>.md`** (docs/proposals/feedback-loop.md §3 and §Q-a 1;
`plugins/discipline/src/discipline/overlays.py`; decision
docs/decisions/2026-12-08-the-builder-overlay-rides-in-the-plan-s-brief.md): a project's own text on top
of the plugin's, without forking it. `<name>` is a lens (built-in, or one of the profile's
`customLenses`, whether the profile turns it on or not), `builder`, or one of the plugin's skills
(a folder of `skills/` with a `SKILL.md`).
- A lens overlay: `discipline review checklist <lens>` prints the checklist, then the overlay under
  "## This project", which is how reviewers read it.
- `builder`: `discipline build plan` adds it to each task's `brief` (what the build workflow hands the
  builder, the repair builder too), and `discipline build prepare` returns the same brief.
- A skill: every skill's last line tells the agent to read `.agents/overlays/<skill>.md` if it exists
  and apply it on top.
- Overlays only add; they never remove or replace the plugin's text. Under "## This project" comes one
  line naming the file and saying the fixed rules (the gate, tests for everything, the bar for blocking
  questions) win over it, then its text without front matter; an empty overlay adds nothing.
- `discipline overlays [--json]` lists them with what each adds to. `discipline check` fails on an
  overlay named after no lens, `builder` or skill, or that isn't UTF-8 text, and warns on one over 60
  lines. Only `*.md` files count; other files in the folder are ignored.
- A custom lens may not be named `builder` or after a plugin skill (its overlay would add to both):
  the profile fails validation, and so `discipline check`, with the reserved names listed. Such names
  were valid in 0.6.0; `CHANGELOG.md` (0.7.0) says how to rename one, and (0.8.0) for `tasks`, the
  skill that release added.
- They are the project's: `/discipline:upgrade` never edits, moves or deletes them, and
  `/discipline:retro` proposes them like any other change. A project's own lessons and principles go in
  `.agents/WORKING.md` and `.agents/ENGINEERING.md`; an overlay of the `working` or `engineering` skill
  only adds to that skill's procedure.
Conventions built
(confirmed by the maintainer 2026-12-14; docs/assumptions/feedback-loop.md#a28; docs/assumptions/feedback-loop.md#a29; docs/assumptions/feedback-loop.md#a30; docs/assumptions/feedback-loop.md#a31):
where the builder overlay enters the brief, the line under the heading, which names are valid and which
files count, and how overlays and `.agents/WORKING.md` divide the work.

### 6.2 Review context: reviewers know why code changed

Reviewers always know why the code they review changed (docs/proposals/gate-speed.md §3.5; decision
docs/decisions/2026-12-14-gate-speed-answers-reviewers-always-know-why-code-changed.md, and how it is
worked out: docs/decisions/2026-12-14-review-context-is-computed-from-the-records-and-carried-by-t.md;
`plugins/discipline/src/discipline/trace.py`, `review_context`).

**`discipline review context <unit> [--json]`** prints, for the changes since the unit's last review
(the time of its latest row in `trees.jsonl`, else of its latest review in the ledger; a requeue is not
a review):
- the tasks built into the unit since then (`status: built`, the unit among their `units` or owned
  paths), newest first: id, title, the text under the task's "## Brief" (HTML comments left out), its
  acceptance entries, its proposal (title and path), and the items of every checklist in
  `docs/assumptions/` raised in that task, open or settled. When the tree the unit was reviewed at still
  exists, "since then" is what differs from that tree, not what is dated after it (work merged from a
  branch keeps its earlier dates): a task is listed when a file of the unit that changed since the review
  still holds what the task built (between the trees it started and was verified at), when it was built
  after the review into such a file, or when a listed commit names it. A task covers a file only while
  the file holds what it built (a later hand edit is not covered); a task without those trees covers its
  owned paths. When that tree is gone, the tasks built after the review's time are listed;
- for the unit's files that changed and that no listed task covers: the commits that changed one of
  them after the review (with the reviewed tree: those that left it different from the reviewed tree,
  leaving out every commit that left it as reviewed and the commits before that one, or, where no
  commit left it as reviewed (the review saw an edit never committed as such), those dated after the
  review; without it: those dated after the review), with their files, their message, and the tasks (with title and proposal) and
  proposals their `Task:` and `Proposal:` trailers name; a commit whose change was undone later is not
  listed;
- the unit's uncommitted changes no listed task covers, said to be uncommitted with no reason recorded;
- for a unit never reviewed: the proposals of the tasks (not dropped) whose paths cover the unit; no
  commits.

Only the unit's own files count, not a lens's context files. Bounded: the 10 most recent tasks and the
10 most recent such commits (of the last 200 that touched the unit), with a line saying how many older
ones are left out; briefs and commit messages cut at 60 lines. When nothing is known the text output is
empty and the command succeeds; `--json` always prints the same keys (`unit`, `reviewed`, `since`,
`tasks`, `moreTasks`, `commits`, `moreCommits`, `uncommitted`, `proposals`, `checksEdited`: §6.3). An unknown unit exits non-zero.

**In the review loop** (`workflows/review-loop.js`): `discipline review plan` adds the text to each
selected unit as `why` (a record that can't be read puts the reason there instead of failing the plan).
The reviewer's, the skeptics' (the second-opinion verifier's too) and the delta reviewer's prompts
(built by `discipline prompt` from the plan's `run.json`, §6.6) carry it under "Why this changed", for
their units. Reviewers judge the code the listed tasks built against
their intent (it does what the task asked, and nothing more) as well as through the lenses, and don't
raise the listed assumptions as questions again; skeptics refute a question that is one of them. A
change in behaviour that nothing on record explains is worth a finding, said only for a unit whose own
files changed since its last review: a unit due only because a lens, a checklist or a context file
changed (or reviewed in full with no change on record) is said to be so, with no such invitation. A unit
that took in files since its last review (its paths in the units file widened, so files it didn't cover
at its base now belong to it) has them listed by the plan as `newlyCovered`; the diff is taken against
its base without them, and the prompts present them as existing code to read in full, not as a change:
that nothing on record explains them is not a finding. Those of them also edited since the base
(`newlyCoveredChanged`) are named as a change of the unit like any other, to be explained. A unit whose
only change is the files it took in is said to be so. The delta reviewer gets the context of the units
whose findings the fixer was given.

### 6.3 The checks come from before the change

"If a change can modify the check that judges it, the check is broken" (docs/proposals/gate-speed.md
§3.8, build step 10; decision docs/decisions/2026-12-14-a-unit-is-judged-by-the-checks-of-its-base-until-its-change-.md;
`plugins/discipline/src/discipline/review.py`, "the checks come from before the change"). A change is judged by discipline's review configuration and gate commands as they were before
it; a change to them applies from the next change.

- **The checks:** the units' `lenses` and `context` in `.claude/review/units.yaml`, the settings of
  `.agents/profile.yaml` that decide its lenses (kinds, interfaces, languages, performance, ai,
  `customLenses`, `overrides`), project lens checklists (built-in checklists come from the plugin and are
  not affected), lens overlays in `.agents/overlays/`, `.agents/review-context.md`, and `gate`,
  `affectedGate` and `smoke` in `.claude/review/project.yaml` (each config read as the tree has it, its
  YAML file there else the older JSON one, and compared by value: §5). A unit's own new paths still count for
  coverage. The project's own test code is not a check: tasks add tests by design.
- **The base** of a unit: the base of a task covering it whose review is still judged by its base
  (building, or built and neither reviewed nor committed with its review done, `tasks.judged_from_base`: a
  build committed before its review is still judged by its base, one committed reviewed is not, whatever
  later edits to its units make of its review; its recorded units and those its paths cover; the one that
  started first); else the tree the
  unit was last reviewed at (`trees.jsonl`); else (never reviewed, or that tree is gone) HEAD; the working
  tree before the first commit. The base applies while the unit has a (unit, lens) pair not yet reviewed
  under its lenses and lens context; once all are, the working tree's checks apply, so a lens a change
  adds is due next and a unit never waits on checks nothing judges it by.
- **Verifying a task:** `discipline tasks built` runs the gate commands of the task's base: a task that
  edits `gate`, `affectedGate` or `smoke` is verified by the old ones. `discipline build commit` runs the
  working tree's gate and smoke command.
- **Reviewing:** `discipline review plan` reviews each unit under the lenses and lens context of its
  base, saves them with the base in `run.json` for `mark`, `diff` and `touched`, gives each selected unit
  its `checksBase` and `checksEdited`, and gives the fixer the gate commands of the base of the task that
  started first among the selected units' tasks. `discipline review checklist <lens> --unit <unit>`
  prints the checklist and the overlay from the unit's base, and `discipline review specifics [--unit
  <unit> ...]` prints `.agents/review-context.md` from there (each distinct text once, with its units);
  without `--unit`, both read the working tree. The review loop's reviewers and delta reviewer read them
  through these commands.
- **Telling reviewers:** `discipline review context <unit>` (§6.2) adds "This change edits the checks
  themselves: <files>" when a check of that unit differs between its base and the working tree (its own
  entry in units.yaml, not paths only added; the profile's lens settings; the checklists and overlays of
  its lenses; the review context; the gate commands); `--json` gives them as `checksEdited`. The review
  loop's prompts carry it, and tell reviewers that a check made weaker, or bent to let the change pass,
  is a finding.

Conventions built (confirmed by the maintainer 2026-12-14; docs/assumptions/gate-speed.md, task
gate-speed/10): `build commit` keeps the working tree's gate; units.yaml, the profile or project.yaml
absent or unreadable at the base means the working tree's (there was nothing earlier to judge by), and a
`gate` absent at the base (or still the template's placeholder) means the working tree's, while an
`affectedGate` or `smoke` absent there is absent; overlays, the review context and project checklists
absent at the base add nothing (a project checklist the base's profile names but lacks is an error); a
unit absent at the base keeps those of its lenses that units.yaml there lists.

### 6.4 Units that always need a person

Some areas get a person's look before an agent commits a change to them (docs/proposals/gate-speed.md
§3.8, build step 13; decision
docs/decisions/2026-12-14-a-commit-sets-aside-the-work-of-tasks-waiting-for-a-person-a.md;
`plugins/discipline/src/discipline/tasks.py`, `build.py`).

- **The mark:** a unit in `.claude/review/units.yaml` may set `human: true` (default false; anything
  other than true or false fails `discipline check`). The project chooses its units; bootstrap suggests
  them where the product has billing, user data, security, logging in or credentials. A mark in the
  task's base counts too (§6.3), so a task can't take the mark off its own change.
- **Waiting:** a built task whose recorded units include such a unit is verified and reviewed as usual,
  then shows as `approval` in `discipline tasks list`, `tasks plan` and `build plan` until a person
  approves it. Its paths stay claimed, the tasks depending on it wait, and `discipline check` warns
  about it. The build loop logs it once and builds on with the other tasks; it never stops for it.
- **Approving:** `discipline build approve <task> [--by <name>]` records `approved`, `approved-by` (the
  name, else git's `user.name`) and `approved-tree` (the working tree, pinned) in the task's front
  matter. The approval holds for the code of the whole working tree (the gate's code tree, records
  left out): any later code change, in any file, needs approving again; a new build of the task clears
  it. The plugin's guard denies the command to every subagent: approving is a person's act.
- **Committing:** `discipline build commit` refuses such a task without a current approval, and with
  one writes an `Approved-by:` trailer. A commit of other tasks sets the waiting work aside meanwhile
  (its files under its paths put back to HEAD's, the tree pinned first and restored after), so the gate
  runs on exactly what is committed.

Conventions built (task gate-speed/13): records under `docs/` of a waiting task go in with other
commits (confirmed by the maintainer 2026-12-14; docs/assumptions/gate-speed.md#a78); what needs approving
again (#a79); approving needs no review first (#a80); a person's own commit with the task's `Task:`
trailer ends the wait (#a81); a waiting task keeps its paths claimed (#a82); when the gate or the smoke
command fails at the commit of approved tasks, nothing is repaired and the loop stops for a person
(#a83, #a86); no subagent may approve (#a84).

### 6.5 Accepting a proposal

A person's acceptance of a proposal is recorded in it (docs/proposals/accept-to-build.md §3.1, §3.5,
build step 1; decision docs/decisions/2026-12-16-accept-to-build-a-recorded-committed-acceptance-the-build-lo.md;
`plugins/discipline/src/discipline/proposals.py`). What the build loop may slice and the check's
warnings are build step 2; the tasks guide and returning a proposal are build step 3; the loop writing
the tasks is build step 4 (`workflows/build-loop.js`, `discipline build prepare --slice` and `build
integrate --slice`, the guard's slice mode); the docs and the migration are build step 5 (README
"Accepting a proposal", CHANGELOG 0.8.0, `/discipline:upgrade`). The acceptance goes into a commit of its
own, so an accepted proposal, once committed, is all the build loop needs: a person can accept one
anywhere (a pull request, an edit on GitHub), and a recurring build-loop run (`/loop`, a scheduled run)
writes its tasks and builds them.

- **Listing:** `discipline proposals list [--json]` shows every `docs/proposals/<name>.md` but
  `TEMPLATE.md`: its status, `accepted-by`, `accepted`, `returned` with the reason (below; `returnedWhy`
  in `--json`), the number of task files under `docs/tasks/<name>/`, and whether its structure is
  complete (the empty sections otherwise).
- **Accepting:** `discipline proposals accept <name> --by <person> [--by …]` (an agent runs it only when
  a person says they accept, naming them) refuses unless the status is `proposal`, naming the status it
  has, and refuses a proposal whose structure is incomplete, naming the empty sections. Otherwise it sets
  `status: accepted`, `accepted-by` (a list) and `accepted` (today), removes `returned`, and adds a
  bullet "Accepted by <people>, <date>." at the end of "Q-a. Answers" (adding that section before
  "Built" when there is none). Every other byte of the file is kept, the comments of the fields it
  changes too. It doesn't commit: it prints the commit to make, on its own, with a `Proposal: <name>`
  trailer and an `Accepted-by: <person>` trailer per person.
- **Recommendations accepted:** the line ends " Recommendations accepted." when "Q." has a numbered
  question (`N.` at the start of a line) whose number "Q-a." doesn't mention as `QN` or within a range
  `Qa to Qb` / `Qa-Qb`, unless Q-a already says "Recommendations accepted".
- **The structure check:** the Request (a heading starting "Request"), Purpose fit, Design (a heading
  starting "3" or containing "Design") and Build steps sections must hold something besides HTML
  comments and blank lines, and Build steps at least one table row whose "Step" cell is filled (without
  a "Step" column, any cell but a leading number) or a numbered item. A missing section is empty; a
  heading inside a fenced code block is not a heading. It reads text: it catches the empty template, not
  a vague proposal.
- **Writing the tasks:** the guide `/discipline:tasks` (`discipline doc tasks`) turns an accepted
  proposal's build steps into tasks. It starts with the substance check (§3.5): the proposal says why
  it is wanted and how it serves §0, and each build step says what to build, where (a spec section, or
  files or an area of the code) and what done looks like, precisely enough for an acceptance test; what
  the spec, the decisions and the code settle counts as said. A proposal that fails as a whole gets no
  task and is returned; steps that fail alone become `--draft` tasks with the reason, the rest is
  sliced (§Q 6). It ends with `discipline tasks list --proposal <name>` and `discipline check`.
- **Returning:** `discipline proposals return <name> --reason <text> [--reason …] [--question <text> …]
  [--check substance|structure]` refuses unless the status is `accepted`, and refuses a proposal with
  task files (its failing steps become drafts instead) or without a reason. Otherwise it sets `status:
  proposal` and `returned` (today), keeps `accepted-by` and `accepted`, and adds a section "## Returned
  (<date>)" before "Built" (or at the end): "The <check> check failed:", a bullet per reason ("<section
  or build step>: <what is missing>"), then the questions, numbered. Each reason and question is put on
  one line; an earlier return's section is kept. It doesn't commit: it prints the commit to make, on its
  own, "Return <name>: <n> questions" with a `Proposal: <name>` trailer. Accepting it again removes
  `returned` and keeps the sections.
- **What the build loop may slice** (§3.2): `discipline build plan` lists in `toSlice`
  (`{proposal, file, acceptedBy}`) each proposal with `status: accepted` and no task files under
  `docs/tasks/<name>/` when all hold: `accepted-by` names someone; its file is committed as it is
  (`git status --porcelain` shows nothing for it, ignored or untracked included); its structure is
  complete; and no commit reachable from HEAD whose `Proposal:` trailer (key in any case) names it, as
  `<name>` or `docs/proposals/<name>.md`, changed a path outside the records (`docs/`, `.agents/`,
  `.claude/`). Every other accepted proposal without task files is in `skipped` (`{proposal, why}`) with
  the first condition it fails, in that order: "no accepted-by", "acceptance not committed",
  "incomplete: <the empty sections>", "has commits: <short SHAs>". Proposals with tasks, or of any other
  status, are in neither list.
- **The build loop writes the tasks** (§3.3, §3.5, §Q 5): in its Plan phase, after the answers step and
  while no batch is open, each proposal in `toSlice`, in order, gets one slicing agent (`slice:<name>`,
  the builder's agent type) that follows `/discipline:tasks`. `discipline build prepare --slice <name>`
  confines it first (refused unless the proposal is in `toSlice`): the task file `.claude/build/task.json`
  holds `slice: <name>`, `owns` (`docs/tasks/<name>/` and `docs/proposals/<name>.md`) and the tree before
  it. The guard then allows its file edits only inside those two paths (not the rest of `docs/`), and of
  the commands that change records or loop state only `discipline tasks new` and `discipline proposals
  return`, for that proposal. `discipline build integrate --slice <name> [--commit] [--failed]` ends it: it removes
  that task file and says from the repository what the slicing left, as JSON on its last line (`{proposal,
  outcome: "tasks" | "returned", tasks, drafts, reasons, questions, committed}`). With `--commit` (the
  loop passes it when `commits.by` is `agent`) it commits only the changed files under the two paths, on
  their own: "Tasks for <name>", or "Return <name>: <n> questions", each with `Proposal: <name>` and
  `Verified: none (records only)`. It refuses, committing nothing and holding nothing back, when no
  slicing of it was prepared or its task file or start tree is gone, since what the slicing changed
  can't be told. It refuses,
  committing nothing, when the slicing left neither tasks nor a return, both, task files that don't read,
  tasks of the proposal that share a path with no order between them (§6.1, "Tasks that share a path are
  ordered"; the reason names each pair and the `depends-on` that orders it), or changed files outside the two paths since it started (loop state under `.claude/review/` and
  `.claude/build/` aside), and with `--failed`; only these refusals turn the ready tasks the slicing
  wrote into drafts, so nothing is built from a half-written set. A return is logged with its reasons
  and the loop goes on with the other proposals; a slicing agent that fails or doesn't finish, a confinement
  or an `integrate --slice` that is refused, stops the loop with the reason. After the proposals, the plan runs again
  before anything is built. Each proposal is sliced at most once per run, and each `skipped` proposal is
  logged once per run with its reason. The run's record counts the slicing agents among its `agents`.
- **Warnings** (§3.4, §3.5): `discipline check` warns, never fails, on an accepted proposal without task
  files that names no one in `accepted-by`, on one in `toSlice` (waiting for its tasks), and on one with
  a `returned` date, with its reason: the first line of its latest "Returned" section (comments aside),
  followed by the section's first bullet when that line ends with ":". Proposals
  accepted before, with tasks, get none.
- **Migration** (§3.4, CHANGELOG 0.8.0): proposals accepted before, with tasks, build as before. An
  accepted proposal without tasks that is already built gets `status: built`, never `accepted-by`
  (which would let the loop slice it); one not yet built, accepted by a person, gets `accepted-by` and
  `accepted` as `discipline proposals accept` writes them, committed on its own. Projects add the
  template's two lines to their `docs/proposals/TEMPLATE.md`. The new skill `tasks` is a reserved lens
  name (§6.1, overlays): a custom lens called `tasks` fails `discipline check` until renamed
  as `CHANGELOG.md` (0.8.0) says; `/discipline:upgrade` walks through both.
- **A changed answer settled through a proposal** (docs/proposals/settle-via-proposal.md §3, chosen by
  the maintainer on 2026-12-30; `plugins/discipline/src/discipline/assumptions.py` `settle`): when a
  changed answer asks for a change too large for one task, it is written as a proposal
  (`docs/proposals/<name>.md`, `status: proposal`, citing the answer) and settled with `discipline
  assumptions settle <ref> --decision <file> --via-proposal <name>` (a name or a path). Before anything
  is written it refuses a confirmed answer (nothing to change), `--owns` (argparse makes the two
  mutually exclusive; the function refuses `owns` too) and a missing `docs/proposals/<name>.md`, each
  leaving the checklist and `docs/tasks/` unchanged. It also refuses, the same way, while a blocking
  item holds back a task still `draft` or `ready`, which the settle would free to be built from a brief
  without the answer: the message gives the `discipline tasks set <id> blocked --reason "superseded by
  docs/proposals/<name>.md (<ref>)"` that sets it aside first (or `dropped`), or the settle without
  `--via-proposal` that appends the answer to its brief. Otherwise no task is made and none is appended to
  (not even the one a blocking question held back, set aside by then), the decision's `from` is set as for any settle, and
  the Settled entry keeps ` (changed from what was built)` and ends with ` (via
  docs/proposals/<name>.md)` after the decision (and after `(task …)` when the item named one), so the
  retro still counts it as changed. The settle approves nothing: the proposal's acceptance (above)
  approves building it. The answers skill says when to use it.

### 6.6 The loops' prompts come from the CLI

One prompt per role, built by the CLI, whatever runs the agent (docs/proposals/harness-independence.md
§3.3, build step 1; decisions docs/decisions/2026-12-28-discipline-orchestrates-any-agent-cli-and-builds-no-harness.md
and docs/decisions/2026-12-28-the-loops-agents-get-their-prompts-from-discipline-prompt.md;
`plugins/discipline/src/discipline/prompt.py`).

- **`discipline prompt <role> [role arguments] [--json]`** prints the prompt of one of the loops' agents:
  `builder TASK [--where PATH]`, `repairer TASK --input FILE`, `batch-repairer TASK ... --input FILE`,
  `slicer PROPOSAL`, `answers` (the build loop); `reviewer UNIT`, `skeptic --input FILE`, `second-verifier --input
  FILE`, `fixer --input FILE`, `delta-reviewer --input FILE` (the review loop). `answers` (task
  dag-runner/04) is the step that processes the assumptions people answered: the build loop's answers step
  as a prompt, "People answered N assumption(s) in docs/assumptions/ ...", N counted when the command runs,
  as the build plan counts them, with the guide `discipline doc answers` prints in it rather than a
  pointer to it, so every agent node of the DAG runner (§6.9) gets its prompt from this command; the
  workflow's step is unchanged. `--json` prints `{role,
  prompt, hash}`, `hash` the SHA-256 of the text. An unknown role, a missing task, proposal or unit, a unit
  the review run didn't plan, and an input file that is missing, isn't a JSON object, has a field of the
  wrong type or names another review run, exit non-zero with one line saying what was wrong.
- **Its parts:** what the repository holds is read there: the task file with the builder overlay (the
  brief `discipline build plan` gives, read when the agent starts, so its front matter shows the task
  building), the loop's
  settings as `build plan` gives them, the proposal of a slicing; for the review roles, the run's plan:
  `discipline review plan` saves the selected units (with their review context, §6.2, and their checks'
  base and the checks their change edits, §6.3) and the project's settings in `run.json`, so every agent
  of a run gets the plan's settings, and prints the run's start as `run`. A plan saved while another review
  run is still in progress (the build loop's own review of a batch, §6) keeps that run's plan in `run.json`
  (`otherRuns`, while it is unfinished and started within three hours), and each review role builds its
  prompt from the plan of the run it names: the reviewer's `--run <plan.run>`, an input's `run`; with
  neither, the latest plan. What only the loop has (a failed
  check's output, the findings to verify or fix, the delta reviewer's lenses and lists) is a JSON file
  (`--input`): `{"fixing"}` (with `"widened"`, `[{path, why}]`, for the build after a widening, §6.1), `{"output"}`, `{"scope", "findings"}`, `{"findings", "assume", "waiting"}`,
  `{"units", "lenses", "fixedUnits", "built", "raised"}`, with the run it was written for (`run`).
- **In the workflows:** every agent's prompt is a pointer to run that command first and follow what it
  prints; an agent whose command fails changes nothing and says so (a reviewer or delta reviewer with a
  `no prompt:` skip, which counts as a failed review, never as a review). The inputs go in
  `.claude/build/prompts/<step>.json`, never in a shell argument: written by the bookkeeping step just
  before the agent (`resume:`, `confine:`), by the fixer itself, and for a read-only agent (a skeptic, the
  second verifier, the delta reviewer) by an `input:<step>` step before it, one more low-effort agent per
  such step. The role names are the command's agent nouns.
- **What a reviewer skips:** a first review reads every file of the unit in full, and any file it did not
  is in `skipped`; a diff review reads every change in its diff and enough around it to judge it, and
  `skipped` lists only changed files whose changes it did not all read (the unchanged parts of a changed
  file are not skips). The files a unit took in since its base (`newlyCovered`, §6.2) are read in full, as
  in a first review, and one it did not read is a skip. A unit with a skip stays unmarked, to be reviewed again (confirmed by the maintainer 2026-12-29;
  docs/decisions/2026-12-29-a-diff-review-s-skips-are-only-changed-files-whose-changes-w.md).
  The bookkeeping steps (plan, prepare, integrate, touched, record, commit, push, quota, listing
  assumptions) run their commands as before.

### 6.7 Lens selection: the lens registry

Which lenses review a project follows from its profile, `.agents/profile.yaml` (or the older `.json`, §5; docs/proposals/harness-independence.md
§3.10, build step 3; decision docs/decisions/2026-12-28-the-lens-rules-are-a-small-json-rule-language-in-a-registry.md;
`plugins/discipline/src/discipline/lenses.py`, `lenses.yaml`). `discipline lenses show` prints each lens on or
off with its reason, `apply` writes the selection into `.claude/review/units.yaml` (or the older `.json`), editing
only the `lenses` values and the units' `context` in place (§5 "Editing a file a person wrote"; a unit's
`context` left with no lens becomes `{}`), and `check` (part of
`discipline check`) fails while the two disagree.

- **The registry:** the built-in lenses and their rules are data the plugin ships, `lenses.yaml` inside the
  package: per lens its name, checklist (an agent file of the plugin), whether a refuted critical or high
  finding gets a second verifier (security and supply-chain), and its `cases`, `[{when, on, why}, ...]`: the
  first case whose rule holds decides the lens, on or off with that reason, and the last case is `"always"`.
  The order is the catalogue order (the columns of `discipline review status`). The registry is validated
  when it is read. It is YAML, read with the plugin's YAML subset (§5; docs/proposals/configs-in-yaml.md
  §3.1), its comments explaining the rule operators; it is the plugin's own file, so there is no JSON
  fallback (it was `lenses.json` before 0.9.0, with the same value).
- **Rules:** `"always"`, `{"nonEmpty": F}`, `{"notEqual": [F, VALUE]}`, `{"intersects": [F, SET]}` (SET a
  list or a set the registry names, e.g. `ui-kinds`), `{"countAbove": [F, N]}` and `{"allOf": [RULE, ...]}`,
  over the profile's `kinds`, `interfaces`, `languages`, `ai` (lists) and `performance` (one value). A rule
  with an unknown field or operator, a field of the wrong type, a value the field doesn't allow, or any other
  shape is refused, naming the lens. A built-in reason may name the profile's values (`{languages}`,
  `{languages.count}`, `{performance.about}`, `{kinds&ui-kinds}`).
- **The built-in rules:** security, behaviour, tests, architecture, duplication, simplicity and supply-chain
  always; performance unless it is `minor`; contracts with an interface; ai with a mode; localisation with
  more than one language and a kind that shows users text (web-app, mobile-app, desktop-app, internal-tool,
  static-site).
- **The project's lenses and rules:** `customLenses` adds lenses of the project's own after the built-in
  ones, `{name: {checklist, why, secondOpinion?, when?}}`; one without `when` is on while it is declared,
  one with `when` while its rule holds, and is otherwise off with `custom: <why> (its rule does not hold)`.
  `overrides.rules`, `{lens: {when, why}}`, replaces a built-in lens's rule: on with `project rule: <why>`,
  off with `project rule: <why> (its rule does not hold)`. `overrides.add` and `overrides.remove` turn a
  lens on or off by hand and win over every rule. Reasons the project writes are shown as written.
  `overrides.rules` takes built-in lenses only: naming a custom lens there is refused, saying to set
  `customLenses.<name>.when` instead. Both keys stay until docs/proposals/project-owned-lenses.md replaces
  them with lenses the project owns (decision
  docs/decisions/2026-12-30-overrides-rules-stays-built-in-only-until-project-owned-lens.md).

### 6.8 Harness independence: the boundary, and what phase 1 built

**The boundary** (docs/proposals/harness-independence.md §3.1; §0, non-goals; decision
docs/decisions/2026-12-28-discipline-orchestrates-any-agent-cli-and-builds-no-harness.md): discipline
orchestrates and verifies; harnesses act. A harness is an agent's loop with its tools, context and
permissions (Claude Code, Codex, Copilot, Pi, ...). discipline never implements one: it calls no model
API, runs no agent's tool loop, and its control flow depends on no one harness's runtime once the runner
of the later phases replaces the workflows. What it owns is the order of the steps, the records, the
checks that decide when a step is done, the prompts and the evidence. A change that would call a model
or drive an agent's tools from the CLI is outside the product, whatever it saves.

**Where things stand:** phases 1 and 2 are built. Phase 2 (docs/proposals/dag-runner.md, §6.9) is the
DAG runner in the CLI (`discipline run build|review`), its Claude Code adapter, a worktree and branch per
run with claims and delivery by merge, the pipeline files and `discipline run status` with an ETA
(decision docs/decisions/2026-12-31-runs-get-their-own-worktrees-in-phase-2-and-the-runner-needs.md:
runs get their own worktrees already in this phase, and the runner needs no sandbox). The JS workflows
(`plugins/discipline/workflows/build-loop.js`, `review-loop.js`, on Claude Code's workflow runtime) stay
the default until phase 3's benchmark compares them with the runner (harness-independence §Q-a 3):
`/discipline:build-loop` and `/discipline:review-loop` run them, and Claude Code is the only harness
either runs on so far. Phase 5 (docs/proposals/node-worktrees-and-delivery.md, built ahead of phase 4: decision
docs/decisions/2027-01-01-phases-5-8-are-built-before-phase-4-which-waits-for-the-pilo.md) adds to the runner a pinned worktree for every read-only node, checkpoints for writing nodes, and
delivery by proposal branch and squash, by rebase gated per commit, and by pull or merge request on GitHub
and GitLab with merge queues, chosen in the `delivery:` settings after detecting, then asking (§6.9
"Delivery, in one view"); its live runs against real GitHub and GitLab repositories are its last step, still
to come. The benchmark, the adapters for Copilot and Pi, `AGENTS.md` and `.discipline/` as the method's
home, the retro's triggers and autonomy, starting on acceptance, and then the adapters for Codex and
Antigravity are later phases, each a proposal of its own, in that order (harness-independence §7).

**What phase 1 built** (tasks harness-independence/01 to 04), the groundwork every later phase needs,
in the CLI and its records, so it holds whatever runs the agents:
- **One prompt per role** (§6.6, task 01): `discipline prompt <role>` builds every role's prompt in both
  loops; the workflows' role agents run it and follow what it prints, so a later runner gives the same text.
- **Evidence per agent step** (§6.1, "What the loops record" and "Time and cost per agent step", task
  02): a `kind: step` line in `runs.jsonl` per agent, with its role (the prompt command's), the hash of
  the prompt it was given, its inputs as references and its result; `discipline retro` (`cost.steps`)
  and `discipline report` show time and cost per role. Under Claude Code's workflow runtime a step has
  no time, tokens or cost (unknown, never estimated): the runner of phase 2 times its own nodes, and
  the adapters report what their harness does.
- **The lens registry** (§6.7, task 03): the built-in lenses' rules are data (`lenses.yaml`), which a
  project extends (`customLenses` with `when`) or overrides (`overrides.rules`); `discipline lenses show`
  explains each lens as before.
- **Escaped defects** (§6.1, "`Fixes:` on a fix" and "`escaped`", task 04): a `Fixes:` trailer marks a
  fix, `discipline build commit` writes it for a fix task, and `discipline retro` counts the fixes of
  reviewed lines and the findings in code the same lens passed before; `discipline report` draws them.

Together they are the baseline the later phases are measured against: the step lines give the runner's
ETA its durations and the benchmark its cost per role, the prompt hash ties each step to the exact text
it got from the CLI, and the escaped-defect signal shows whether a change of runner or model lets more
through the review.

### 6.9 The DAG runner (phase 2)

docs/proposals/dag-runner.md, harness-independence phase 2 (tasks dag-runner/01 to 11): the build and
review loops run as a graph in the CLI, inside the boundary of §6.8 (no model API, no tool loop:
harnesses are started through their command lines). The JS workflows stay the default until phase 3's
benchmark; decision docs/decisions/2026-12-31-runs-get-their-own-worktrees-in-phase-2-and-the-runner-needs.md
settled the two points that changed the accepted harness-independence design (a worktree per run now, no
sandbox). In one view, each part described below:
- **The commands** ("The run commands", "Run status and the ETA", "Pipeline files"): `discipline run
  build|review` start a run, detached unless `--foreground`; `discipline run status [RUN] [--watch]
  [--json]` follows runs; `run stop`, `run resume`, `run deliver` and `run doctor` stop one resumably,
  continue it, retry its delivery and probe the runners; `discipline pipelines show|init|diff` show,
  write and compare the pipeline files.
- **The graph** ("The graph", "Run state"): typed nodes, edges from data and `depends-on`, growth bounded
  per expansion kind, path locks, an event log per run and resume from it.
- **Runners and roles** ("Runners", "The Claude Code adapter", "Roles to runners"): one adapter contract,
  the Claude Code adapter and a fake runner for tests, roles mapped to runners in `runners:`, and a role
  its runner can't meet refused before anything starts.
- **Permissions** (below).
- **Worktrees and delivery** ("Delivery, in one view", "Run worktrees, claims and delivery"): a worktree and
  branch per run, claims in git's common directory, each gated commit delivered to the target, one at a time:
  by merge unless the `delivery:` settings choose a proposal branch, a squash, a rebase or a pull or merge
  request (phase 5); read-only nodes on pinned worktrees, and checkpoints of writing nodes that didn't finish.
- **Pipeline files** ("Pipeline files"): `.discipline/pipelines/build.yaml` and `review.yaml`, a full copy
  of what runs, with fixed rules no copy can drop.
- **What runs** ("The executor", "The build pipeline", "The review pipeline"): the workflows' control flow
  as programs of steps, at parity with them.
- **Progress and ETA** ("Run status and the ETA"): nodes, cost, stalls and an ETA range from earlier runs.
- **Evidence** ("The executor", §6.1 "Time and cost per agent step"): each agent node's `kind: step` line
  with its time, tokens, cost and billing from the runner, and the run's `kind: run` line with the
  pipeline's hash, the runner mapping and the totals; `discipline retro` and `discipline report` read them
  as before, and the report has a section of the runs.

#### Permissions and interactive sessions (the proposal's §3.3, §3.5; §Q-a 3)

- **Agents run with their harness's full permissions** wherever discipline runs (Claude Code's
  `--dangerously-skip-permissions`). discipline doesn't detect, declare or require a sandbox: the limits
  are whatever the environment sets, so on a machine with no sandbox an agent can do whatever the user
  running it can. The read-only roles also get the harness's tool limits (`--disallowedTools`) and keep
  the post-hoc checks (`review touched`, the pinned trees); the plugin's hooks still apply as an extra.
- **The runner never pushes** unless `commits.push` is `agent`, and never forces.
- **In a session**, `/discipline:build-loop` and `/discipline:review-loop` stay on the workflows until
  phase 3. `discipline run` is the way to run the loops outside Claude Code, or several at once (each run
  in its own worktree); any harness that runs shell commands can start a run and follow it with
  `discipline run status`.

#### The graph (task dag-runner/01, `graph.py`)

- **Nodes** have an id, a kind (`command`, `agent`, `review`, `commit`, `deliver`, `approval`), inputs
  (a JSON-able mapping), resources (path locks: a task's owned paths, or `**` for a step over the run's
  whole working tree), an idle limit, a ceiling and a retry policy (data here; the runner enforces
  them), an optional task, and a state: waiting, ready, running, done, failed, blocked or stopped.
- **Edges** are dependencies: a node is ready once all its predecessors are done, and blocked, with the
  reason ("after X, which failed"), once one failed or is blocked. A stopped node (its run stopped) is
  left to run after a resume. A task's `depends-on` becomes edges from the last nodes of the
  dependency's sub-graph to the first nodes of the task's; a dependency with no nodes in the graph (done
  before the run) adds none.
- **Growth:** a finished node (done or failed) may add nodes and edges as an expansion of a named kind
  (repair, delta, ...), also as part of finishing, in one change. Every kind has a bound given to the
  graph (`repair: 1`, `maxDelta` delta passes); a kind with no bound is refused. The bound counts the
  parent's own expansions of the kind plus those of the kind along the chain of expansions that added
  the parent, so a repair can't add a repair of its own and the graph stays finite. An expansion counts
  once however many nodes it adds. (Counting along the chain, expansions rather than nodes, and refusing
  an unbounded kind.) An edge that
  would close a cycle, or that gives a started node a new predecessor, is refused; every refused change
  leaves the graph as it was.
- **The scheduler** (`Graph.ready`, pure, no clock: times are passed in): the ready nodes, in the order
  they were added, whose resources overlap no running node's nor another chosen one's (`tasks.overlaps`,
  as for `owns`: equal paths, or one a folder of the other), within the concurrency of their kind. A
  kind with no concurrency given runs one node at a time.
- **Reuse:** a node whose kind and inputs hash (canonical JSON, SHA-256) to those of a done node in the
  same run takes that node's result instead of running, as the gate cache does; a failed node's result
  is never reused. (The kind in the hash, and reuse within a run only.)

#### Run state (task dag-runner/01, `runs.py`)

- **Where:** `.discipline/runs/<run>/` in the primary worktree (the first entry of `git worktree list
  --porcelain`), so every worktree finds every run; outside a git repository nothing is written. A run
  id sorts by time: `YYYYMMDD-HHMMSS-<4 hex>` (UTC), unique in the folder.
- **`run.json`:** the run's id, creation time, scope, target, branch, worktree, pid and settings,
  written whole and atomically.
- **`events.jsonl`:** append-only, one JSON object per line with `event` and `at`: `run-started`;
  `added` (the nodes, each with its kind, inputs, resources, limits, task and parents, the edges into
  nodes already there, and the expansion that added them); `linked` (edges between existing nodes, a
  task's `depends-on`); `started` (with the snapshot the node's worktree started from); `heartbeat`;
  `finished` (state, result, reason, and when known the duration, tokens and cost; `reused` naming the
  node whose result it took; the expansion it makes as it ends, in the same line); `node-stopped`;
  `run-stopped` (the reason and what a person does next). A change the graph refuses records nothing.
- **`prompts/<hash>.txt`:** each agent node's prompt, by its SHA-256 (`prompt.prompt_hash`).
- **Resume:** the graph is rebuilt from the events alone. A node that started and has no finished event
  (or was stopped) is ready again, its recorded snapshot kept for the caller to reset its worktree to,
  as `build prepare --resume` does; finished nodes keep their results and never run again. A line that
  doesn't parse (a crash mid-write) is skipped, never an error, and the next event starts on a line of
  its own; an event that doesn't apply to the graph rebuilt so far is skipped too. Recorded growth is
  not checked against the expansion bounds again (the graph accepted it when it happened), so a resume
  with other bounds, or none, rebuilds the same graph; the bounds a resume is given limit only the
  growth after it.
- **Listing:** every run folder, oldest first, with its `run.json` and its last event.

#### Runners (task dag-runner/02, `runners.py`)

- **The contract:** an agent node calls `run(role, prompt, schema, cwd, model, limits)` on a runner and
  gets `{result, usage, events}`, and with them the `ending` and its `reason` in a line: `result` the parsed, schema-valid answer or
  none; `usage` `{seconds, tokens {input, output, cache}, costUsd, model, billing}`, unknown values null,
  never estimated, and over nudged attempts a sum that is unknown when any attempt's is; `events` what
  happened (started, output seen, edited, stalled, nudged, ended). An adapter implements one attempt in
  one session and declares its capabilities as data (schema enforcement, read-only tools, resume, token
  and cost reporting); a registry maps runner names to their classes, so capabilities are read without
  starting a runner. The first adapter for a real harness is Claude Code's (below).
- **Endings,** one classification for every adapter, in this order: a limit (`idle`, `ceiling`,
  `budget`); a schema-valid answer (`ok`), even when the harness also reports a failure, and even after a
  permission denial the agent worked around, which its reason names; a permission denial with no such answer (`permission-denied`, the
  tool and its input named, never nudged); a failure the harness reports (`error`); else no valid result: prose (often a question), a parse error, or an answer the schema
  refuses. (The order, a valid answer before a reported failure.) No valid result gets up to two nudges in the same session when the
  runner can resume: "No one can answer: build your recommendation and report it as an assumption." for
  prose, the parse or schema error otherwise; after them, or at once when the runner can't resume, the
  node ends as a `flake`; once the step's cost reaches its budget it ends as `budget` instead of being
  nudged. The exit code never
  decides; the checks after the node do.
- **The validator** checks answers against the role's JSON schema for the subset the loops' schemas
  use: `type` (a name or a list of names), `required`, `properties`, `items`, `enum` and `pattern`; other
  keywords are not checked. An answer is the JSON printed alone or in one fenced block.
- **Liveness:** a harness runs in a process group of its own, its prompt on standard input. It is
  stalled when its idle limit passes with no new output and no CPU time gained by its process tree (`ps
  -A -o pid=,ppid=,time=`, read every few seconds; a four-minute gate run is activity). CPU time is
  compared with what each process had at the last activity, and a process new since then counts all of
  its time, so slow work adds up although `ps` counts whole seconds. A stalled node, or one past its ceiling, has its process group ended:
  TERM, then KILL after a grace period. Process-tree CPU time is enough to tell a working harness from a
  stalled one with the 10-minute default; streamed output (`--output-format stream-json`) is not needed,
  and would count as output if an adapter used it (checked with real child processes; the live check of a
  harness is task 03's).
- **The ceiling** of a node kind is 3 x the 90th percentile (nearest rank) of the durations of earlier
  `kind: step` lines in `runs.jsonl` whose role is the kind, with a fallback of 60 minutes while fewer
  than five have a duration (the timed steps, percentile and minimum the `steps` signal reports, read with
  the same functions; a p90 of 0 also falls back) (the kind matched by the step's role). Defaults: idle 10 minutes, ceiling 3 x p90, fallback 60 minutes, two
  nudges; the project settings' `run:` sets the first three (below, "Roles to runners").
- **The fake runner** (`fake`) plays a script per role (a JSON list of steps, `{role: [steps]}`, given in
  code or in the file `DISCIPLINE_FAKE_SCRIPT` names), in order across calls and nudges: `answer` (that
  result, printed as JSON), `prose` (that text), `silent` (past the idle limit, simulated: it ends as
  `idle` at once), `deny` (a tool
  refused), `fail` (a harness failure) and `edit` (files written or deleted in the node's directory, then
  the next step), each with an optional `usage`. A role with no step left fails. It is refused, with one
  line saying why, unless `DISCIPLINE_FAKE_RUNNER=1` is set, which only tests set. It declares every
  capability, so the loops' scenarios can map every role to it.

#### The Claude Code adapter (task dag-runner/03, `runner_claude.py`)

- **The runner `claude-code`** runs `claude -p --output-format json --json-schema <the role's schema>
  --agent <the role's agent> --plugin-dir <this plugin's folder> [--model M]
  --dangerously-skip-permissions` in the node's directory, the prompt on standard input (never in an
  argument), supervised as every runner is (liveness, ceiling). `--model` is passed only when a model is
  set, `--json-schema` only when the role has a schema. The plugin's folder is the one the CLI finds its
  files in (`DISCIPLINE_PLUGIN_ROOT`, the checkout, the wheel's bundled files); one Claude Code can't
  load as a plugin (no `.claude-plugin/plugin.json` or no `hooks/`) ends the attempt as an `error`
  naming it and `DISCIPLINE_PLUGIN_ROOT`, before claude starts. Agents get Claude Code's full permissions; the
  limits are whatever the environment sets (§Q-a 3 of the proposal).
- **Roles and agents:** the read-only roles (reviewer, skeptic, second-verifier, delta-reviewer) run as
  `discipline:review-reader` and add `--disallowedTools Edit Write MultiEdit NotebookEdit`; the plugin's
  hooks still apply as an extra. The writing roles get the agent the workflows give them: builder,
  repairer, batch-repairer and slicer `discipline:builder`; fixer and answers no `--agent`. A role in
  neither list ends as an `error` naming it, before anything runs.
- **Reading the output:** the one JSON object claude prints. `structured_output` is the answer; when it
  is null, `result` is read as the answer's text (so a question in prose, or an answer the harness's own
  schema check refused, is nudged). `is_error`, or a subtype starting with `error`, is a failure the
  harness reports (`error`, its `terminal_reason` and `result` in the reason); the subtype
  `error_max_budget_usd` is the `budget` limit; `permission_denials` names each tool and its input
  in the ending's reason (`permission-denied` when no schema-valid answer came after them, docs/assumptions/dag-runner.md#a93); no JSON at all is an `error` with the end of
  standard error, unless a limit ended the run. `session_id` is the session a nudge resumes (`--resume
  <session_id>`, the nudge on standard input).
- **Usage:** the cost is `total_cost_usd`; the tokens are `usage`'s input and output tokens, and as cache
  its cache-creation plus cache-read tokens; the model is the `modelUsage` entry that cost the most; the seconds are the run's own
  time. What claude doesn't report stays null.
- **The environment:** every `claude -p` the runner starts gets the environment the run has, less the
  variables that would point it at another checkout (the `GIT_*` a hook exports and
  `CLAUDE_PROJECT_DIR`, as for command nodes). The login reaches every agent node as it reaches the
  workflow's one: a long-lived token in the environment (`CLAUDE_CODE_OAUTH_TOKEN`, from `claude
  setup-token`), or the credentials under `HOME` (or `CLAUDE_CONFIG_DIR`), wherever `HOME` is. No TTY is
  needed: each attempt's standard input, output and error are pipes and it runs in a session of its own,
  so a foreground run (`--foreground --json`) works in a container with standard input from `/dev/null`.
- **Billing:** what the environment says Claude Code bills to, in Claude Code's own order of
  credentials: `api` for a cloud provider (`CLAUDE_CODE_USE_BEDROCK`, `CLAUDE_CODE_USE_VERTEX`,
  `CLAUDE_CODE_USE_FOUNDRY`) or for `ANTHROPIC_API_KEY`; `subscription` for a login token
  (`CLAUDE_CODE_OAUTH_TOKEN`), unless the project's `.claude/settings.json` or `settings.local.json` sets
  an `apiKeyHelper`, which Claude Code takes before the token: then the token tells nothing (the user's
  settings under `HOME` aren't read); a gateway's `ANTHROPIC_AUTH_TOKEN`, which Claude Code takes before both,
  tells nothing. When the
  environment doesn't tell (a gateway, a key helper, or a login stored under `HOME`, which discipline
  doesn't read), `runners.claude-code.billing` in the project settings when it is one of `api`, `subscription`,
  `unknown` (below, "Roles to runners"), otherwise `unknown`. The cost is `total_cost_usd` whatever the
  billing: the API list-price equivalent, not what a subscription is charged.
- **Capabilities:** schema enforcement, read-only tools, resume, tokens and cost. A missing `claude`
  executable is an `error` ending that names it.
- **Recorded outputs:** `tests/runner_cases/claude-code/` holds real outputs of `claude -p` (claude
  2.1.358): success, a read-only agent's answer, a permission denial, a schema failure, a prose
  question, the nudge that resumed it, an error, the harness's budget spent, and a timeout's (empty)
  partial output; each file says what it is and which claude it came from, and the tests replay them,
  also through a stub `claude` on `PATH`.
- **Checked headless** (claude 2.1.358, 2026-12-31): `--agent <plugin agent> --plugin-dir <plugin>`
  applies the agent's tool list (the review reader has no Write tool) and the plugin's hooks see the
  agent's type (the builder guard refused a Write outside the task's paths, reported in
  `permission_denials`), as in an interactive session.
- **The live suite** (`tests/live/`) runs the adapter for real only when `DISCIPLINE_LIVE=1`: a writing
  role edits a file in a temporary repository, a read-only role is refused an edit, a schema answer.
  `make test` never reaches it: test discovery does not descend into that folder.

#### Roles to runners (task dag-runner/04, `runners.py`, `config.py`)

- **The mapping** is `runners:` in the project settings (`.claude/review/project.yaml`, or the older
  `.json`, §5): `default: {runner, model?, billing?}`, `roles: {<role>: {runner, model?, effort?}}`, and
  `<runner>: {billing}` for a runner's own billing (the key the Claude Code adapter reads). The roles are
  `discipline prompt`'s (§6.6), `answers` included; the runners are the registry's (`claude-code`, and
  `fake` in tests). With no `runners:` every role runs on `claude-code` with its default model.
- **Resolving a role** gives its runner, model, effort and billing: its entry in `roles`, else
  `default`, else `claude-code`. A role's entry without a model takes the default's when it names the
  default's runner, and none otherwise;
  the billing is `runners.<runner>.billing`, else the default's for a role on the default's runner. A value of the wrong type is
  passed over (the check reports it).
- **Refused at plan time,** before any node starts, with one line per role naming the role, the runner
  and what is missing: a runner that doesn't exist, one refused here (the fake runner outside tests), and
  a capability the role needs that its runner doesn't declare: schema enforcement for every role, and
  read-only tools for the read-only roles (reviewer, skeptic, second-verifier, delta-reviewer).
- **`run:`** in the same file sets the liveness limits: `idle` (minutes), `ceilingFactor` (the multiple
  of a node kind's p90) and `ceilingFallback` (minutes); a value missing or not a positive number is its
  default (idle 10, factor 3, fallback 60).
- **`discipline check`** reports, as problems: a wrong type in `runners:` or `run:` (with its file and
  line, as for every setting; an unknown key is a warning), and under "runners" a runner or role the
  mapping names that doesn't exist and every role, mapped or left to the default, that its runner can't
  meet.
- **The answers role:** `discipline prompt answers` (§6.6).

#### Pipeline files (task dag-runner/05, `pipelines.py`)

- **The files:** `.discipline/pipelines/build.yaml` and `review.yaml` in the project, else the plugin's
  defaults, `src/discipline/pipelines/build.yaml` and `review.yaml` (package data: the wheel takes the
  whole `src/discipline/` folder, as it does `lenses.yaml`), read with the YAML subset of §5. A missing
  file means the default, and the command says so. Each has `version: 1`, then `stages`, a list of
  mappings in the loops' order (dag-runner §3.4), every stage with a comment saying what it does:
  - build: `answers, slice, pending, plan, build, verify, repair, review, commit, batch-repair, deliver,
    push, record`; review: `plan, review, verify, second-verify, touched, fix, delta, record`;
  - every stage has `kind`, `concurrency` (steps at once) and `idle` (minutes); the stages an agent does
    have `role` and `readOnly` (build: `answers` answers, `slice` slicer, `build` builder, `repair`
    repairer, `batch-repair` batch-repairer; review: `review` reviewer, `verify` skeptic, `second-verify`
    second-verifier, `fix` fixer, `delta` delta-reviewer); the bounds are `repairs: 1` (repair,
    batch-repair) and `maxDelta: 2` (delta); the build `plan` has `maxTasks`, `batch {tasks, lines?}` and
    `proposals: accepted` (as `slice` has), the review `plan` `maxUnits: 8`; the reviewers, skeptics and
    second verifiers run 8 at once, as the review loop runs one per unit;
  - the build `deliver` stage may have the keys of the `delivery:` settings ("Run worktrees, claims and
    delivery"), with the same values; the default has none of them, so without a `delivery:` block the
    pipeline, and its hash, are phase 2's.
- **The hash** of a pipeline is the SHA-256 of its canonical JSON (keys sorted, no spaces), for the run's
  evidence line.
- **The fixed rules,** checked by `discipline check` and when a run starts, each broken one refused in a
  line naming the file and the line: an unknown `version` or stage `kind`; a stage twice; a stage missing
  that isn't optional (only `answers` and `push`, which runs only when `commits.push` is `agent`, may be
  dropped), a missing `verify` saying "the full gate must run before a commit"; a stage before one it
  depends on (`commit` before `verify` or `review` among them; stages that don't depend on each other,
  such as `slice` and `pending`, may be reordered); a value of the wrong type (`concurrency` and the
  build `plan`'s numbers whole numbers of at least 1, the bounds of at least 0, `idle` a positive
  number, the `deliver` stage's keys the `delivery:` settings' values); a stage's `role` other than its kind's, or a role on a stage the CLI does; a writing role
  (builder, repairer, batch-repairer, fixer, slicer, answers) marked read-only, or a read-only one given
  write; `proposals` other than `accepted`; and a role its runner can't do (task 04's resolution,
  "Roles to runners"). A key the pipeline doesn't read is a warning, and one starting with `_` a comment.
  (Requiring every non-optional stage, the stage-to-role pairs, and `proposals: accepted` as how a file
  could build an unaccepted proposal.)
  `discipline check` also warns (never fails) for each value of a project copy that the default fills
  from the build settings (below) and that differs from those settings now, naming `discipline pipelines
  diff --default <name>`: a run reads the copy, so a later change to `build.maxTasks`, `build.batch`,
  `build.concurrency` or a key of `delivery:` doesn't reach it.
- **`discipline pipelines show [build|review]`** prints each pipeline in effect (both without a name),
  where it came from and its hash, then the file and any broken rule; exit 1 when a rule is broken.
- **`discipline pipelines init`** writes the defaults into `.discipline/pipelines/`, comments kept,
  filled from the project settings: `build.maxTasks` and `build.batch` into the build `plan`,
  `build.concurrency` into `build`, `verify` and `repair`, each key `delivery:` gives into `deliver`; a
  malformed setting leaves the default. The
  review pipeline's limits are the review loop's defaults, as the settings have none yet. A file that exists is kept, and init says
  so.
- **`discipline pipelines diff --default [build|review]`** prints a unified diff of the project's copy
  against the current default filled from the project settings, so a copy `init` wrote shows no
  difference until someone tunes it;
  with no copy it says the default is in effect. Exit 0.
- **`discipline init`** (task dag-runner/11; the proposal's §3.6, §3.7) does what `discipline pipelines
  init` does, after copying the templates, so a new repository's files are filled from the template
  `project.yaml` it just copied: each
  pipeline file written, one that exists kept and named with the `pipelines diff --default` command that
  shows how it differs, nothing written in a dry run. The pipeline files are committed. It adds
  `.discipline/runs/` and `.discipline/worktrees/` to `.gitignore` under a heading of their own, after
  the review loop's block, adding only the lines that are missing and keeping every line already there.
  In a repository set up earlier, `/discipline:upgrade` runs `discipline init` (or `discipline pipelines
  init` and adds the two lines); the gate cache's move needs nothing.

#### Delivery, in one view (phase 5; docs/proposals/node-worktrees-and-delivery.md, task 08)

How a run's gated work reaches the target branch, in plain words; each part is specified in "Run worktrees,
claims and delivery" below, where the rules are.
- **The settings:** `delivery: {target, unit, via, integrate, queue, autoMerge, forge}` in the project settings.
  With no `delivery:` block a run does exactly what phase 2 did: each gated commit is merged into the branch the
  runs were started from (a fast-forward, or a merge commit gated on its own tree). Nothing changes for a project
  until it writes the block (§Q-a 1): `/discipline:upgrade` asks and writes it, bootstrap does for a new one.
- **The modes:**

  | Setting | What happens | For |
  |---|---|---|
  | `unit: run`, `via: merge` (no block) | each gated batch merged into the target as it is made | projects that release on tags, or by hand |
  | `integrate: rebase` | the run's commits rebased onto the target, each gated again on its new tree before the target moves, the old-to-new map recorded | a linear history with every commit gated |
  | `unit: proposal` | batches land on `discipline/proposal/<name>`; the target gets the proposal only once its last task is done | projects where unfinished work must not reach the target |
  | `unit: proposal`, `integrate: squash` | that landing as one gated commit with every task's trailers, each task's tree pinned | one commit per feature in the history |
  | `via: pr` | the branch pushed and a pull request (GitHub, `gh`) or merge request (GitLab, `glab`) opened or updated, its body written from the records; the run never moves the target | projects where every commit on the target ships |
  | `autoMerge: true` | the request set to merge itself once its required checks pass | teams that let CI decide |
  | `queue: merge-queue` | with `autoMerge`, the request enters GitHub's merge queue or GitLab's merge train | targets protected by a queue |

  A person merges a pull or merge request unless `autoMerge` is on (§Q-a 2). Combinations that can't work are
  `discipline check` problems, one line each.
- **Pushing follows `commits.push`** (§Q-a 3, 8): a run pushes only when the project lets agents push
  (`commits.push: agent`), never forced, and the default branch only when `commits.pushDefault` allows it. `via:
  pr` pushes a branch, so it needs `commits.push: agent`, and pushes only the runner's own `discipline/` branches,
  never the target or the remote's default branch. Who pushes is a project's setting, never a rule of the method.
- **Node worktrees and checkpoints:** every read-only node (reviewer, skeptic, second verifier, delta reviewer)
  works in a worktree of its own pinned at what it reviews, so an edit it makes never reaches the run; a writing
  node that doesn't finish leaves its files as a tree under `refs/discipline/checkpoints/`, never a commit, and
  its repair or a resume starts from it.
- **Detect, then ask:** `discipline delivery detect` reads the project's CI and says whether it deploys on every
  push to the target, releases on tags, or can't tell; bootstrap and `/discipline:upgrade` show that and ask
  "Does every commit on <target> reach users?" only when it can't tell. Every commit ships: `unit: proposal`,
  `via: pr`; tags ship: `unit: run`, `via: merge`; no answer: the safe side, `unit: proposal`, `via: pr`.
- **This repository** keeps phase 2's delivery, no `delivery:` block (`unit: run`, `via: merge`: it releases on
  tags; §Q-a 8), with `commits.push: user` as its setting.

#### Run worktrees, claims and delivery (task dag-runner/06, `worktrees.py`)

What lets several runs go at once (the proposal's §3.6; decision
docs/decisions/2026-12-31-runs-get-their-own-worktrees-in-phase-2-and-the-runner-needs.md). The runner
(tasks 07 to 09) calls these; nothing else starts them.
- **A run's worktree and branch:** `discipline/run/<run>`, made from the target branch's head (by default
  the branch the primary worktree has checked out) and checked out in `.discipline/worktrees/<run>/` of
  the primary worktree. That folder holds a `.gitignore` of `*`, so run worktrees never show in the
  person's `git status`, whatever the project's `.gitignore` says. A run id is letters, digits, `.`, `_` and `-`; a run whose worktree or
  branch exists already is refused.
- **`worktreeSetup`:** an optional command in the project settings (`.claude/review/project.yaml`; a
  string or null, anything else a `discipline check` problem; backticks dropped, a `<...>` placeholder is none), run in the new run
  worktree first, with the settings as the target has them. A failing setup stops the run with its
  output (the last 40 lines) and removes the worktree and branch again, as nothing was built there.
- **Task worktrees** for `build.concurrency` > 1 are made from the run's worktree by `discipline build
  prepare <task> --worktree` run there, so they start from the run's commit.
- **Claims** in `<git common dir>/discipline/claims/`, shared by every worktree: one file per claimed
  task, unit and owned-path lock (`<kind>-<key, URL-quoted>.json`, a long key by its hash), naming its
  run, its process (the pid and its start time) and when it was made, created with `O_CREAT|O_EXCL`. A
  task is claimed with locks on its owned paths, all or none; a path lock is in the way of another run's
  when the paths overlap (equal, or one a folder of the other). Every change to the claims happens under
  an exclusive `flock` on the folder's `.mutex`, so finding a lapsed claim and taking its place is one
  step. A claim lapses when its process is gone, checked by pid and start time (from `/proc/<pid>/stat`
  on Linux, else `ps -o lstart=`), so a reused pid doesn't keep it; a claim file that can't be read (a
  write cut short) is none. A run's own claim made by a process that is gone is taken over by the
  run's new process (a resumed run). Claims are released when the run finishes or stops.
- **Plans leave out other runs' claims:** `build plan` and `tasks plan` leave out the tasks another live
  run claimed ("run R is building it"), the tasks whose paths overlap its path locks ("its paths overlap
  those of run R") and the tasks in units it reviews ("run R is reviewing U"); `build plan` tags a
  review-pending task whose units another run claimed as `reviewing`, as for a live review run;
  `review plan` leaves out the units another live run claimed, and the open findings carried in them
  (they are that run's to fix), and lists them as `claimed` (`{unit, run}`, with `open`, the number of
  carried findings held back, when there are any), a key it prints only when there are any. The run a command works for is `DISCIPLINE_RUN`, set
  by the runner for the commands it starts; its own claims are not left out, and a person's command
  (none set) leaves out every live run's. With no claims the plans are what they were.
- **Locks:** one holder at a time across runs and worktrees, `<git common dir>/discipline/locks/<name>.json`,
  lapsing as claims do; a holder waits while another live process holds it. Delivery holds `delivery`.
- **Delivery by merge,** under the delivery lock (waited for up to `build.deliveryWait` minutes, 30 when
  unset, then the delivery waits: docs/assumptions/dag-runner.md#a46, decided 2027-01-01), from the run's branch to a target
  branch:
  - the run's work is in the target already: nothing to do (`up to date`);
  - the target hasn't moved (its head is an ancestor of the run's): it is fast-forwarded to the run's
    commit; no gate runs, as that commit was gated when the run made it;
  - it has: the target is merged (`--no-ff`) into a temporary worktree at the run's commit, the full gate
    (`discipline gate`) runs on exactly that tree, and the merge is committed as "Deliver run <run>: merge
    <target> into its work" with `Verified: gate` (`gate (cached)` when the gate cache had a pass on that
    code), worked out from the gate that ran, as `build commit` does; the smoke command doesn't run there. The gate's own line in the runs
    log goes in with the merge. The run's branch then moves to the merge commit, by fast-forward in its
    worktree, so its next batch builds on it; then the target is fast-forwarded to it. The temporary worktree is
    removed whatever happens;
  - a target checked out in a worktree is fast-forwarded with `git merge --ff-only` there, which keeps a
    person's uncommitted changes that don't conflict; when git refuses (they would be overwritten), the
    delivery waits and nothing is lost; a target not checked out has its ref moved only if it is still
    where the delivery found it, else the delivery waits;
  - a merge that conflicts (the files named), or whose gate fails (its output's end), stops delivery for
    that run; the target is never touched and the run's branch keeps the work.
  Each outcome (`delivered`, `waiting`, `stopped`, with how, the commit and the reason) goes into the
  run's `run.json` as `delivery`, for a retry. Nothing is pushed or forced. Squash, rebase and pull or merge
  requests are below.
- **The `delivery:` settings** (phase 5, docs/proposals/node-worktrees-and-delivery.md §3.1, task 01): `delivery:
  {target, unit, via, integrate, queue, autoMerge, forge}` in the project settings, each key optional, absent meaning
  phase 2's behaviour above: `target` the branch the primary worktree has checked out, `unit: run` (or
  `proposal`), `via: merge` (or `pr`), `integrate: merge` (or `rebase`, `squash`), `queue: local` (or
  `merge-queue`), `autoMerge: false` (or `true`), and `forge` (`github` or `gitlab`, no default: the forge of a
  remote whose host is neither github.com nor gitlab.com, read only by pull and merge requests below, task 04);
  `target` a branch name, a string that isn't empty. The
  schema refuses any other value, and a key it doesn't know, as a `discipline check` problem (section
  `delivery`; the readers fall back on phase 2's value). `discipline check` also refuses, one line each, the
  combinations that can't work: `queue: merge-queue` without `via: pr`, `integrate: squash` without `unit:
  proposal` (squash lands a proposal's branch; assumed 2027-01-01, not confirmed;
  docs/assumptions/node-worktrees-and-delivery.md#a17), and `via: pr` in a repository with no
  git remote (`git remote` lists none; outside a repository too). It warns when `delivery.unit` and
  `commits.granularity` disagree (`unit: proposal` with `granularity: task`, or `unit: run` with
  `granularity: proposal`), naming both: `delivery.unit` decides, and when `queue: merge-queue` with `via: pr` has
  `autoMerge` off ("Merge queues" below). Nothing is checked without a `delivery:`
  block, nor the granularity when it gives no `unit`. The build pipeline's `deliver` stage is filled from these settings
  ("Pipeline files").
- **Proposal branches and their landing** (`unit: proposal`; node-worktrees-and-delivery §3.2, task 02,
  `worktrees.start_on_proposal`, `land_proposal`; the build pipeline reads `unit` and `integrate` from its
  `deliver` stage):
  - a build run builds one proposal: with `unit: proposal` a run that doesn't name exactly one with
    `--proposal` stops after its first plan, building nothing, saying so (assumed 2027-01-01, not confirmed;
    docs/assumptions/node-worktrees-and-delivery.md#a6). Before that plan the run is put on
    `discipline/proposal/<name>`, made from the target's head when it doesn't exist: the run's branch, while
    it has nothing of its own, is moved to the proposal branch's tip (a fast-forward, or `git reset --keep`
    when the target moved past the branch's start), so a later run builds on the proposal's earlier tasks
    (assumed 2027-01-01, not confirmed; docs/assumptions/node-worktrees-and-delivery.md#a7). The branch is
    written into the run's `run.json` (`proposalBranch`), and every delivery of the run (its batches, its
    record, `discipline run deliver`) goes there by the delivery above, gated as there; nothing is pushed
    after a batch, as the target didn't move;
  - at the run's end, after its record, the proposal lands on the target once its last task is done: every
    task file of the proposal on its branch is `built` with a commit carrying its `Task:` trailer between
    the target and the branch's tip, or `dropped`, or `built` on the target already (assumed 2027-01-01, not
    confirmed; docs/assumptions/node-worktrees-and-delivery.md#a8). Until then nothing changes, and the run
    says which tasks it waits for;
  - `integrate: squash`: first each task's committed tree (the tree of the newest commit with its `Task:`
    trailer) is pinned as `refs/discipline/tasks/<proposal>/<NN>` (a ref to the tree itself); then, in a
    temporary worktree at the target, `git merge --squash` of the branch, each task file's `built-tree` set
    to its pinned tree (so `discipline trace` and the ledger still show each task's own diff), the full gate
    on exactly that tree, and one commit titled with the proposal's title, listing its tasks, with every
    task's `Task:` trailer, `Proposal: <name>`, each `Fixes:` and `Approved-by:` its tasks' commits carried,
    and `Verified:` from the gate that ran. The target then moves as a delivery moves it (fast-forward in the
    worktree that has it, or compare-and-swap of its ref), never forced: a target that moved meanwhile
    leaves the delivery `waiting`; a conflict or a failing gate stops it (`stopped`), the run stopping with
    "the landing of <name> stopped"; either way the target and the proposal branch are untouched.
    `integrate: merge` lands the branch as a run's is delivered (fast-forward, or a gated merge);
    `integrate: rebase` lands it as a run's is delivered by rebase (below), the branch's batches having gone
    there by merge; `squashed` is then the branch's tip before the rebase, which holds the runs' work;
  - once landed, the proposal branch is deleted locally (kept, with why, while a worktree has it checked
    out or it moved), and on the target's remote (`branch.<target>.remote`, else `origin`) with `git push
    --delete` only when `commits.push` is `agent` and the remote has it; the landing is pushed as a batch is
    (`build push`, when agents push). The outcome goes into `run.json` as `delivery` (and the landed tip as
    `squashed`), and the run's result as `landed`.
- **Delivery by rebase** (`integrate: rebase`, offered, never a default; node-worktrees-and-delivery §3.3, §Q-a 4,
  task 03, `worktrees.deliver(..., integrate)`; the build pipeline passes the `deliver` stage's `integrate` with
  `unit: run`, and the mode goes into `run.json` as `integrate`, so `discipline run deliver` retries it):
  - a target that hasn't moved is fast-forwarded, as by merge, with no gate; one that has: in a temporary
    worktree at the run's commit, `git rebase <target>` (merge commits left out, and a commit whose change the
    target has already dropped, as git does), then each rebased commit, oldest first, checked out and gated by
    the full gate on exactly its tree (the gate cache skips a tree that passed before); only when every one
    passes does the target move to the last, as a delivery moves it (fast-forward in the worktree that has it,
    or compare-and-swap), never forced. There is no merge commit;
  - a conflict (the files and the commit named), or a commit whose gate fails ("commit <n> of <m>", its output's
    end), stops the delivery (`stopped`); a target that moved meanwhile makes it wait (`waiting`): either way the
    target is untouched and the run's branch is as it was, as the rebase happened in the temporary worktree,
    which is removed whatever happens;
  - delivered, the run's branch follows to the rebased commits (`git reset --keep` in its worktree, which keeps
    uncommitted changes; elsewhere its ref moved only from where it was), so its next batch builds on them; when
    git refuses, `branchKept` says why (assumed 2027-01-01, not confirmed; docs/assumptions/node-worktrees-and-delivery.md#a10);
  - the outcome carries `gates` (each commit, the commit it was, its subject, the seconds its gate took and its
    `Verified:` value, `gate (cached)` when the cache had it), `gateSeconds` (their sum), `rewrites` and
    `dropped`; the build run's log says "delivered to <target> (rebase), <n> commits gated in <s> s (<each>)",
    and its result lists the gates with each delivery (and with the landing);
  - **the rewrite map:** once the target moved, each old-to-new pair is appended to `<git common
    dir>/discipline/rewrites.jsonl` (`{old, new, run, target, at}`, a line each) and to the run's `run.json`
    (`rewrites`, every pair of its deliveries). The pairs are read with `git log`, not from a `post-rewrite`
    hook (docs/decisions/2027-01-01-the-rewrite-map-pairs-a-rebase-s-commits-from-git-log.md): the commits
    replayed and those made, paired in order by what a rebase keeps (author, author date, message); a dropped
    commit pairs with none;
  - **its readers:** a commit ID that is gone is looked up there (`worktrees.rewritten`: a full or abbreviated
    ID of at least 4 hexadecimal digits naming one entry, followed through later rewrites to a commit the
    repository has): a task's `base` (read as the commit the map leads to wherever a task is read, with
    `discipline trace` showing both, "Base: `<new>`, rebased from `<old>`"), a `Fixes:` value (kind `commit`,
    shown "(rebased as <new>)"), and so `discipline trace`. An ID that resolves is never looked up, and no git
    command runs unless the map names it. Ledger trees, snapshot bases and pinned task trees are trees, which a
    rebase doesn't rewrite. The rebased commits keep their messages, `Verified:` included: each was gated again
    on its new tree. The gate time per commit is in the run's log and result, and `discipline run status` shows
    it (`gates`, "Run status and the ETA" below).
- **Delivery as a pull or merge request** (`via: pr`; node-worktrees-and-delivery §3.4, §Q-a 2, 3, 7, 8, task 04,
  `forge.py`; the build pipeline reads `via` and `autoMerge` from its `deliver` stage): the target is never moved
  by the run; a person, or the forge, merges.
  - **Pushing follows `commits.push`:** `via: pr` pushes a branch, so it needs `commits.push: agent` (and the
    pipeline's `push` stage); without it the run stops after its first plan, building nothing, saying "`delivery.via`
    is pr, which pushes the run's branch: it needs `commits.push: agent`". Only the runner's own `discipline/`
    branches are pushed, never the target nor the remote's default branch (`refs/remotes/<remote>/HEAD`), as
    `refs/heads/<b>:refs/heads/<b>`, never forced (a remote branch that moved elsewhere stops the request). The
    remote is the target's (`branch.<target>.remote`), else `origin`, else the only one.
  - **The forge** is chosen from the host of that remote's configured URL (`remote.<name>.url`, as written: an
    `insteadOf` rewrite doesn't change it): `github.com` is GitHub, through `gh`; `gitlab.com` GitLab, through
    `glab`; any other host reads `delivery.forge` (`github` or `gitlab`) from the project settings, and without it
    the request stops: "the remote ... is neither github.com nor gitlab.com: set `delivery.forge` to github or
    gitlab". The tools run with the person's login (`gh auth login`, `GH_TOKEN`; `glab auth login`), never a prompt.
  - **`unit: run`:** after each batch commit, and at the run's end after its record commit, a `request` node (a
    `deliver` node) pushes the run's branch, then finds the open request from it into the target (`gh pr list
    --head --base --state open`, `glab mr list --source-branch --target-branch`), edits it (`gh pr edit --title
    --body-file`, `glab mr update --title --description`) or creates it (`gh pr create --base --head --title
    --body-file`, `glab mr create ... --yes`). No local delivery happens; a run that committed no task opens none.
    The run's branch isn't in the target until the request merges, so its worktree is kept ("not delivered").
  - **`unit: proposal`:** each batch is delivered to the proposal's branch as above, then that branch is pushed and
    its request created or edited; the request is a draft (`--draft`) until the proposal's last task is done (the
    landing's readiness, "Proposal branches and their landing"), then marked ready (`gh pr ready`, `glab mr update
    --ready`). At the run's end the record goes to the proposal's branch and the request is updated again; there is
    no local landing: the forge merges with `integrate`'s method.
  - **The title and body** are written from the records by a template (`forge.title`, `forge.body`), no agent
    writing any of it: the title is the proposal's title, a run's one task as "<id>: <title>", else "Run <run>:
    <ids>"; the body names the run or proposal and its branches, what a draft still waits for, then the tasks (the
    `Task:` trailers of the branch's commits past the target, each with its task file's title and its brief's
    first line), this run's review outcome (findings found, fixed, rejected and open, questions, assumptions),
    the assumptions built for those tasks (their `docs/assumptions/` items naming the task), the gate that ran
    (each commit's `Verified:`), and the run's cost and time.
  - **Who merges** (§Q-a 2): a person, unless `delivery.autoMerge: true`: then a ready request is set to merge
    itself once its required checks pass (`gh pr merge --auto --merge|--squash|--rebase`, `glab mr merge
    --auto-merge --yes [--squash|--rebase]`, by `integrate`). A draft never is.
  - **Its state** is read when the request node ends (`gh pr view --json
    number,url,state,isDraft,mergeStateStatus,statusCheckRollup,autoMergeRequest`, `glab mr view --output json`):
    open, merged or closed, draft or not, checks passing, failing, pending or none, and whether it merges itself;
    it goes into `run.json` as `request` and the run's result as `request`. The run doesn't wait for CI: it ends
    "delivered as pull request #N (open, checks pending) <url>" (a merge request `!N`), exit 0 when nothing else is
    left. A request that can't be made (no remote, the forge unknown, the push refused, the tool missing or
    failing) stops the run with "the request stopped: <why>", the commit staying on its branch.
  - **Checked** (`gh` 2.108, 2027-01-01): the flags of `gh pr create`, `list`, `edit`, `ready`, `merge` and `view`,
    and the JSON fields above. `glab`'s flags are from its documentation, not yet run **(verify, step 9's live
    run)**. The tests use fake `gh` and `glab` executables that record their arguments.
- **Merge queues** (`queue: merge-queue`; node-worktrees-and-delivery §3.4, §Q-a 6, 7, task 05, `forge.auto_merge`):
  a request enters the target's merge queue through auto-merge, discipline queueing nothing itself. `delivery.queue`
  is read from the project settings by the request node.
  - **GitHub:** with `autoMerge: true`, `gh pr merge <N> --auto` without a method flag: when the target's protection
    requires the merge queue, GitHub adds the pull request to the queue once its required checks pass (at once when
    they have), and the queue's own settings choose the merge method, so `integrate` doesn't apply.
  - **GitLab:** the project's merge trains are its merge queue: the same `glab mr merge <N> --auto-merge --yes
    [--squash|--rebase]` as without a queue; with merge trains on, auto-merge (or a merge) adds the merge request to
    the train. `glab` has no flag of its own for a train.
  - **Without `autoMerge`** nothing enqueues the request: a person adds it to the queue (or train), and `discipline
    check` warns, naming the file: "`delivery.queue` in <file> is merge-queue but `delivery.autoMerge` is off: a
    run's pull or merge request then waits for a person to add it to the merge queue (GitLab: the merge train)". A
    merge queue with `via: merge` (stated or by default) is refused, one line (above).
  - The request's body says which: it enters the queue once its checks pass, or a person adds it.
  - **The project's CI** must run for the queue too, or the queue waits on checks that never come: on GitHub a
    workflow that gives the required checks also runs `on: merge_group` (a CI other than GitHub Actions runs on
    pushes to the `gh-readonly-queue/<target>/` branches the queue makes); on GitLab the jobs run in merge train
    pipelines (merged results pipelines, `$CI_MERGE_REQUEST_EVENT_TYPE` `merge_train`). discipline doesn't check a
    project's CI files for it.
- **Node worktrees and checkpoints** (node-worktrees-and-delivery §3.5, §Q-a 5, task 06; `worktrees.pin_nodes`,
  `unpin_nodes`, `checkpoint`, `restore_checkpoint`, `prune_checkpoints`):
  - **Read-only nodes** (reviewer, skeptic, second verifier, delta reviewer), for every runner: before them a
    `pin` step makes each a detached worktree of its own in `.discipline/worktrees/.nodes/<run>/<node>`, from
    the run's worktree at its HEAD, its files then set to the run's worktree's as they are (uncommitted changes,
    new and deleted files; its index left at HEAD, so `git diff` there shows what the run's shows), the review
    plan (`.claude/review/run.json`) copied in, and `worktreeSetup` run there. The agent runs in it (its prompt is
    still rendered in the run's worktree). After them an `unpin` step (which runs even past a spent budget)
    compares each worktree with its tree once set up (so what the setup made isn't the node's), then removes it:
    an edit never reaches the run's worktree or branch. A node that edited fails that step, naming it and its
    files; its files count as `review touched`'s do (nothing fixed or marked, the units failed); a delta reviewer
    that edited fails the delta review, the units staying unmarked (assumed 2027-01-02, not confirmed;
    docs/assumptions/node-worktrees-and-delivery.md#a30). A node whose worktree can't be made (its setup failing)
    doesn't run, and counts as a reader that failed (assumed 2027-01-02, not confirmed;
    docs/assumptions/node-worktrees-and-delivery.md#a29). A run's removal (`finish`) removes what its nodes left.
  - **Writing nodes** (builder, repairer, batch repairer, fixer, slicer, answers) stay in the run's worktree, or a
    task worktree when `build.concurrency` > 1.
  - **Checkpoints:** a writing node that ends other than ok (a stall, its ceiling, a failure) gets a `checkpoint`
    step: the tree of its worktree's files (ignored ones aside), written by `git write-tree` on a temporary index
    (never a commit; no branch moves, the worktree's index is left alone), stored as
    `refs/discipline/checkpoints/<run>/<node>` (the node id as one ref component: letters, digits, `_` and `-`,
    with the start of its hash after it when it had other characters), named in the run's `run.json`
    (`checkpoints`: {node: ref}) and its result (`checkpoints`). A node a crash or `run stop` left running gets its
    checkpoint when the run is resumed, from the files it left, before the resume resets its directory to where
    it started, which it still does (assumed 2027-01-02, not confirmed;
    docs/assumptions/node-worktrees-and-delivery.md#a28).
  - **The repair starts from it:** a builder that ended other than ok, when the pipeline allows a repair, is
    taken as a builder that didn't finish (its problems say it stopped and its work is in the tree): the task is
    integrated and verified, and its one repair starts from the checkpoint (restored into the run's worktree for
    a task built in place; a task worktree's work comes in with `build integrate`), where before the run stopped
    at once (assumed 2027-01-02, not confirmed; docs/assumptions/node-worktrees-and-delivery.md#a27).
    `restore_checkpoint` writes only inside `.discipline/worktrees/` or `.claude/build/worktrees/`, never a
    person's checkout.
  - **Pruning:** `discipline build cleanup` and a run's removal delete the checkpoints written more than 14 days
    ago, read from a record beside each (`<git common dir>/discipline/checkpoints/<run>/<node>.json`: when and
    why); one whose record is gone is kept (assumed 2027-01-02, not confirmed;
    docs/assumptions/node-worktrees-and-delivery.md#a31).
  - **Checked** (2027-01-01): `gh pr merge --help` (gh 2.108: "When targeting a branch that requires a merge queue,
    no merge strategy is required. If required checks have not yet passed, auto-merge will be enabled. If required
    checks have passed, the pull request will be added to the merge queue"); GitHub's "Managing a merge queue" (CI
    must use the `merge_group` event); GitLab's merge trains documentation (Merge or Set to auto-merge adds a merge
    request to the train) and `glab mr merge`'s generated documentation (its flags). Not yet run against a real
    queue or train **(verify, step 9's live run)**.
- **Detect, then ask** (node-worktrees-and-delivery §3.6, §Q-a 1, task 07; `delivery.py`): `discipline delivery detect
  [--target BRANCH] [--json]` reads the CI files it knows, GitHub Actions (`.github/workflows/*.yml`, `*.yaml`) first,
  then GitLab CI (`.gitlab-ci.yml`), and says one of "deploys on every push to <target>", "releases on tags" or
  "can't tell", each finding with its file and line, and the `delivery:` block that follows: every commit ships,
  `unit: proposal`, `via: pr`; tags ship, `unit: run`, `via: merge`; can't tell, none, and the question "Does every
  commit on <target> reach users?". It writes nothing and exits 0 whatever it finds (2 on a bad argument).
  - **The target:** `--target`, else `delivery.target`, else the branch checked out in the primary worktree, else
    the default branch.
  - **Deploys:** a workflow or job counts when it has an `environment:`, uses an action or runs a command known to
    deploy or publish (`npm publish`, `gh release create`, `kubectl apply`, a command with the word deploy, ...), or
    its job, workflow or file name says deploy, release, publish or ship; in GitLab also a `deploy`-like stage or
    the `pages` job. One that runs on pushes but deploys nothing it recognises is listed as `ci` and not counted
    (assumed 2027-01-02, not confirmed; docs/assumptions/node-worktrees-and-delivery.md#a32).
  - **GitHub triggers:** `push` with no filter, or a `branches` filter matching the target (the last matching
    pattern decides, `!` negating) or a `branches-ignore` that doesn't, is a push to the target; `push` with only
    `tags` filters, and `release`, are tags; `workflow_run` with `branches` matching the target is a push. Other
    events (`workflow_dispatch`, `schedule`, `pull_request`) are neither.
  - **GitLab jobs** (hidden `.` jobs and the reserved keys skipped; `when: manual` jobs and rules not counted):
    `rules` with an `if` comparing `$CI_COMMIT_BRANCH` or `$CI_COMMIT_REF_NAME` to the target (`==` a string,
    `=~` a regex, or `$CI_DEFAULT_BRANCH` when the target is the default branch), or a rule with no `if`, is a
    push; `$CI_COMMIT_TAG` is tags; `only` (or `only: refs`) naming the target, `branches` or `tags` likewise,
    `except` taking them away; a job with neither `rules` nor `only` runs on every pipeline, pushes and tags.
  - **The verdict:** a push finding makes it "deploys on every push"; else a tags finding "releases on tags",
    unless a CI file it doesn't read is there (CircleCI, Jenkins, Travis, Azure Pipelines, Bitbucket, Drone,
    Buildkite, Woodpecker, Cloud Build): then "can't tell", naming it, as that one may deploy on push (assumed 2027-01-02, not confirmed; docs/assumptions/node-worktrees-and-delivery.md#a33); else
    "can't tell" with why (no CI file it knows, or nothing it read deploys).
  - **The file format:** CI files are read as a tolerant outline (mappings, lists, scalars and their lines by
    indentation; block scalars and flow lists kept; what it doesn't understand skipped, never an error), not by
    the strict config reader, which refuses their YAML on purpose.
  - **JSON:** `{target, verdict (push | tags | unknown), says, reason, findings: [{kind (push | tags | ci), file, line,
    what}], read, unread, delivery ({unit, via} or null), question ("" unless it can't tell)}`.
  - **Bootstrap and `/discipline:upgrade`** run it and show what it found; they ask the question only when it
    can't tell, else show the block it gives to be confirmed or corrected, and write `delivery:` only with the
    person's answer; no answer writes `unit: proposal`, `via: pr` with a YAML comment saying why. Where `via: pr`
    can't work (no `commits.push: agent`, or no git remote) they say so and offer agents pushing or `unit:
    proposal`, `via: merge` (assumed 2027-01-02, not confirmed; docs/assumptions/node-worktrees-and-delivery.md#a34). An existing project with no `delivery:` keeps phase 2's behaviour until upgrade
    asks (§Q-a 1), and upgrade never changes a block that is there unasked.
- **Checked** (git 2.39, 2027-01-01, against real repositories in the tests): `git rebase` in a detached worktree
  leaves every branch where it was (with `-c rebase.updateRefs=false`); a conflict stops it with a non-zero exit,
  the unmerged files listed and `REBASE_HEAD` naming the commit; the rebased commits keep their author, author
  date and message; after `git reflog expire --expire=now --all` and `git gc --prune=now` the old commits are gone.
- **Checked** (git 2.39, 2027-01-01, against real repositories in the tests): a ref may point at a tree
  (`git update-ref` with a tree's ID; `git cat-file -t` reads it as a tree, and `git diff` between two such
  refs gives a task's own diff); `git merge --squash` stages the branch's changes onto a target that moved
  since the branch was made, and reports a conflict with a non-zero exit and the unmerged files.
- **Checked** (git 2.x, 2026-12-31, against real repositories in the tests): `git merge --ff-only` in a
  worktree with uncommitted changes to other files fast-forwards and keeps them, untracked files
  included; with uncommitted changes to a file the fast-forward changes, it refuses and changes nothing.
- **The end of a run:** its claims are released; its worktree and branch are removed when the branch is
  in the target (with `unit: proposal`: in its proposal branch, or in the tip that landed) and the worktree
  holds nothing uncommitted, and kept otherwise, with the reason in `run.json` as `kept`.
- **The gate cache** is in git's common directory (§6.1), so a pass counts in every worktree.

#### The executor (task dag-runner/07, `run.py`)

Runs a pipeline's program as a graph (the proposal's §3.2, §3.3); the run commands (below) start it,
stop it and resume it.
- **The program** of a pipeline yields its steps one at a time, or several that may run at once, and
  gets each step's outcome back: a command's exit status, output and last JSON line, an agent's answer
  (none when it gave none). Every decision is the program's, read from what the CLI's commands answered.
- **Steps are nodes:** the first is added, every later one grows from a finished node under the bounds
  the pipeline gives the graph: rounds (one per `build plan`) and steps per round, generous so they only
  keep a broken program finite, and the one repair, the one widening and the one batch repair a task or
  batch gets. A step past its bound is refused by the graph and stops the run. A node whose own step
  fails (a command exiting non-zero, an agent with no valid answer) ends as `failed`; nothing is added
  after it in advance, so a failure blocks no other step.
- **Command nodes** run the CLI's command (`python -m discipline ...`, one or more as `&&` runs them) in
  the run's worktree, in a process group of their own, supervised for their idle limit and ceiling, with
  `DISCIPLINE_RUN` set to the run; the gate runs inside them as a subprocess. They run in a process of
  their own rather than as calls in the runner's, because the CLI's modules bind their paths to the
  repository they are imported in (decision
  docs/decisions/2026-12-31-the-runner-s-command-nodes-run-the-cli-in-the-run-s-worktree.md). A step may
  write the input file of the agent after it first, as the workflows' bookkeeping steps do.
- **Agent nodes** take their prompt from `discipline prompt <role> ... --json` in the run's worktree (what
  `prompt.render` gives there), keep it as the run's `prompts/<hash>.txt`, and call the role's runner
  (its resolution, "Roles to runners") in the node's directory, with the role's schema and limits: the
  pipeline stage's `idle`, and the ceiling from earlier runs' step lines. A task's claim (its id and
  owned paths) is taken before the step that starts it; another run's claim fails that step.
- **Snapshots:** each node starts from a snapshot of its directory (its files, tracked and untracked, as a
  git tree written through a temporary index, the worktree's own index left alone).
- **Resume:** the graph is rebuilt from the events, the program runs again from its start, and every step
  whose node finished is answered from its recorded result without running; a node that started and
  didn't finish has its directory reset to its snapshot (only inside the run's worktree) and runs again.
  The run's claims are taken again by the resuming process.
- **Budgets:** steps run, minutes since the run started, dollars the agents cost; once one is spent the
  program is told, stops what it was doing and still writes its record.
- **Evidence** (§6.1, "Time and cost per agent step"): each agent node's `kind: step` line, with its
  role, label, model, prompt hash, inputs as references and result as the workflows give them, now with
  its start, seconds, tokens (input plus output; cache tokens left out), cost and billing from the
  runner. The bookkeeping commands
  have no step line: their durations are in the run's events. The run's `kind: run` line is `build record`'s, with `runner: dag`,
  the run's id (`dagRun`), the pipeline's hash, the runner mapping, why it stopped and the totals
  (nodes, agents, seconds, tokens, cost); written once, also after a resume.

#### The build pipeline (task dag-runner/07, `run_build.py`)

The build loop's control flow (`workflows/build-loop.js`) as the build pipeline's program, at parity with
it: the same commands in the same order, the same stops and the same words (the proposal's §3.4).
- **Starting:** the pipeline in effect is checked against its fixed rules (the project's copy, else the
  default filled from the settings) and every role its stages name against the runner mapping; either
  refusal starts nothing. Then the run's folder, its worktree and branch from the target (with
  `worktreeSetup`), and the program. The pipeline's hash and the runner mapping go into `run.json`.
- **The stages:** the answers (agent `answers`, when the stage is there and people answered something
  new); the slicing of accepted proposals without tasks; the review and commit of tasks built earlier;
  `build plan` (with `--batch` for the open batch, `--max` when the run is given a concurrency,
  `--proposal` when it is scoped to proposals, the usage limits); per task its claim, `build prepare`
  (in a task worktree of the run's worktree when several are built at once), agent `builder`, `build
  integrate`, `tasks built --strict` (with `--affected` in a batch), one `repairer` and one widening
  (`build widen`); when the batch closes, the review stage, then `build commit` (`--reviewed` with the
  review on) with the one batch repair (`build repair`, agent `batch-repairer`), `build reopen` when it
  still fails, the delivery, and `build push` when `commits.push` is `agent` (and the `push` stage is
  there); at the end the record. Options as the workflow's arguments: `maxTasks`, `concurrency`,
  `review` (off: commits without `--reviewed`), `stopAt`, `stopAt5h`, and the run's `target`, `budget`
  and `proposals` (its scope).
- **The review stage** (task dag-runner/08) is the review pipeline below, over the units the batch changed
  (and, after the batch repair, those the repair changed too): a `review` node, and the review's steps grown
  from it. A review that reviewed every unit (it didn't abort, stop at the usage limit or leave a unit
  failed) lets `build commit --reviewed` follow; one that didn't stops the run with "the review of <tasks>
  did not complete; nothing committed" (after the batch repair: "the review of the batch repair did not
  complete"), the batch verified and uncommitted in the run's worktree, as the workflow stops. A batch that
  changed no reviewed unit starts no review. The result lists each review (`reviews`: its units, what it
  reviewed and marked, its failed units, its counts); the review's lines in the run's log are prefixed
  `review:`. The review's agents are its own run's in the runs log (`review record` logs them), so the build's
  `kind: run` line counts only its own, as the build loop's leaves out the review loop it calls. The review
  pipeline's roles are checked against the runner mapping when the run starts, with the review on. Its
  agents run at the build stage's agent concurrency (concurrency is per node kind).
- **Delivery** follows every commit on the run branch (a batch's, a slicing's): delivered, the run goes
  on; waiting, the run goes on building on its branch and doesn't push; stopped (a conflict, a failing
  gate on the merge), the run stops, the target untouched. The push runs in the worktree that has the target checked out,
  after a delivery.
- **The record** is written into the run's worktree; when agents commit and nothing else is uncommitted
  there, it is committed on its own ("Record run <run>", `Verified: none (records only)`) and delivered,
  so the worktree can go; otherwise it stays beside the uncommitted work. When the user commits, the run's work stays uncommitted in
  its worktree, which is kept with the reason.
- **The end:** the run's claims are released, its worktree and branch removed when delivered and clean,
  else kept with the reason; the last event is `run-stopped` with the reason, what a person does next
  and `done: true`.

#### The review pipeline (task dag-runner/08, `run_review.py`)

The review loop's control flow (`workflows/review-loop.js`) as the review pipeline's program, at parity with
it: the same commands in the same order, the same outcomes and the same words (the proposal's §3.4; §6.1
here). It is the build pipeline's review stage (above) and a run of its own (`run_review.start`, `resume`;
the `discipline run review` command is task 09's).
- **The steps:** `review plan` (`--max-units`, from the options or the pipeline's `plan` stage, `--unit`,
  `--lens`, the usage limits); the plan's units claimed for the run (`worktrees.claim_units`; a unit another
  run claimed meanwhile is not reviewed and counts as failed) and released when the review ends; one
  read-only reviewer per unit (`discipline prompt reviewer <unit> --run <plan.run>`), all at once; one
  skeptic per unit with findings, and one for the open findings carried from earlier runs that no verifier
  confirmed (`verify:carried`), asked once more (`verify-again:`) for the findings it gave no verdict on;
  the second verifier (`verify2:`, once more as `verify2-again:`) for refuted critical or high findings in the
  plan's second-opinion lenses only; `review touched` over the reviewed units; the fixer; a delta review of
  each fix pass, up to `maxDelta` (the option, else the pipeline's `delta` stage); then `review record`,
  `review mark` (`--no-advance` when a fix was not delta-reviewed or the read-only phases wrote) and `review
  status`, in one command step. Every classification is the workflow's: what is confirmed, refuted,
  disputed, flaky, open, put off, built on its recommendation (assumed), a question for people, and when a
  unit is failed or partial and stays unmarked.
- **Inputs:** the skeptic's, the second verifier's, the fixer's and the delta reviewer's `--input` files are
  written by the executor right before the agent, under `.claude/build/prompts/<step>.json` with the
  plan's `run` in them (§6.6), never by an extra agent, so there is no `input:` step; no two steps of one
  review share a file. The outcomes file `review record` reads (`.claude/review/outcomes.tmp.json`) is
  written the same way and removed after.
- **Read-only agents** (reviewer, skeptic, second verifier, delta reviewer) hold no path lock, so they run at
  once up to the agent concurrency; the fixer holds the whole tree. Each runs in a detached worktree of its
  own, made by a `pin` step before it and checked and removed by an `unpin` step after it ("Node worktrees and
  checkpoints" above). A read-only agent that writes a file is found by that check (and, in the run's worktree,
  by `review touched`): nothing is fixed or marked, the findings stay open, and the review counts as incomplete
  (§6.1). A fixer that ends other than ok leaves its work as a checkpoint.
- **The graph's bounds:** every step grows from the review's plan node; each delta review is a `delta`
  expansion, bounded by `maxDelta` (at least 1, as the first fix is always delta-reviewed), so the graph
  refuses a pass past it.
- **Evidence:** the review's agent steps are its `kind: step` lines, with seconds, tokens, cost and billing
  (the executor's step lines), handed to `review record`, which logs the review's `kind: run` line as
  before. Its `agents` count the agent nodes of the review; the workflow's bookkeeping agents (plan,
  touched, the input steps, record) are commands here and are not counted. The step's result is the workflow's word (`no-prompt`,
  `no-verdicts`, `gate-failing`, `ok`, `failed`).
- **A run of its own** works in its run worktree like a build run; the review's records (ledger, history,
  trees, runs log) and the fixer's changes stay uncommitted there, and the worktree is kept with the reason,
  as the review loop leaves them in the checkout for a person to commit. A budget spent mid-review records and marks nothing. The
  models are the runner mapping's: the workflow's `reviewModel` argument has no option here.

#### The run commands (task dag-runner/09, `run.py`, `cli.py`)

`discipline run build|review|status|stop|resume|deliver|doctor`, for people and for any harness that runs
shell commands (the proposal's §3.1). `run status` is described under "Run status and the ETA" below; a
start (and a resume) prints the run id with its process, its output file, how to follow it (`discipline run
status <id>`) and how to stop it (`discipline run stop <id>`).
- **Starting:** `run build [--proposal P ...] [--max N]` and `run review [--units U ...] [--lenses L ...] [--max-units N]`,
  both with `[--budget steps=N,minutes=M,usd=X] [--target BRANCH] [--stop-at PCT] [--stop-at-5h PCT]
  [--foreground [--json]]`. The target defaults to the project settings' `delivery.target` (§6.9 "The
  `delivery:` settings"), else the branch checked out where the command runs (a detached HEAD is refused:
  name it with `--target`). Before anything is made, a start checks the target
  branch exists, the pipelines and the runners (§6.9 "Roles to runners", "Pipeline files"), the usage guard
  and a USD budget (below); a refusal is one line on standard error with exit 1, and no run is made.
- **Scoped to proposals** (task dag-runner/13): `run build --proposal P ...` (a name, `P.md` or its path;
  several, once each) builds only those proposals' tasks: every round's `build plan` gets `--proposal`
  with them. `discipline build plan --proposal P ...` picks and lists (waiting, blocked, pending review,
  approval) only their tasks and slices only them (`toSlice`, `skipped`), and names the scope in
  `proposals` (`[]` without one). Another proposal's tasks still count: its building tasks claim their
  paths, and a task of the scope that depends on its ready task waits ("depends on X (ready, outside the
  plan's proposals)"); its ready tasks are never picked, its built ones are left to an unscoped run to
  review and commit. A name that is
  no proposal on the target branch is refused at start (`build plan` refuses one that isn't in the
  checkout it runs in). The names go into `run.json`'s scope (`proposals`), which `run status` shows
  ("build, proposals P"). Without `--proposal` nothing changes.
- **Detached by default:** the run is a child in a session of its own (`start_new_session`), its output in
  `.discipline/runs/<run>/output.log`; the command returns once the child has made its run, and prints the
  run id, its pid, the output's path and `discipline run stop <run>`. A child that ends before it made its run printed why: its last line is
  the refusal. `--foreground` runs it in the command's process: it prints `run <id>: <why it stopped>`, `next:
  <what a person does>` and a kept worktree's reason, or with `--json` the run's result; the exit is 0 for a
  run that ended with nothing left to do, 3 for a run that stopped for anything else (a budget, the task
  limit, a failing gate after its repair, an incomplete review, a delivery that waits, a task waiting for
  approval, a task still waiting on a dependency or a question, any failure the run reports; for a
  review, its gate or record failing or a unit left partly reviewed), so scripts and CI notice it, and 1
  for a refusal, a failed run or a stop (docs/assumptions/dag-runner.md#a66, #a94 to #a96, decided
  2027-01-01). "Nothing left to do" is a build whose last plan had nothing ready and nothing waiting (tasks
  not in the plan at all, such as drafts, don't count), or a review with no stale unit left.
- **Budgets:** steps (nodes run), minutes (since the run was made) and dollars (the agents' cost), each
  more than 0; the first one spent stops the run gracefully with its reason ("the step budget (2) is
  spent", ...), its record still written (§6.9 "The executor"). A USD budget is refused at start when a
  role's runner doesn't report cost (its declared capability).
- **The usage guard** (`--stop-at`, `--stop-at-5h`) is passed to the pipelines as the loops have it (`build
  plan`, `review plan`, `review quota` read Claude Code's usage snapshot) and refused at start when a role
  runs on another runner than `claude-code`.
- **`run stop RUN`** sends TERM to the run's process, which ends the process groups of what its nodes
  started (agents, commands and their gates, each leading a group of its own): TERM, then KILL after a few
  seconds. Children in the run's own group (in-process git commands, a delivery's merge) are left to
  finish, so no git command is cut off in a person's checkout. The run then stops where it is: the nodes
  that were running get `node-stopped` (a resume runs them again from their snapshots), its claims are
  released, its `kind: run` line is written in its worktree's runs log with `interrupted: true`, the
  totals so far and `stopped: "stopped by `discipline run stop`"` (the agents a review's record logged left
  out, as the build's own record leaves them; nothing for a review run whose record wrote its line), and its
  last event is `run-stopped` with
  `resumable: true`, `done: false`. A run that doesn't end within a minute is killed, with its agents'
  groups, and the stop is recorded by `run stop` itself. Ctrl-C on a foreground run does the same. A run
  that ended (`done`), or whose process is gone, is refused in a line (a pid is the run's only while its
  command line is a discipline command). (Signalling the run's process, which ends its children's groups,
  rather than signalling one group.)
- **`run resume RUN [--foreground] [--json]`** continues a stopped or crashed run from its events (§6.9
  "The executor"), detached as a start is, its output appended to the run's `output.log`; the lines a stop
  wrote are removed from the runs log first, so the resumed run's record is its only `kind: run` line. A
  running or ended run is refused.
- **`run deliver RUN`** delivers the run's branch to its target again (§6.9 "Run worktrees, claims and
  delivery"), under the delivery lock: exit 0 when delivered, else one line with the state and the reason;
  once delivered, an ended run's worktree and branch are removed when clean. It pushes only when
  `commits.push` is `agent` (`build push` in the worktree that has the target), never forcing.
- **`run doctor [--runner R] [--json]`** probes each runner the mapping names (or R) headless, each probe
  in a throwaway worktree of HEAD (removed after): a schema answer and a shell command (`git rev-parse
  HEAD`) with a writing role, else a read-only one; a write (a file with a given word) where a writing role
  maps to it; a read-only read where a read-only role does (it must read a file and must not write one; a
  permission denial of the write counts as right). It lists each probe's result, what the runner refuses
  or gets wrong, and a declared token or cost report it didn't give; exit 1 when anything is listed. A
  runner refused here (the fake runner outside tests) is listed as refused. (The probes' prompts and
  checks.)
- **Never pushes** unless `commits.push` is `agent`, and never forces (the build pipeline's `push` stage
  and `run deliver`).

#### Run status and the ETA (task dag-runner/10, `runstatus.py`, `eta.py`, `report.py`)

What a person sees of runs (the proposal's §3.8). `run status` only reads: the runs' folders, the runs log,
for a stall, the process table and, for one run's pull or merge request, the forge (`gh pr view`, `glab mr view`).
- **`discipline run status`** lists every run of the repository that is running or stopped, and those that
  finished in the last day, newest first: its id, state, scope and target, progress (nodes done of those
  known), elapsed time, cost so far, the ETA while it runs, its stalls, a delivery that waits or stopped,
  its last delivery by rebase that gated commits ("last gated delivery: delivered (rebase) to main: 3 commits
  gated in 12 s"), its pull or merge request as recorded when the request node ended ("pull request #3 (open,
  checks pending) <url> (as recorded)"; no forge is called for the list), and why it stopped. A run is `finished` when its last event is `run-stopped` with `done`, `stopped` when
  that event is resumable or when its process is gone without one (a crash: "resume it with `discipline
  run resume <run>`"), `running` while its process is alive (§6.9 "The run commands").
- **`discipline run status RUN`**: its nodes as done, running, waiting (ready or not), failed, blocked
  (with the node it waits on) or stopped (a running node of a run that stopped), each with its duration
  or, running, when it started and its last activity (its start or last heartbeat); elapsed time; cost
  and tokens so far (the `finished` events'); the ETA; stalls; a waiting delivery's reason and "deliver
  with `discipline run deliver <run>`" (left out once the target has the run's branch, delivered by hand),
  or a delivery that stopped with what it names; each delivery by rebase that gated commits (a deliver node's,
  a landing's, or run.json's `delivery` from a `run deliver` by hand, each listed once), with its state, target,
  the seconds its gates took and, a line each, every commit gated (oldest first, a stopped one's failing commit
  last) with its seconds, its `Verified:` value and its subject; its pull or merge request (`delivery.via: pr`) with
  its state read from the forge now (`gh pr view`, `glab mr view`), or, when that can't be read, the recorded
  state and why; a stopped run's reason, what a person does next and a kept worktree's reason.
- **Stalls:** a running node past its idle limit since its last event, when the run's processes gained
  no CPU time over one second (two samples of the process table, taken only when a node is past its
  limit): the idle rule of §6.9 "Runners", read from outside the run. CPU time anywhere in the run's
  process tree counts for every node of it.
- **`--watch`** redraws when an events file changes (polled twice a second, standard library only); one
  run's watch ends after the draw that shows it no longer running, the list's on Ctrl-C. **`--json`**
  prints one object (one per draw with `--watch`) with `shape: 1`: a run's `id, pipeline, scope, state,
  pid, target, branch, worktree, created, elapsed, progress {done, known}, counts, cost, tokens, eta,
  nodes, stalls, delivery, gates, request, stopped` (`gates`: `[{node, state, how, target, commit, gateSeconds, gates:
  [{commit, subject, seconds, verified}]}]`, empty when no delivery gated commits; `request`: `{forge, number, url,
  branch, target, state, draft, checks, autoMerge, live, reason}`, null without one, `state` `stopped` when the
  request node failed); the list `{shape, runs}`,
  each run with `id, pipeline, scope, state, target, created, elapsed, progress, cost, tokens, eta, stalls,
  delivery, gates, request, stopped`. A change that drops or
  renames a key raises `shape`.
- **The ETA** (`eta.py`): a range from the median to the 90th percentile (nearest rank) of how long the
  rest of a running run takes. Agent nodes are estimated from the `kind: step` lines of the runs log (the
  primary worktree's, and the lines the run's worktree's adds), grouped by role, runner (from the `kind:
  run` line's runner mapping; `claude-code` for lines without one) and size (`lines` or `files` in the
  step's inputs, in buckets; the pipelines record neither yet, so steps are unsized for now); a group with
  fewer than 5 durations falls back to role and runner, then the role. Other nodes come from the
  `finished` events of the other runs, by kind and the stem of the node id (`plan`, `commit`, ...). The
  nodes that haven't finished are scheduled as the executor schedules them (in the order added, each
  kind's concurrency, never two with overlapping resources), a running node with what is left of its
  estimate; the concurrency is the most nodes of a kind seen running at once, at least the run's
  `concurrency` option. Nodes not
  added yet are weighted by how often they appeared before: a repair per builder, delta reviews per fixer
  (at most their bounds), and once per run a fixer after reviewers and a batch repair after builders. It
  is labelled a lower bound before the run's first batch closes (a build run: no commit finished; a review
  run: its reviewers not yet in the graph) and while a node has no history at all (counted as no time),
  and names the kinds whose history is thin (fewer than 5 earlier durations). The graph grows one step at
  a time, so the ETA covers the work the graph knows plus the expected growth, not rounds the plan hasn't
  made yet.
- **`discipline report`** ends with a section of the runs (`sig-runs`, "Runs of the DAG runner"), oldest
  first: each run's id, scope and target, the day it was made, its duration (so far, for a running one),
  cost and outcome (running, ended or stopped with the reason, and a delivery that didn't deliver), from
  the runs' folders of the checkout it runs in; `--since` leaves out the runs made before that day. No
  runs: its empty state.

## 7. Phases

<!-- What is built, what is next, what is deliberately out of scope. -->
