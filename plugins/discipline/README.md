# discipline (the plugin)

The Claude Code plugin for the Chaordic working method. The repository's
[README](https://github.com/chaordic-io/discipline#readme) explains the method, the workflows and how
the parts fit together; this file covers the plugin's contents and its command-line tool.

Install it from the `chaordic` marketplace:

```
/plugin marketplace add chaordic-io/discipline
/plugin install discipline@chaordic
```

or, from a terminal: `claude plugin marketplace add chaordic-io/discipline`, then
`claude plugin install discipline@chaordic`. Then run `/discipline:bootstrap` in the repository to set
up.

## Contents

| Path | What it is |
|---|---|
| `skills/bootstrap/` | `/discipline:bootstrap`: set a repository up (templates, questions, reviewers, gate). |
| `skills/upgrade/` | `/discipline:upgrade`: move a repository to a newer version. |
| `skills/working/` | `/discipline:working`: the way of working, including tasks, the build loop and assumptions. |
| `skills/answers/` | `/discipline:answers`: process the assumptions people answered (decisions, spec, tasks). |
| `skills/engineering/` | `/discipline:engineering`: the engineering principles E1–E10. |
| `skills/stack/` | `/discipline:stack`: choosing a stack, criteria S1–S7, with examples. |
| `workflows/build-loop.js` | `/discipline:build-loop`: build accepted proposals' tasks unattended: plan → build → verify → assumptions → review → commit. |
| `workflows/review-loop.js` | `/discipline:review-loop`: the incremental review → verify → fix loop. |
| `agents/` | The eleven reviewer checklists (`discipline:security-auditor`, …), `discipline:review-reader` (the read-only agent the review loop runs them in) and `discipline:builder` (the build loop's builder, confined to its task). |
| `hooks/` | A `PreToolUse` hook that blocks writes by `discipline:review-reader` and keeps `discipline:builder` inside its task; `SessionStart` and `Stop` hooks that show a new session where to resume and ask for the work file to be updated before stopping (`DISCIPLINE_STOP_CHECK=0` turns the stop check off). |
| `bin/discipline`, `src/discipline/` | The `discipline` command (below). |
| `tests/` | The plugin's tests. |

## The `discipline` command

Standard-library Python 3.10+. Inside Claude Code, `bin/discipline` runs it straight from the plugin
with no installation (it falls back to `uv run` when there is no suitable `python3`). Elsewhere, such
as CI, run it pinned with uv:

```sh
uvx --from "git+https://github.com/chaordic-io/discipline@v0.8.1#subdirectory=plugins/discipline" discipline check
```

`discipline help` lists the commands: `init`, `check`, `config migrate`, `migrate`, `gate`, `pipelines …`, `run …`, `review …`, `lenses …`, `overlays`, `tasks …`,
`proposals …`, `build …`, `prompt <role>`, `trace`, `decisions …`, `assumptions`, `retro`, `report`, `delivery detect`, `work`,
`spec-rules`, `ai-evals`, `handover`, `doc <guide>`.

The loops' agents get their prompts from `discipline prompt <role>`, and the built-in lenses' rules are
data, the lens registry `src/discipline/lenses.yaml`, which travels inside the wheel. The workflows run on
Claude Code's workflow runtime, the only agent harness they run on so far.

**Running the loops from the CLI.** `discipline run build` and `discipline run review` run the same loops
as a graph in the CLI (the DAG runner, `src/discipline/run.py`), outside a Claude Code session or several
at once, each in a worktree and branch of its own, delivered to its target branch (by merge unless the
`delivery:` settings say otherwise, below); `discipline
run status` follows them (`--watch`, `--json`), and `discipline run stop`, `discipline run resume`,
`discipline run deliver` and `discipline run doctor` stop, continue, deliver and probe. What they run is in
the pipeline files (`discipline pipelines show`, `discipline pipelines init`, `discipline pipelines diff
--default`), and the agents run on Claude Code (`claude -p`). Inside a session, `/discipline:build-loop`
and `/discipline:review-loop` stay on the workflows.

**Delivery.** The `delivery:` block in `.claude/review/project.yaml` says how a run's work reaches the
target (`src/discipline/worktrees.py`, `src/discipline/forge.py`): merged batch by batch (the default, and
what a project without the block keeps), rebased with every commit gated again, collected on a branch per
proposal and landed once its last task is done (squashed into one commit with `integrate: squash`), or
pushed as a pull request on GitHub (`gh`) or a merge request on GitLab (`glab`) that a person merges, or
that merges itself (`autoMerge`), through a merge queue or merge train (`queue: merge-queue`). Runs push
only when `commits.push` is `agent`, never forced. `discipline delivery detect` reads the CI files
(`src/discipline/delivery.py`); `/discipline:upgrade` shows what it found, asks only when it can't tell,
and writes the block with the person's answer.

**Permissions.** Agents the runner starts get their harness's full permissions (Claude Code's
permission prompts skipped). discipline doesn't detect or require a sandbox: on a machine with no
sandbox, an agent can do whatever the user running it can. Run it in a sandbox, a container or a
virtual machine if that is more than you want.

**Config files.** The configs a project edits are YAML (`.agents/profile.yaml`,
`.claude/review/project.yaml`, `.claude/review/units.yaml`), read through one loader (`src/discipline/config.py`)
and a strict subset of YAML 1.2 of our own (`src/discipline/yamlconf.py`, no dependency). Comments are welcome;
the CLI edits a value in place and keeps the rest of the file. Machine state stays JSON or JSONL. Older
JSON configs are still read until 1.0, with a `discipline check` warning; `discipline config migrate
[--dry-run]` converts them.

## Development

```sh
python3 -m unittest discover -s tests        # or: uv run --no-project python -m unittest discover -s tests
uv build                                     # wheel and sdist; the agents and skills travel inside the wheel
claude plugin validate .                     # and from the repository root, for the marketplace
```
