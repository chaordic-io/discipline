"""The `discipline` command.

    discipline init [DIR]             set a repository up from the templates (never overwrites)
    discipline check                  the gate checks (problems fail, warnings don't)
    discipline review <command>       review-loop bookkeeping: plan, show, context, checklist,
                                      specifics, diff, touched, record, mark, baseline, requeue,
                                      status, evidence, open, questions, answer, quota, cover
    discipline lenses <show|apply|check|new>
                                      the review lenses the project profile selects; new adds
                                      the project's own lens
    discipline overlays [--json]      the project's overlays (.agents/overlays/<lens|builder|skill>.md):
                                      its own text added to a lens checklist, the builder's brief or a skill
    discipline spec-rules             spec rules and the tests that pin them
    discipline ai-evals               prompts and their eval sets
    discipline handover               size budgets of the files every session reads
    discipline doc <name>             a guide: engineering, working, stack, bootstrap, upgrade, answers, retro,
                                      tasks
    discipline work [--list]          this branch's work file (its continuation point)
    discipline gate [--affected] [--since REV] [--no-cache] [--json]
                                      run the project's gate, or with --affected only the checks
                                      affected by the changed files (`affectedGate` in the
                                      project config in use: project.yaml in the pre-0.9 review
                                      folder under .claude/, or .discipline/project.yaml on the
                                      0.9 layout; without one, the full gate)
    discipline tasks new|list|plan|start|built|set
                                      the build steps of accepted proposals: what can be built next,
                                      and when a task is done (built, then reviewed); `built --strict`
                                      runs the project's smoke command (`smoke`) after the gate
    discipline build plan|prepare|integrate|commit|approve|stamp|push|repair|reopen|widen|cleanup|record
                                      the build loop's bookkeeping: what to build and when a batch
                                      closes, a builder's worktree and guard, bringing its work back,
                                      committing through the gate and the smoke command, if any,
                                      with trailers (`Verified:` saying what ran), a person's
                                      approval of a task in a unit that always needs one, the
                                      `Verified:` line for a person's own commit, pushing the branch
                                      when agents push, repairing a batch whose gate fails, widening
                                      a building task's paths (recorded as an assumption)
    discipline prompt <role> [role arguments] [--json]
                                      the prompt of one of the loops' agents, as the workflows give it:
                                      builder, repairer, batch-repairer, slicer, reviewer, skeptic,
                                      second-verifier, fixer, delta-reviewer, answers; --json with its
                                      SHA-256
    discipline proposals list|accept|return
                                      the proposals with their status, acceptance and task count;
                                      accept records a person's acceptance (`--by`); return sends an
                                      accepted one back with its reasons and questions; neither commits
    discipline trace <ref>            how and why something was built: from a proposal, a task, an
                                      assumption or a file, to its request, decisions, commits and review
    discipline decisions new|list|confirm|index|check|search|migrate
                                      the decision log: one file per decision, its index, search, and
                                      the move of older decisions to front matter
    discipline assumptions [list|add|settle]
                                      the checklists in docs/assumptions/ of questions the spec didn't
                                      settle, answered by ticking: list them, add one, settle an answer
    discipline retro [--since D] [--json]
                                      the method's signals from the records: findings per lens, kinds,
                                      assumptions, failing tasks, flakes, rework, flow, coverage, cost
    discipline report [--since D] [--out PATH]
                                      the same signals as one self-contained HTML file with charts
                                      (default .claude/report.html); no scripts, nothing fetched
    discipline pipelines show [build|review] | init | diff --default [build|review]
                                      the pipeline files the DAG runner executes
                                      (.discipline/pipelines/, else the plugin's defaults):
                                      show the one in effect and where it came from, write the defaults
                                      filled from the settings (never overwriting), diff the project's
                                      copy against the default
    discipline run build [--max N] [--budget steps=N,minutes=M,usd=X] [--target BRANCH] [--foreground]
    discipline run review [--units U ...] [--lenses L ...] [--max-units N] [--budget ...] [--foreground]
                                      the loops as a graph in the CLI (the DAG runner),
                                      each run in its own worktree and branch, detached unless
                                      --foreground; --stop-at/--stop-at-5h: the usage guard (Claude Code)
    discipline run status [RUN] [--watch] [--json]
                                      every run (running, stopped, finished in the last day) with its
                                      progress, ETA and cost, or one run's nodes, stalls and delivery;
                                      --watch redraws as events arrive
    discipline run stop|resume|deliver RUN
                                      stop a run (its agents ended, resumable), continue it from its
                                      events, or retry a delivery that waited
    discipline run doctor [--runner R]
                                      probe each mapped runner headless in a throwaway worktree: a
                                      write, a read-only read, a shell command, a schema answer
    discipline delivery detect [--target BRANCH] [--json]
                                      what the CI files say about the target: deploys on every
                                      push to it, releases on tags, or can't tell, with file and
                                      line and the `delivery:` block that follows; writes nothing
    discipline config migrate [--dry-run]
                                      the older JSON configs (profile, project, units) as YAML, the
                                      same value checked before the JSON file is deleted
    discipline migrate [--dry-run]    a repository set up before 0.9 moved to the 0.9 layout
                                      (AGENTS.md, .discipline/) with `git mv`; refuses while a run
                                      is live; commits nothing, prints the commit to make
    discipline --version

All commands act on the git repository around the current directory.
"""
from __future__ import annotations

import sys

from . import __version__

COMMANDS = {
    "init": ("init", "main"),
    "check": ("check", "main"),
    "doc": ("doc", "main"),
    "work": ("work", "main"),
    "decisions": ("decisions", "main"),
    "gate": ("gate", "main"),
    "tasks": ("tasks", "main"),
    "build": ("build", "main"),
    "prompt": ("prompt", "main"),
    "proposals": ("proposals", "main"),
    "trace": ("trace", "main"),
    "assumptions": ("assumptions", "main"),
    "review": ("review", "main"),
    "lenses": ("lenses", "main"),
    "overlays": ("overlays", "main"),
    "spec-rules": ("spec_rules", "main"),
    "ai-evals": ("ai_evals", "main"),
    "handover": ("handover", "main"),
    "retro": ("signals", "main"),
    "report": ("report", "main"),
    "config": ("config", "main"),
    "migrate": ("migrate", "main"),
    "pipelines": ("pipelines", "main"),
    "run": ("run", "main"),
    "delivery": ("delivery", "main"),
}


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in ("-h", "--help", "help"):
        print(__doc__.strip())
        return 0
    if args[0] in ("-V", "--version", "version"):
        print(f"discipline {__version__}")
        return 0
    if args[0] not in COMMANDS:
        print(f"unknown command {args[0]!r}\n\n{__doc__.strip()}", file=sys.stderr)
        return 2
    module_name, func = COMMANDS[args[0]]
    module = __import__(f"discipline.{module_name}", fromlist=[func])
    rc = getattr(module, func)(args[1:])
    return 0 if rc is None else int(rc)
