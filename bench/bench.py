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

Exit status (harvest): 0; 2 on bad usage or a repository the harvest can't read.

    python3 bench/bench.py review CASE --arm workflow-0.8.1|runner [--commit SHA] [--root DIR] [--cases FILE]
                                       [--results FILE] [--preregistration FILE] [--budget-usd X]
                                       [--claude PATH] [--keep] [--json]

`review` (§3.1 review half, §3.3) reviews one case (its id in `--cases`, default `bench/cases/sample.jsonl`,
else `cases.jsonl`) with one arm, in a clean checkout of its own, removed after (`--keep` keeps it):

- **the checkout** is a new repository in a temporary folder that borrows the objects of `--root` (git's
  alternates: no ref and no worktree is added there), on a branch `main` whose first commit has the
  case's tree, and a setup commit on it in which only the case's unit is pending, under every lens it has,
  in full: every pair baselined, then the unit's lenses requeued, by the arm's own CLI (`discipline
  review` of the arm's version), so the ledger's hashes are the ones that version computes;
- **the discipline the arm runs** is a second such checkout, at `--commit` (the workflow arm: v0.8.1,
  ec7b4e9, the default; the runner arm: required, one commit of `main`, §3.4);
- **workflow-0.8.1** puts the JSON configs 0.8.1 reads (`.agents/profile.json`, `.claude/review/project.json`,
  `.claude/review/units.json`, converted from, and in place of, the YAML files where the tree has only
  those) in the setup commit, and runs `claude -p --output-format stream-json --verbose --permission-mode bypassPermissions
  --no-session-persistence --plugin-dir <its checkout>/plugins/discipline -- /discipline:review-loop` in
  the checkout (the command darkbench's `discipline` adapter runs, with the review loop for the build loop);
- **runner** runs `<its checkout>/plugins/discipline/bin/discipline run review --foreground --json --units
  <unit>` (with `--budget usd=X` when `--budget-usd` is given) in the checkout.

One line per review is appended to `--results` (default `bench/results/review.jsonl`), the arm's output
kept beside it under `raw/` in a file of its own (`<case>-<arm>-<start>.out`, never replaced, so each
attempt's output stays): the case, arm and commit; the findings raised (unit, lens, file, line, kind,
type, severity, title, status: the history rows the workflow wrote, the runner's `outcomes`); the hash of
the pre-registration it ran under (`preregistration`: `--preregistration`, default
`bench/preregistration.toml`, read before anything is set up); the wall
time; the cost as the harness reported it (`claude -p`'s `total_cost_usd`), else summed from the step
lines (the runs log's `kind: step` lines the workflow wrote, the runner's `agentSteps`), with
`costComplete` false when a step had none; and `ok`, with `error` when the arm failed. Dollar figures are
API list-price equivalents, whatever the billing (§3.5).

Exit status (review): 0; 1 when the arm failed (its line says why); 2 on bad usage, or a pre-registration,
case, commit or checkout that can't be read or set up (no line is written).

    python3 bench/bench.py report [--results FILE] [--cases FILE] [--non-issues FILE] [--arms A B]
                                  [--preregistration FILE] [--window N] [--resamples B] [--seed S] [--json]

`report` (§3.6; the matcher and the statistics are `bench/report.py`) reads the results lines (default
`bench/results/review.jsonl`) and the harvest (`bench/cases/cases.jsonl`, `non-issues.jsonl`), matches
each review's findings to its case and the known non-issues by file, a line within `--window` (default 5)
and kind, and prints per measure (recall, known non-issues raised, all findings raised, cost, time) each
arm's figure with its interval, the difference `A − B` (default `runner − workflow-0.8.1`) with its 90%
paired bootstrap interval over cases (`--resamples`, default 2000, `--seed`, default 0) and its width,
beside each arm's spread between attempts; flagged when the interval excludes 0 (on which side) or is
wider than the spread. Failed reviews, and lines of unknown cases or other arms, are left out and
counted; ambiguous matches are counted and listed, never guessed. No margin and no verdict (§Q-a 1).

The report reads only the data of the pre-registration (`--preregistration`, default
`bench/preregistration.toml`; bench/prereg.py): lines carrying its hash, run at the commit it registers for
their arm, on a case it registers (while those are open, any), and of a case and arm only the first
`[review] attempts` successful lines. The rest are refused, and the report says how many, with each other
hash seen. The window, resamples and seed default to its `[analysis]`, its level
is the intervals'; a flag that differs from it is reported as a departure from the pre-registration.

Exit status (report): 0; 2 on bad usage or a file that can't be read.

    python3 bench/bench.py preregistration [--preregistration FILE] [--json]

`preregistration` (§3.6) prints the pre-registration's hash (the SHA-256 of its values in a canonical form:
comments, key order and spacing don't change it, a value does), and the values still open, to be written
in before the full run. Exit status: 0; 2 when the file can't be read or a value is wrong.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(REPO / "plugins/discipline/src"))
from discipline import config, review, signals, worktrees  # noqa: E402  (the plugin's library from this checkout)
import prereg  # noqa: E402  (bench/prereg.py, beside this script)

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


# ---- review: one case, one arm -------------------------------------------------------------------------------

WORKFLOW, RUNNER = "workflow-0.8.1", "runner"
ARMS = (WORKFLOW, RUNNER)
V081 = "ec7b4e9470d9583d96645449e762b15f7b236edf"  # tag v0.8.1, as darkbench's `discipline` adapter pins it
PREREGISTRATION = HERE / "preregistration.toml"
PLUGIN = "plugins/discipline"
PROMPT = "/discipline:review-loop"
RUNS_LOG = ".claude/review/runs.jsonl"
JSON_CONFIGS = {"profile": ".agents/profile", "project": ".claude/review/project", "units": ".claude/review/units"}
FINDING = ("unit", "lens", "file", "line", "kind", "type", "severity", "title", "status")
REASON = "bench: only the case's unit is pending"
# The checkouts' commits: made by the bench, at a fixed time, so a case's first commit is the same every run.
IDENTITY = {"GIT_AUTHOR_NAME": "bench", "GIT_AUTHOR_EMAIL": "bench@example.invalid", "GIT_AUTHOR_DATE": "2026-01-01T00:00:00Z",
            "GIT_COMMITTER_NAME": "bench", "GIT_COMMITTER_EMAIL": "bench@example.invalid",
            "GIT_COMMITTER_DATE": "2026-01-01T00:00:00Z"}


class SetupError(RuntimeError):
    """A case, commit or checkout that can't be set up: nothing was reviewed."""


def clean_env(**more: str) -> dict:
    """The environment the arms and their setup run in: no git variable pointing elsewhere, no project
    directory, no run of an outer discipline loop (`DISCIPLINE_RUN`)."""
    drop = {*worktrees.ENV_LEAKS, "DISCIPLINE_RUN"}
    return {**{k: v for k, v in os.environ.items() if k not in drop}, **more}


def run(argv: list[str], cwd: Path, **more: str) -> subprocess.CompletedProcess:
    return subprocess.run(argv, cwd=cwd, capture_output=True, text=True, env=clean_env(**more))


def must(r: subprocess.CompletedProcess, what: str) -> str:
    if r.returncode != 0:
        raise SetupError(f"{what}: {(r.stderr or r.stdout).strip()[-400:]}")
    return r.stdout.strip()


def checkout(root: Path, dest: Path, tree: str | None = None, commit: str | None = None, message: str = "") -> str:
    """A clean repository at `dest` whose branch `main` is at `commit`, or at a new commit of `tree`
    (`message`), its objects borrowed from the repository at `root` (alternates). Returns the commit."""
    objects = must(git(root, "rev-parse", "--path-format=absolute", "--git-common-dir"), f"{root}: not a git repository")
    dest.mkdir(parents=True)
    must(run(["git", "init", "-q", "-b", "main"], dest), "git init")
    (dest / ".git/objects/info").mkdir(parents=True, exist_ok=True)
    (dest / ".git/objects/info/alternates").write_text(str(Path(objects) / "objects") + "\n")
    for key, value in (("user.name", "bench"), ("user.email", "bench@example.invalid"), ("commit.gpgsign", "false")):
        must(run(["git", "config", key, value], dest), "git config")
    if tree is not None:
        commit = must(run(["git", "commit-tree", tree, "-m", message], dest, **IDENTITY), f"tree {tree}")
    must(run(["git", "reset", "-q", "--hard", str(commit)], dest), f"checkout of {commit}")
    return str(commit)


def resolve_commit(root: Path, rev: str) -> str:
    """The full SHA of the commit `rev` names in the repository at `root`."""
    return must(git(root, "rev-parse", "--verify", "--quiet", f"{rev}^{{commit}}"), f"no commit {rev!r} in {root}")


def find_case(path: Path, case_id: str) -> dict:
    try:
        rows = review.read_jsonl(path)
    except (OSError, ValueError) as e:
        raise SetupError(f"{path}: {e}") from e
    for row in rows:
        if row.get("id") == case_id:
            return row
    raise SetupError(f"no case {case_id} in {path}")


def case_lenses(work: Path, unit: str) -> list[str]:
    """The lenses the case's unit has in the checkout's own units config."""
    units = config.load("units", work, validate=False)
    for u in units.get("units") or []:
        if isinstance(u, dict) and u.get("id") == unit:
            return list(u.get("lenses") or [])
    raise SetupError(f"no unit {unit} in the case's {config.rel('units', work)}")


def write_json_configs(work: Path) -> list[str]:
    """The JSON configs 0.8.1 reads, in place of the YAML ones where the checkout has only those (one source
    of truth, as a project on 0.8.1 has it); the files written."""
    written = []
    for base in JSON_CONFIGS.values():
        y, j = work / f"{base}.yaml", work / f"{base}.json"
        if y.is_file() and not j.exists():
            value, _ = config.parse(y.read_text(encoding="utf-8"), f"{base}.yaml")
            j.write_text(json.dumps(value, indent=2) + "\n")
            y.unlink()
            written.append(f"{base}.json")
    return written


def setup(work: Path, cli: Path, case: dict, arm: str) -> dict:
    """The setup commit: the configs the arm reads, every pair baselined, the case's unit requeued in full."""
    lenses = case_lenses(work, case["unit"])
    if not lenses:
        raise SetupError(f"unit {case['unit']} has no lenses")
    written = write_json_configs(work) if arm == WORKFLOW else []
    must(run([str(cli), "review", "baseline", "--reason", REASON], work), "review baseline")
    must(run([str(cli), "review", "requeue", "--unit", case["unit"], *[x for l in lenses for x in ("--lens", l)],
              "--reason", REASON], work), "review requeue")
    must(run(["git", "add", "-A"], work), "git add")
    must(run(["git", "commit", "-q", "--no-verify", "-m", f"bench setup: only {case['unit']} pending"], work, **IDENTITY), "setup commit")
    return {"lenses": lenses, "written": written}


def workflow_argv(claude: str, plugin_dir: Path) -> list[str]:
    """0.8.1's review loop under `claude -p`, as darkbench's `discipline` adapter starts the build loop."""
    return [claude, "-p", "--output-format", "stream-json", "--verbose", "--permission-mode", "bypassPermissions",
            "--no-session-persistence", "--plugin-dir", str(plugin_dir), "--", PROMPT]


def runner_argv(cli: Path, unit: str, budget_usd: float | None = None) -> list[str]:
    """`discipline run review` from the pinned checkout, on the case's unit only."""
    budget = ["--budget", f"usd={budget_usd:g}"] if budget_usd is not None else []
    return [str(cli), "run", "review", "--foreground", "--json", "--units", unit, *budget]


def jsonl_lines(text: str) -> list[dict]:
    """The JSON objects among `text`'s lines (anything else skipped: a harness's stray output)."""
    out = []
    for line in text.splitlines():
        try:
            value = json.loads(line)
        except ValueError:
            continue
        if isinstance(value, dict):
            out.append(value)
    return out


def findings_of(rows: list[dict]) -> list[dict]:
    """One finding per unit, file and title (its latest row), with the fields the matcher reads."""
    latest: dict[tuple, dict] = {}
    for r in rows:
        if isinstance(r, dict) and r.get("title"):
            latest[(r.get("unit"), r.get("file"), r.get("title"))] = {k: r.get(k) for k in FINDING}
    return list(latest.values())


def step_totals(steps: list[dict]) -> dict:
    """The number of steps, their summed seconds and cost (None when no step had one), and whether every
    step had a cost."""
    steps = [s for s in steps if isinstance(s, dict)]
    seconds = [s["seconds"] for s in steps if isinstance(s.get("seconds"), (int, float)) and not isinstance(s.get("seconds"), bool)]
    costs = [s["cost"] for s in steps if isinstance(s.get("cost"), (int, float)) and not isinstance(s.get("cost"), bool)]
    return {"steps": len(steps), "stepSeconds": round(sum(seconds), 1) if seconds else None,
            "stepCost": round(sum(costs), 6) if costs else None, "costComplete": bool(steps) and len(costs) == len(steps)}


def read_new(path: Path, before: int) -> list[dict]:
    """The rows of a JSONL file past its first `before` lines."""
    if not path.is_file():
        return []
    return jsonl_lines("\n".join(path.read_text(encoding="utf-8").splitlines()[before:]))


def line_count(path: Path) -> int:
    return len(path.read_text(encoding="utf-8").splitlines()) if path.is_file() else 0


def collect_workflow(stdout: str, code: int, work: Path, marks: dict) -> dict:
    """The workflow arm's findings (the history rows it wrote), its step lines, and the cost and time
    `claude -p`'s result line reported."""
    result = next((e for e in reversed(jsonl_lines(stdout)) if e.get("type") == "result"), None)
    steps = [r for r in read_new(work / RUNS_LOG, marks["runs"]) if r.get("kind") == "step"]
    out = {"findings": findings_of(read_new(work / HISTORY, marks["history"])), **step_totals(steps), "harness": None}
    if result is None:
        return {**out, "ok": False, "error": f"claude exited {code} without a result line"}
    cost = result.get("total_cost_usd")
    out["harness"] = {"cost": cost, "seconds": (result["duration_ms"] / 1000 if isinstance(result.get("duration_ms"), (int, float)) else None),
                      "turns": result.get("num_turns"), "subtype": result.get("subtype")}
    failed = code != 0 or result.get("is_error") is True
    return {**out, "ok": not failed, **({"error": f"claude: {result.get('subtype') or 'error'} (exit {code})"} if failed else {})}


def collect_runner(stdout: str, code: int) -> dict:
    """The runner arm's findings (its result's `outcomes`) and its step lines (the result's `agentSteps`,
    the lines it logs in the runs log)."""
    result = next((e for e in reversed(jsonl_lines(stdout)) if "runId" in e), None)
    if result is None:
        return {"findings": [], **step_totals([]), "harness": None, "ok": False,
                "error": f"discipline run review exited {code} without a result: {stdout.strip()[-300:]}"}
    out = {"findings": findings_of(result.get("outcomes") or []), **step_totals(result.get("agentSteps") or []),
           "harness": None, "runId": result.get("runId")}
    failed = code != 0 or bool(result.get("aborted")) or bool(result.get("failedUnits"))
    why = result.get("reason") or (f"units not finished: {', '.join(result['failedUnits'])}" if result.get("failedUnits") else f"exit {code}")
    return {**out, "ok": not failed, **({"error": f"discipline run review: {why}"} if failed else {})}


def cost_of(collected: dict) -> tuple[float | None, str | None]:
    """The case's cost and where it came from: the harness's own total, else the steps' sum."""
    harness = collected.get("harness") or {}
    if isinstance(harness.get("cost"), (int, float)):
        return float(harness["cost"]), "harness"
    if collected.get("stepCost") is not None:
        return collected["stepCost"], "steps"
    return None, None


def review_case(root: Path, case: dict, arm: str, commit: str, results: Path, claude: str = "claude",
                budget_usd: float | None = None, keep: bool = False, preregistration: str | None = None) -> dict:
    """Review `case` with `arm` in a clean checkout, append its results line to `results`, and return it
    (with `preregistration`, the hash it ran under). The checkout and the pinned discipline are removed
    after, unless `keep`."""
    scratch = Path(tempfile.mkdtemp(prefix=f"bench-{case['id']}-"))
    work, pinned_dir = scratch / "case", scratch / "discipline"
    try:
        checkout(root, pinned_dir, commit=commit)
        checkout(root, work, tree=case["tree"], message=f"bench case {case['id']}: the tree {case['tree']}")
        cli = pinned_dir / PLUGIN / "bin/discipline"
        if not cli.is_file():
            raise SetupError(f"commit {commit} has no {PLUGIN}/bin/discipline")
        prepared = setup(work, cli, case, arm)
        marks = {"history": line_count(work / HISTORY), "runs": line_count(work / RUNS_LOG)}
        argv = workflow_argv(claude, pinned_dir / PLUGIN) if arm == WORKFLOW else runner_argv(cli, case["unit"], budget_usd)
        started = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        clock = time.monotonic()
        try:
            proc = run(argv, work)
            code, stdout, stderr = proc.returncode, proc.stdout, proc.stderr
        except OSError as e:
            code, stdout, stderr = 127, "", str(e)
        seconds = round(time.monotonic() - clock, 1)
        collected = collect_workflow(stdout, code, work, marks) if arm == WORKFLOW else collect_runner(stdout, code)
        raw = keep_raw(results.parent / "raw", f"{case['id']}-{arm}-{started.replace(':', '')}",
                       stdout + (f"\n--- stderr ---\n{stderr}" if stderr else ""))
        cost, source = cost_of(collected)
        line = {"case": case["id"], "arm": arm, "commit": commit, "tree": case["tree"], "unit": case["unit"],
                "lens": case.get("lens"), "lenses": prepared["lenses"], "configsWritten": prepared["written"],
                "started": started, "seconds": seconds, "cost": cost, "costSource": source, "exit": code,
                "command": argv, "raw": os.path.relpath(raw, results.parent), "preregistration": preregistration,
                **collected}
        line["found"] = len(line["findings"])
        results.parent.mkdir(parents=True, exist_ok=True)
        with results.open("a", encoding="utf-8") as f:
            f.write(json.dumps(line, sort_keys=True) + "\n")
        return line
    finally:
        if keep:
            print(f"kept: {scratch}", file=sys.stderr)
        else:
            shutil.rmtree(scratch, ignore_errors=True)


def keep_raw(folder: Path, stem: str, text: str) -> Path:
    """Write `text` to a new file `<stem>.out` in `folder` (`<stem>-2.out`, `-3`, ... when taken), never
    replacing an earlier attempt's output, and return its path."""
    folder.mkdir(parents=True, exist_ok=True)
    n = 1
    while True:
        path = folder / (f"{stem}.out" if n == 1 else f"{stem}-{n}.out")
        try:
            with path.open("x", encoding="utf-8") as f:
                f.write(text)
            return path
        except FileExistsError:
            n += 1


def default_cases() -> Path:
    sampled = HERE / "cases" / "sample.jsonl"
    return sampled if sampled.is_file() else HERE / "cases" / "cases.jsonl"


def cmd_review(a: argparse.Namespace) -> int:
    root = Path(a.root).resolve()
    if a.arm == RUNNER and not a.commit:
        print("review: the runner arm needs --commit (the discipline commit it runs, §3.4)", file=sys.stderr)
        return 2
    if a.budget_usd is not None and (a.arm != RUNNER or a.budget_usd <= 0):
        print("review: --budget-usd is the runner arm's, and positive", file=sys.stderr)
        return 2
    try:
        _, registered = prereg.read(Path(a.preregistration) if a.preregistration else PREREGISTRATION)
        case = find_case(Path(a.cases) if a.cases else default_cases(), a.case)
        commit = resolve_commit(root, a.commit or V081)
        line = review_case(root, case, a.arm, commit, Path(a.results) if a.results else HERE / "results" / "review.jsonl",
                           claude=a.claude, budget_usd=a.budget_usd, keep=a.keep, preregistration=registered)
    except (SetupError, config.ConfigError, ValueError) as e:
        print(f"review: {e}", file=sys.stderr)
        return 2
    if a.json:
        print(json.dumps(line, sort_keys=True))
    else:
        cost = "unknown" if line["cost"] is None else f"${line['cost']:.2f} ({line['costSource']})"
        print(f"{line['case']} {line['arm']}: {line['found']} findings, {line['seconds']} s, {cost}"
              + ("" if line["ok"] else f"; failed: {line.get('error')}"))
    return 0 if line["ok"] else 1


def analysis_settings(a: argparse.Namespace, registered: dict) -> tuple[dict, list[str]]:
    """The report's settings: the pre-registered `[analysis]`, each flag given in its place, and the flags
    that depart from it (`--seed 7 (registered 0)`)."""
    settings = {"window": 5, "resamples": 2000, "seed": 0, "level": 0.9, **prereg.analysis(registered)}
    departures = []
    for key in ("window", "resamples", "seed"):
        given = getattr(a, key)
        if given is None:
            continue
        if given != settings[key]:
            departures.append(f"--{key} {given} (registered {settings[key]})")
        settings[key] = given
    return settings, departures


def cmd_preregistration(a: argparse.Namespace) -> int:
    path = Path(a.preregistration) if a.preregistration else PREREGISTRATION
    try:
        data, registered = prereg.read(path)
    except prereg.PreregError as e:
        print(f"preregistration: {e}", file=sys.stderr)
        return 2
    still = prereg.open_items(data)
    if a.json:
        print(json.dumps({"file": str(path), "hash": registered, "open": still}, sort_keys=True))
    else:
        print(registered)
        if still:
            print(f"still open: {', '.join(still)}")
    return 0


def cmd_report(a: argparse.Namespace) -> int:
    import report  # bench/report.py, beside this script
    if (a.window is not None and a.window < 0) or (a.resamples is not None and a.resamples < 1) or a.arms[0] == a.arms[1]:
        print("report: --window is at least 0, --resamples at least 1, and the two arms differ", file=sys.stderr)
        return 2
    try:
        data, registered = prereg.read(Path(a.preregistration) if a.preregistration else PREREGISTRATION)
    except prereg.PreregError as e:
        print(f"report: {e}", file=sys.stderr)
        return 2
    settings, departures = analysis_settings(a, data)
    cases_dir = HERE / "cases"
    paths = [Path(a.results) if a.results else HERE / "results" / "review.jsonl",
             Path(a.cases) if a.cases else cases_dir / "cases.jsonl",
             Path(a.non_issues) if a.non_issues else cases_dir / "non-issues.jsonl"]
    try:
        for path in paths:
            if not path.is_file():
                raise OSError(f"no file {path}")
        # results lines have no `at`, so they stay in the file's order: attempts are numbered in the order they ran
        results, cases, non_issues = (review.read_jsonl(path) for path in paths)
    except (OSError, ValueError) as e:
        print(f"report: {e}", file=sys.stderr)
        return 2
    registered_review = data.get("review") or {}
    registration = {"hash": registered, "commits": data.get("commits") or {}, "cases": registered_review.get("cases") or [],
                    "attempts": registered_review.get("attempts")}
    out = report.report(results, cases, non_issues, tuple(a.arms), window=settings["window"], resamples=settings["resamples"],
                        seed=settings["seed"], level=settings["level"], prereg=registration)
    out["preregistration"].update({"departures": departures, "open": prereg.open_items(data)})
    print(json.dumps(out, sort_keys=True) if a.json else report.render(out))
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
    r = sub.add_parser("review", help="review one case with one arm, in a clean checkout at its tree")
    r.add_argument("case", help="the case's id")
    r.add_argument("--arm", required=True, choices=ARMS)
    r.add_argument("--commit", help="the discipline commit the arm runs (runner: required; workflow: v0.8.1's)")
    r.add_argument("--root", default=str(REPO), help="the repository the case's tree and the commit are in (default: this one)")
    r.add_argument("--cases", help="the cases file (default: bench/cases/sample.jsonl, else cases.jsonl)")
    r.add_argument("--results", help="the results file a line is appended to (default: bench/results/review.jsonl)")
    r.add_argument("--preregistration", help="the pre-registration whose hash the line carries (default: bench/preregistration.toml)")
    r.add_argument("--budget-usd", type=float, help="the runner arm's budget (list-price dollars)")
    r.add_argument("--claude", default="claude", help="the claude executable the workflow arm runs")
    r.add_argument("--keep", action="store_true", help="keep the checkout and print where it is")
    r.add_argument("--json", action="store_true", help="print the results line")
    t = sub.add_parser("report", help="the paired comparison of the arms' reviews: matches, differences, intervals")
    t.add_argument("--results", help="the results file (default: bench/results/review.jsonl)")
    t.add_argument("--cases", help="the cases file (default: bench/cases/cases.jsonl)")
    t.add_argument("--non-issues", help="the known non-issues file (default: bench/cases/non-issues.jsonl)")
    t.add_argument("--arms", nargs=2, default=[RUNNER, WORKFLOW], metavar=("A", "B"),
                   help="the arms compared, the difference A - B (default: runner workflow-0.8.1)")
    t.add_argument("--preregistration", help="the pre-registration whose data is read (default: bench/preregistration.toml)")
    t.add_argument("--window", type=int, help="how many lines a finding may be from its case's (default: the pre-registered, 5)")
    t.add_argument("--resamples", type=int, help="the bootstrap's resamples (default: the pre-registered, 2000)")
    t.add_argument("--seed", type=int, help="the bootstrap's seed (default: the pre-registered, 0)")
    t.add_argument("--json", action="store_true", help="print the report as JSON")
    g = sub.add_parser("preregistration", help="the pre-registration's hash, and the values still open")
    g.add_argument("--preregistration", help="the file (default: bench/preregistration.toml)")
    g.add_argument("--json", action="store_true", help="print the file, hash and open values as JSON")
    a = p.parse_args(argv)
    return {"harvest": cmd_harvest, "review": cmd_review, "report": cmd_report,
            "preregistration": cmd_preregistration}[a.command](a)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
