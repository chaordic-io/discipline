# Environment

## Where the agent runs

- **The container:** a rig sandbox (`.rig.yml`: Python 3.14 with uv, Node LTS); the repository is
  mounted at `/workspace`.
- **Docker:** not needed; the tests use temporary git repositories only.
- **Command sandbox:** `gh` is not authenticated; `git ls-remote` reaches GitHub (used to pin CI actions
  by commit).
- **Tool versions:** `.rig.yml` for the sandbox; CI uses the runner's Python 3 and Node. The plugin
  supports Python 3.10+, so don't use newer syntax in `plugins/discipline/src/`.
- **The plugin in a session:** `claude --plugin-dir plugins/discipline` (see `CLAUDE.md`, Layout).
- **What survives a restart:** only the repo (including `.claude/` and `.agents/`). The agent's memory
  directory and temporary files may not.

## Long-lived containers

<!-- Shared test services (names, how to reset them), the user's development database (never modify it
without asking), per-run stacks for end-to-end and smoke tests (naming, keep/reuse flags). -->

## Test infrastructure

<!-- How the test suites reach real services; template databases; how to run one package; how to narrow
the browser suite; where failure traces land. -->
- `make test`: `.github/run_tests.py`, each test module in its own process, at most min(cores, 8) at
  once (`-j N` to change it), the slowest first from `.github/.test-durations.json` (git-ignored,
  rewritten after each run). It fails when fewer tests ran than a serial discover collects.
- `make test-serial`: the two `unittest discover` runs (the plugin's, then bench/'s) in one process
  each, as before; use it when a test fails only in parallel, to tell an interaction from a bug.
- `.github/affected.py` (the affected gate) runs its chosen modules, and bench/'s tests when they are
  affected, through `run_tests.py` too.

## Deployment

<!-- Where each part runs, how it is deployed, which secrets it needs (names only, never values). -->

## Gotchas

<!-- One bullet per lesson: symptom, cause, fix. -->
- A test that calls the CLI in-process writes to the real repository: `review.ROOT` and the modules' `DIR`
  constants are fixed at import from the git repository around the current directory. Patch them (as
  `tests/test_review.py` does) or run the CLI as a subprocess in a temporary repository.
- An apostrophe inside a single-quoted JavaScript string breaks the whole workflow; `make lint` parses
  every workflow script.
