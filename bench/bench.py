#!/usr/bin/env python3
"""The runner benchmark's tools (docs/proposals/runner-benchmark.md): this repository's evidence, not a
feature of the plugin, so not a `discipline` command. Standard library only, Python 3.10+.

    python3 bench/bench.py harvest [--root DIR] [--out DIR] [--sample N --seed S] [--json]

`harvest` (§3.3) reads the review history (`.claude/review/history.jsonl`) and the trees pinned under
`refs/review/trees/`, and writes, into `--out` (default `bench/cases/`):

- `cases.jsonl`: one case per fixed finding whose reviewed tree is still pinned: the tree it was raised
  on (the code before the fix), the pinned ref, the unit and lens, the file, line and kind;
- `non-issues.jsonl`: the refuted findings (rejected by a verifier; a fixer's rejection, `fixer: …`, is
  neither a case nor a non-issue), the same fields;
- `sample.jsonl` with `--sample N --seed S`: N cases stratified by lens (`allocate`), drawn with the seed
  (without them, an earlier `sample.jsonl` is removed, so the folder always describes one harvest);
- `harvest.json`: the counts, those skipped by why, and the sample's strata.

A finding is what the plugin's records call one (`discipline.signals.outcomes`: one per unit, file and
title, its latest row deciding its status), read through the plugin's own library from this checkout,
so the benchmark and `discipline retro` agree on what was fixed and what was refuted. It is skipped, and
counted, when its first row names no tree (`noTree`), its tree is not pinned (`unreachable`), it has no
file and line (`noLine`), its unit no longer exists (`missingUnit`) or no longer has its lens
(`missingLens`). Questions and open findings are neither.

Exit status: 0; 2 on bad usage or a repository the harvest can't read.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(REPO / "plugins/discipline/src"))
from discipline import config, review, signals, worktrees  # noqa: E402  (the plugin's library from this checkout)

TREE_REFS = "refs/review/trees/"
HISTORY = ".claude/review/history.jsonl"
SKIPS = ("noTree", "unreachable", "noLine", "missingUnit", "missingLens")
FIELDS = ("id", "tree", "ref", "unit", "lens", "file", "line", "kind", "severity", "title", "raisedAt", "at")


def git(root: Path, *args: str) -> subprocess.CompletedProcess:
    """git in `root`, never in the repository an exported GIT_DIR or GIT_WORK_TREE names (a hook running
    the gate exports them; the plugin's own leak list, `worktrees.ENV_LEAKS`)."""
    env = {k: v for k, v in os.environ.items() if k not in worktrees.ENV_LEAKS}
    return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, env=env)


def pinned(root: Path) -> set[str]:
    """The trees pinned under refs/review/trees/ whose tree object is still there."""
    out = git(root, "for-each-ref", "--format=%(refname)", TREE_REFS)
    if out.returncode != 0:
        raise ValueError(f"not a git repository: {root}")
    trees = {r.removeprefix(TREE_REFS) for r in out.stdout.split()}
    return {t for t in trees if git(root, "cat-file", "-e", f"{TREE_REFS}{t}^{{tree}}").returncode == 0}


def unit_lenses(root: Path) -> dict[str, set[str]]:
    """{unit id: its lenses} of the units as they are now."""
    units = config.load("units", root)
    return {u["id"]: set(u.get("lenses") or []) for u in units.get("units") or [] if isinstance(u, dict) and u.get("id")}


def case_id(unit, lens, file, title, tree) -> str:
    """A stable id: the same finding on the same tree gets the same id in every harvest."""
    key = json.dumps([unit, lens, file, title, tree])
    return hashlib.sha256(key.encode()).hexdigest()[:12]


def harvest(root: Path) -> tuple[list[dict], list[dict], dict]:
    """(cases, known non-issues, counts) from the review records of the repository at `root`."""
    history = review.read_jsonl(root / HISTORY, tolerant=True)
    trees, units = pinned(root), unit_lenses(root)
    first = signals.raised_rows(history)
    cases, non_issues = [], []
    skipped = {"cases": dict.fromkeys(SKIPS, 0), "nonIssues": dict.fromkeys(SKIPS, 0)}
    other: dict[str, int] = {}
    found = signals.outcomes(history)
    for f in found:
        category = "questions" if review.is_question(f) else signals.category(f)
        if category not in ("fixed", "refuted"):
            other[category] = other.get(category, 0) + 1
            continue
        raised, tree, line = signals.placement(f, first)
        counts = skipped["cases" if category == "fixed" else "nonIssues"]
        why = skip_reason(f, tree, line, trees, units)
        if why:
            counts[why] += 1
            continue
        row = {"id": case_id(f.get("unit"), f.get("lens"), f.get("file"), f.get("title"), tree), "tree": tree,
               "ref": TREE_REFS + tree, "unit": f.get("unit"), "lens": f.get("lens"), "file": f.get("file"),
               "line": line, "kind": f.get("kind"), "severity": raised.get("severity") or f.get("severity"),
               "title": f.get("title"), "raisedAt": f.get("raisedAt"), "at": f.get("at")}
        (cases if category == "fixed" else non_issues).append(row)
    cases.sort(key=lambda c: c["id"])
    non_issues.sort(key=lambda c: c["id"])
    summary = {"findings": len(found), "cases": len(cases), "nonIssues": len(non_issues), "skipped": skipped,
               "other": dict(sorted(other.items()))}
    return cases, non_issues, summary


def skip_reason(f: dict, tree, line, trees: set[str], units: dict[str, set[str]]) -> str | None:
    if not isinstance(tree, str) or not tree:
        return "noTree"
    if tree not in trees:
        return "unreachable"
    if not signals.has_line(f.get("file"), line):
        return "noLine"
    if f.get("unit") not in units:
        return "missingUnit"
    if f.get("lens") not in units[f.get("unit")]:
        return "missingLens"
    return None


def allocate(sizes: dict[str, int], n: int) -> dict[str, int]:
    """How many of `n` to draw from each stratum of the given sizes: every non-empty stratum gets one,
    when `n` allows, and the rest in proportion to what each has left (largest remainder, ties by name,
    in integers so the split never depends on rounding). `n` under the number of strata: one each from
    the largest. Never more than a stratum holds; the total is min(n, all)."""
    strata = sorted(s for s, k in sizes.items() if k > 0)
    n = max(0, min(n, sum(sizes[s] for s in strata)))
    if n < len(strata):
        return {s: 1 for s in sorted(strata, key=lambda s: (-sizes[s], s))[:n]}
    out = dict.fromkeys(strata, 1)
    rest, room = n - len(strata), {s: sizes[s] - 1 for s in strata}
    total = sum(room.values())
    if rest and total:
        for s in strata:
            out[s] += rest * room[s] // total
        left = n - sum(out.values())
        by_remainder = sorted((s for s in strata if rest * room[s] % total), key=lambda s: (-(rest * room[s] % total), s))
        for s in by_remainder[:left]:
            out[s] += 1
    return out


def sample(cases: list[dict], n: int, seed: int) -> tuple[list[dict], dict[str, int]]:
    """`n` cases stratified by lens, drawn with `seed`: the same cases and seed give the same sample."""
    strata: dict[str, list[dict]] = {}
    for c in sorted(cases, key=lambda c: c["id"]):
        strata.setdefault(str(c.get("lens")), []).append(c)
    counts = allocate({s: len(v) for s, v in strata.items()}, n)
    rng = random.Random(seed)
    drawn = []
    for s in sorted(counts):
        drawn += rng.sample(strata[s], counts[s])
    return sorted(drawn, key=lambda c: (str(c.get("lens")), c["id"])), counts


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.write_text("".join(json.dumps({k: r.get(k) for k in FIELDS}, sort_keys=True) + "\n" for r in rows))


def cmd_harvest(a: argparse.Namespace) -> int:
    root = Path(a.root).resolve()
    if (a.sample is None) != (a.seed is None):
        print("harvest: --sample and --seed go together", file=sys.stderr)
        return 2
    if a.sample is not None and a.sample < 1:
        print("harvest: --sample must be at least 1", file=sys.stderr)
        return 2
    try:
        cases, non_issues, summary = harvest(root)
    except (ValueError, config.ConfigError) as e:
        print(f"harvest: {e}", file=sys.stderr)
        return 2
    out = Path(a.out) if a.out else HERE / "cases"
    out.mkdir(parents=True, exist_ok=True)
    write_jsonl(out / "cases.jsonl", cases)
    write_jsonl(out / "non-issues.jsonl", non_issues)
    if a.sample is not None:
        drawn, strata = sample(cases, a.sample, a.seed)
        write_jsonl(out / "sample.jsonl", drawn)
        summary["sample"] = {"asked": a.sample, "seed": a.seed, "drawn": len(drawn), "strata": strata}
    else:
        (out / "sample.jsonl").unlink(missing_ok=True)  # the folder describes one harvest: no earlier sample
    (out / "harvest.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
    if a.json:
        print(json.dumps(summary, sort_keys=True))
        return 0
    skipped = summary["skipped"]["cases"]
    print(f"{summary['cases']} cases, {summary['nonIssues']} known non-issues from {summary['findings']} findings in {out}")
    print("cases skipped: " + ", ".join(f"{k} {v}" for k, v in skipped.items()))
    if "sample" in summary:
        s = summary["sample"]
        print(f"sample of {s['drawn']} (seed {s['seed']}): " + ", ".join(f"{k} {v}" for k, v in s["strata"].items()))
    return 0


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(prog="bench.py", description=__doc__.split("\n\n")[0])
    sub = p.add_subparsers(dest="command", required=True)
    h = sub.add_parser("harvest", help="review cases and known non-issues from the review records")
    h.add_argument("--root", default=str(REPO), help="the repository whose records are read (default: this one)")
    h.add_argument("--out", help="where the case files go (default: bench/cases/)")
    h.add_argument("--sample", type=int, help="draw this many cases, stratified by lens (with --seed)")
    h.add_argument("--seed", type=int, help="the seed the sample is drawn with")
    h.add_argument("--json", action="store_true", help="print the counts as JSON")
    a = p.parse_args(argv)
    return cmd_harvest(a)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
