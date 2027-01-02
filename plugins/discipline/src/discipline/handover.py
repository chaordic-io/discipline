#!/usr/bin/env python3
"""Size budgets for the files every session (or every reviewer) reads.

    discipline handover      # each budgeted file, its size and its budget

A file over budget is a prompt to trim it, as described in /discipline:working ("Keeping the
handover files small"); nothing here trims or fails. `review.py status` prints the files over budget,
and the gate warns about them. Budgets can be changed per project in .discipline/units.yaml (or the
older units.json):

    handoverBudgets:
      '.agents/STATUS.md':
        lines: 200

The instruction files: `AGENTS.md`, the project's rules, has 200 lines; `CLAUDE.md` has 20 once the
repository is migrated (it only imports `AGENTS.md`, with the line `@AGENTS.md`, and adds what Claude Code
alone needs), 200 while it is still the rules (the pre-0.9 layout, or a merge left to do).

Measures: "lines" counts lines; "entries" counts `## YYYY-MM-DD: ...` headings. A pattern with `*`
(".agents/work/*.md") budgets every matching file.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from . import paths

DEFAULTS: dict[str, dict[str, int]] = {
    "AGENTS.md": {"lines": 200},              # the rules, always in context: the most expensive place to grow
    "CLAUDE.md": {"lines": 200},              # the rules too, on the pre-0.9 layout (`IMPORTING`)
    ".agents/STATUS.md": {"lines": 150},      # read first by every session: the shared snapshot
    ".agents/work/*.md": {"lines": 80},       # each branch's continuation point: a snapshot, not a log
    ".agents/HISTORY.md": {"lines": 200},     # sessions read the recent phases; older ones move out
}

# CLAUDE.md's budget once AGENTS.md holds the rules: the import and the short Claude Code section
# (docs/proposals/agents-md-and-discipline-home.md §3.2).
IMPORTING = {"lines": 20}

DECISION = re.compile(r"^## \d{4}-\d{2}-\d{2}\b", re.M)


def budgets(units: dict, root: Path | None = None) -> dict[str, dict[str, int]]:
    """The budgets at `root`: the defaults (CLAUDE.md's `IMPORTING` once it only imports the rules: `root`
    has an AGENTS.md and its CLAUDE.md imports it, `paths.imports_rules`), then the project's
    `handoverBudgets` over them. A CLAUDE.md that doesn't import AGENTS.md is still the rules (the pre-0.9
    layout beside a person's own AGENTS.md, or a merge `discipline migrate` left to do) and keeps 200."""
    defaults = dict(DEFAULTS)
    loc = paths.LOCATIONS["instructions"]
    if root is not None and (root / loc.new).is_file() and paths.imports_rules(root / loc.old):
        defaults["CLAUDE.md"] = IMPORTING
    return {**defaults, **(units.get("handoverBudgets") or {})}


def measure(text: str, kind: str) -> int:
    if kind == "entries":
        return len(DECISION.findall(text))
    return len(text.splitlines())


def report(root: Path, units: dict) -> list[dict]:
    """One row per budgeted file that exists: {file, measure, size, budget, over}."""
    rows = []
    for pattern, budget in budgets(units, root).items():
        paths = sorted(root.glob(pattern)) if "*" in pattern else [root / pattern]
        for path in paths:
            if not path.exists():
                continue
            rel = path.relative_to(root).as_posix()
            text = path.read_text(encoding="utf-8", errors="replace")
            for kind, limit in budget.items():
                size = measure(text, kind)
                rows.append({"file": rel, "measure": kind, "size": size, "budget": limit, "over": size > limit})
    return rows


def over_budget_lines(root: Path, units: dict) -> list[str]:
    return [f"{r['file']}: {r['size']} {r['measure']} (budget {r['budget']})" for r in report(root, units) if r["over"]]


def main(argv: list[str] | None = None) -> int:  # noqa: ARG001  (no options)
    from . import review  # noqa: PLC0415  (review imports this module lazily too)
    root, units = review.ROOT, review.UNITS
    for r in report(root, units):
        flag = "OVER" if r["over"] else "ok"
        print(f"{flag:4}  {r['file']:22} {r['size']:5} {r['measure']} (budget {r['budget']})")
    if any(r["over"] for r in report(root, units)):
        print("\nTrim as described in /discipline:working, \"Keeping the handover files small\".")
    return 0

