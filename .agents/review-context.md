# Review context

This project's specifics for each review lens. The checklists (the discipline plugin's reviewer agents) are generic; each
reviewer reads its lens's section here first. Fill in the sections of the lenses that are on
(`discipline lenses show`) and delete the others. Keep each section short: facts a
reviewer needs (paths, commands, sizes, rules), not explanations.

**Project:** discipline, a Claude Code plugin: a standard-library Python CLI (`plugins/discipline/src/`),
hooks that run in users' sessions, a JavaScript review-loop workflow, and Markdown skills, lens
checklists and templates that drive agents. This repository is the plugin's master copy and is developed
with the plugin itself.

## security

- The trust boundary is the user's machine and repository: the CLI and hooks run with the user's
  rights inside their Claude Code sessions. Findings that matter: a hook or command that writes, deletes
  or overwrites what the user didn't ask for, runs a shell with interpolated input, follows paths out of
  the repository, or leaks repository content into places it doesn't belong.
- `hooks/readonly_guard.py` is a security control: it must deny every write by the read-only reviewer
  agent type (a denylist; `discipline review touched` is the second line). A bypass is critical.
- Hooks fail open on errors by design (E12); a finding that a hook fails open is not a defect, one that
  it fails *closed* (breaks a session) is.
- Workflow prompts embed repository text (findings, file names) in agent prompts: content from the
  repository must not widen what an agent may do.

## behaviour

- The intended behaviour is specified by the plugin's skills (`plugins/discipline/skills/*/SKILL.md`,
  the method), the module docstrings of `src/discipline/*.py` (each command), `README.md` and
  `CHANGELOG.md`, plus `docs/SPEC.md` section 0 and `docs/decisions/`. These must agree with each other
  and with the code: a skill describing a command, flag or file format the CLI doesn't have, or the
  README promising behaviour the code doesn't do, is a behaviour finding.
- The templates under `skills/bootstrap/templates/` are what users' repositories start from: they must
  describe the current version's behaviour.

## tests

- `make test` (`python3 -m unittest discover -s tests` in `plugins/discipline`); no coverage tool and no
  third-party test libraries (E11).
- Commands that use git are tested end to end against real temporary repositories (`tests/test_team.py`
  `Repo`, `tests/test_tasks.py` `TaskRepo`), through `bin/discipline` as a subprocess.
- A test must never touch this repository: in-process tests patch `review.ROOT`-derived paths (see
  `tests/test_review.py` `StateTest`). A test that leaves files outside its temporary folder is a finding.
- `tests/parse_workflow.js` (run by `make lint`) is the only check of the workflow script; its logic
  (phases, outcomes) has no automated test.

## architecture

- **Layers:** `cli.py` dispatches to one module per command; modules share `review.py` (repository root,
  globs, units, ledger and history) and `frontmatter.py` (the YAML subset). Imports between command
  modules are lazy (inside functions) to keep start-up fast and avoid cycles.
- **State and formats:** append-only JSONL (`.claude/review/ledger.jsonl`, `history.jsonl`,
  `trees.jsonl`; union-merged, ordered by `at`), Markdown with front matter (decisions, proposals, tasks,
  work files) and Markdown checklists (`docs/assumptions/`). One file per record where branches would
  otherwise conflict.
- **Invariants:** the CLI is standard library only and runs on Python 3.10 (E11); the workflow's control
  flow lives in the script, the agents only fill in steps; the workflow reads repository state only
  through `discipline` commands; done, waiting and current are worked out from the ledger and files,
  never stored twice.
- **Decisions still holding:** `discipline decisions list --kind technical`.

## duplication

- No duplication tool; look for the same rule implemented in two modules (glob matching, front matter
  parsing, path ownership, git calls) and for prose repeated across the skills, templates and README that
  has started to disagree.
- Shared helpers: `review.py` (`matches`, `unit_of`, `repo_files`, `read_jsonl`, `append_jsonl`,
  `snapshot_tree`), `frontmatter.py`.

## simplicity

- **Seams kept on purpose:** one module per command; the JSON the CLI prints for the workflow; the
  generic workflow with per-project data in `project.yaml`.
- **Shared machinery to use instead of re-building:** the helpers above; `argparse` subcommands.

## supply-chain

- No runtime or test dependencies (E11); the only build dependency is `hatchling` (`pyproject.toml`).
  A new dependency of any kind is a finding unless a decision allows it.
- CI: `.github/workflows/check.yml`, actions pinned by commit with the release in a comment.
- Published as a Claude Code plugin from this repository (marketplace `chaordic`) and as a Python package
  run through `uvx --from git+…@v<version>`; users pin the version in their gate.
- Licence: MIT.

## contracts

- No contract-diff tool. The contracts are the formats and commands users' repositories depend on across
  versions: the CLI's commands, flags and exit codes (used in users' gates and CI); the JSON the CLI
  prints for the workflow (`review plan`, `tasks plan`; the workflow's schemas consume it); the file
  formats (`units.yaml`, `project.yaml`, `profile.yaml` and their older `.json` files, read until 1.0;
  the JSONL state, decision, proposal, task and work-file front matter, the assumptions checklist, the
  spec markers); the template files.
- Implemented by `plugins/discipline/src/discipline/`; consumed by users' repositories (older versions
  of the state must keep reading) and by `workflows/review-loop.js` (released together).
- A breaking change needs a migration note in `CHANGELOG.md` for its release (E13).

## ai

- The prompts: the skills (`plugins/discipline/skills/*/SKILL.md` and references), the lens checklists
  (`plugins/discipline/agents/*.md`) and the prompts built in `workflows/review-loop.js` (reviewer,
  verifier, fixer, delta reviewer, record). They run in Claude Code against users' repositories; mode:
  agentic. No eval sets yet (planned work); no model is pinned (they run on the user's session model).
- Look for: instructions that contradict each other or the CLI; prompts that let repository content
  change an agent's permissions; agents asked to do what the guard or the workflow then forbids; schema
  fields the prompt doesn't explain; read-only agents told to run writing commands.
