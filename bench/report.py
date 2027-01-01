"""The review half's matcher and report (docs/proposals/runner-benchmark.md §3.3 matching, §3.6 the report;
task runner-benchmark/04). Standard library only, Python 3.10+; `bench.py report` is its command.

**Matching, without a judge** (docs/proposals/evals.md §2): a finding raised in a review is held against
the targets of that review: the case it reviewed, the other cases and the known non-issues harvested on
the same tree and unit. A target *fits* a finding when their files are the same and the finding's line is
within `window` lines of the target's (line drift: the code moved a little, or the reviewer pointed at the
line above). Among the fitting targets:

- exactly one with the finding's kind: the finding **matches** it;
- more than one with its kind (a case and a non-issue on nearby lines): **ambiguous**, counted, not guessed;
- none with its kind, but one whose kind is unknown (a finding recorded before kinds existed), or the
  finding has the file and kind but no line: **ambiguous**;
- only fits of another kind: **near** (file and line right, kind wrong), shown but not a match;
- no fit: **unmatched**.

A review **found** its case when any of its findings matches the case (two findings on one line count it
once). Kinds compare as the plugin records them (`review.slug`, `unknown` without one).

**The report**, per measure (recall; known non-issues raised, distinct; all findings raised; cost; time):
each arm's figure is the mean over cases of the case's mean over its attempts; the difference is
`arms[0] − arms[1]` over the cases both arms have a value for, with a 90% paired bootstrap interval
(percentile, cases resampled with replacement, seeded) and its width; beside it each arm's spread between
attempts (the range of the figure computed per attempt: attempt k is the k-th successful review of a case
by that arm). Flags: an interval that excludes 0 (`higher`: arms[0] is higher, `lower`), and one wider
than the larger arm's spread (`tooWide`; unknown without two attempts). No margin and no verdict (§Q-a 1).

**The pre-registration** (bench/preregistration.toml, bench/prereg.py; task runner-benchmark/05): given
one, the report reads only its data: the lines carrying its hash, run at the commit registered for their
arm and on a registered case (while those are still open, any). The rest are refused and counted, with
each other hash seen (`none` for lines without one) and how many lines carry it. When it registers the
attempts per case and arm, only the first that many successful lines of a case and arm (in the results'
order) are read; the rest are refused as `extraAttempt`, so re-running chosen cases can't shift their
means (assumed 2027-01-01, not confirmed; docs/assumptions/runner-benchmark.md).
"""

from __future__ import annotations

import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "plugins/discipline/src"))
from discipline import review  # noqa: E402  (the plugin's library from this checkout: kinds as it records them)

WINDOW = 5
RESAMPLES = 2000
LEVEL = 0.90
MEASURES = ("recall", "nonIssues", "findings", "cost", "seconds")
LABELS = {"recall": "recall (case found)", "nonIssues": "known non-issues raised", "findings": "all findings raised",
          "cost": "cost (list-price $)", "seconds": "time (s)"}


# ---- matching ------------------------------------------------------------------------------------------------

def norm_path(path) -> str | None:
    if not isinstance(path, str) or not path.strip():
        return None
    p = path.strip().replace("\\", "/")
    while p.startswith("./"):
        p = p[2:]
    return p


def norm_kind(kind) -> str:
    return review.slug(kind) or review.UNKNOWN_KIND


def line_of(value) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 1 else None


def classify(finding: dict, targets: list[dict], window: int = WINDOW) -> tuple[str, list[int]]:
    """How `finding` stands against `targets` (each with file, line, kind): ("matched", [its index]),
    ("ambiguous", [the candidates]), ("near", [the fits of another kind]) or ("unmatched", [])."""
    file, line, kind = norm_path(finding.get("file")), line_of(finding.get("line")), norm_kind(finding.get("kind"))
    if file is None:
        return "unmatched", []
    same_file = [i for i, t in enumerate(targets) if norm_path(t.get("file")) == file]
    if line is None:
        loose = [i for i in same_file if kind != review.UNKNOWN_KIND and norm_kind(targets[i].get("kind")) == kind]
        return ("ambiguous", loose) if loose else ("unmatched", [])
    fits = [i for i in same_file if line_of(targets[i].get("line")) is not None
            and abs(line_of(targets[i].get("line")) - line) <= window]
    if not fits:
        return "unmatched", []
    if kind == review.UNKNOWN_KIND:
        return "ambiguous", fits
    same = [i for i in fits if norm_kind(targets[i].get("kind")) == kind]
    if len(same) == 1:
        return "matched", same
    if len(same) > 1:
        return "ambiguous", same
    unknown = [i for i in fits if norm_kind(targets[i].get("kind")) == review.UNKNOWN_KIND]
    if unknown:
        return "ambiguous", unknown
    return "near", fits


def targets_of(case: dict, cases: list[dict], non_issues: list[dict]) -> list[dict]:
    """The targets of a review of `case`: the case first, then the other cases and the known non-issues
    on its tree and unit, each tagged `role` (case | otherCase | nonIssue)."""
    def same(t: dict) -> bool:
        return t.get("tree") == case.get("tree") and t.get("unit") == case.get("unit")
    out = [{**case, "role": "case"}]
    out += [{**c, "role": "otherCase"} for c in cases if same(c) and c.get("id") != case.get("id")]
    out += [{**n, "role": "nonIssue"} for n in non_issues if same(n)]
    return out


def match_review(line: dict, case: dict, cases: list[dict], non_issues: list[dict], window: int = WINDOW) -> dict:
    """One review's outcome: whether it found its case, the known non-issues it raised (distinct), how many
    findings it raised, and how many of them were ambiguous, near or unmatched."""
    targets = targets_of(case, cases, non_issues)
    found, raised = False, set()
    counts = {"matched": 0, "ambiguous": 0, "near": 0, "unmatched": 0}
    ambiguous = []
    findings = [f for f in line.get("findings") or [] if isinstance(f, dict)]
    for f in findings:
        how, which = classify(f, targets, window)
        counts[how] += 1
        if how == "matched":
            t = targets[which[0]]
            found = found or t["role"] == "case"
            if t["role"] == "nonIssue":
                raised.add(t.get("id"))
        elif how == "ambiguous":
            ambiguous.append({"file": f.get("file"), "line": f.get("line"), "kind": f.get("kind"), "title": f.get("title"),
                              "candidates": [{"role": targets[i]["role"], "id": targets[i].get("id"),
                                              "line": targets[i].get("line"), "kind": targets[i].get("kind")} for i in which]})
    return {"found": found, "nonIssues": len(raised), "findings": len(findings), **counts, "ambiguousFindings": ambiguous}


# ---- statistics ----------------------------------------------------------------------------------------------

def mean(xs: list[float]) -> float:
    return sum(xs) / len(xs)


def quantile(sorted_xs: list[float], q: float) -> float:
    """The q-quantile of sorted values, interpolated linearly between order statistics (Hyndman and Fan's
    type 7, the default of R and numpy)."""
    if not sorted_xs:
        raise ValueError("no values")
    h = (len(sorted_xs) - 1) * q
    lo = int(h)
    hi = min(lo + 1, len(sorted_xs) - 1)
    return sorted_xs[lo] + (h - lo) * (sorted_xs[hi] - sorted_xs[lo])


def paired_bootstrap(a: list[float], b: list[float], resamples: int = RESAMPLES, seed: int = 0,
                     level: float = LEVEL) -> dict:
    """The paired percentile bootstrap over cases: `a[i]` and `b[i]` are one case's figures for two arms.
    Cases are resampled with replacement `resamples` times (with `seed`); each arm's mean and the mean of
    the differences a − b get the central `level` interval of their resampled values."""
    if len(a) != len(b) or not a:
        raise ValueError("paired samples need the same, non-zero number of cases")
    n, rng = len(a), random.Random(seed)
    d = [x - y for x, y in zip(a, b)]
    ma, mb, md = [], [], []
    for _ in range(resamples):
        idx = [rng.randrange(n) for _ in range(n)]
        ma.append(mean([a[i] for i in idx]))
        mb.append(mean([b[i] for i in idx]))
        md.append(mean([d[i] for i in idx]))
    tail = (1 - level) / 2

    def interval(est: float, values: list[float]) -> dict:
        values.sort()
        lo, hi = quantile(values, tail), quantile(values, 1 - tail)
        return {"estimate": est, "low": lo, "high": hi, "width": hi - lo}
    return {"cases": n, "a": interval(mean(a), ma), "b": interval(mean(b), mb), "difference": interval(mean(d), md)}


def spread(per_attempt: dict[int, list[float]]) -> float | None:
    """The range of an arm's figure across attempts (each attempt's mean over the cases it has), None
    with fewer than two attempts."""
    figures = [mean(v) for v in per_attempt.values() if v]
    return max(figures) - min(figures) if len(figures) >= 2 else None


def flags(difference: dict, spreads: list[float | None]) -> dict:
    """`excludesZero`: higher | lower | None; `tooWide`: the interval is wider than the larger arm's
    spread (None when no arm has two attempts)."""
    side = "higher" if difference["low"] > 0 else "lower" if difference["high"] < 0 else None
    known = [s for s in spreads if s is not None]
    return {"excludesZero": side, "tooWide": (difference["width"] > max(known)) if known else None}


# ---- the report ----------------------------------------------------------------------------------------------

def measure_values(outcome: dict, line: dict) -> dict:
    cost, seconds = line.get("cost"), line.get("seconds")
    num = (lambda v: float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None)
    return {"recall": 1.0 if outcome["found"] else 0.0, "nonIssues": float(outcome["nonIssues"]),
            "findings": float(outcome["findings"]), "cost": num(cost), "seconds": num(seconds)}


def refused_by(line: dict, prereg: dict) -> str | None:
    """Why a results line is not data of the pre-registration `prereg` ({hash, commits, cases}), or None:
    `otherPreregistration` (another hash, or none), `otherCommit` (its arm ran another commit than the one
    registered for it), `unregisteredCase` (a case not among the registered ones). An empty commit or case
    list registers nothing yet, and refuses nothing."""
    if line.get("preregistration") != prereg["hash"]:
        return "otherPreregistration"
    registered = (prereg.get("commits") or {}).get(line.get("arm"))
    if registered and line.get("commit") != registered:
        return "otherCommit"
    if prereg.get("cases") and line.get("case") not in prereg["cases"]:
        return "unregisteredCase"
    return None


def report(results: list[dict], cases: list[dict], non_issues: list[dict], arms: tuple[str, str],
           window: int = WINDOW, resamples: int = RESAMPLES, seed: int = 0, level: float = LEVEL,
           prereg: dict | None = None) -> dict:
    """The report of §3.6 from the results lines of `bench.py review`: per measure, each arm's figure with
    its interval, the difference arms[0] − arms[1] with its interval and width, each arm's spread between
    attempts, and the flags; with the matcher's counts per arm and what was left out, and why. With
    `prereg` ({hash, commits, cases, attempts?}, bench/prereg.py), the lines that are not its data are refused
    first and counted (`refused`, with the other hashes seen and how many lines carry each); with `attempts`
    registered, the successful lines of a case and arm past that many are refused too (`extraAttempt`, a key
    present only then)."""
    by_id = {c.get("id"): c for c in cases}
    skipped = {"unknownCase": 0, "otherArm": 0, "failed": {a: 0 for a in arms}}
    refused = {"otherPreregistration": 0, "otherCommit": 0, "unregisteredCase": 0, "hashes": {}}
    if prereg is not None:
        limit = prereg.get("attempts")
        limit = limit if isinstance(limit, int) and not isinstance(limit, bool) and limit >= 1 else None
        if limit is not None:
            refused["extraAttempt"] = 0
        taken: dict[tuple, int] = {}
        kept = []
        for line in results:
            why = refused_by(line, prereg)
            if why is None and limit is not None and line.get("ok"):
                key = (line.get("case"), line.get("arm"))
                taken[key] = taken.get(key, 0) + 1
                if taken[key] > limit:
                    why = "extraAttempt"
            if why is None:
                kept.append(line)
                continue
            refused[why] += 1
            if why == "otherPreregistration":
                other = line.get("preregistration")
                key = other if isinstance(other, str) and other else "none"
                refused["hashes"][key] = refused["hashes"].get(key, 0) + 1
        results = kept
    # values[arm][case] = [measures of each successful attempt, in the results' order]
    values: dict[str, dict[str, list[dict]]] = {a: {} for a in arms}
    matcher = {a: {"reviews": 0, "matched": 0, "ambiguous": 0, "near": 0, "unmatched": 0} for a in arms}
    ambiguous = []
    commits = {a: set() for a in arms}
    for line in results:
        arm = line.get("arm")
        if arm not in arms:
            skipped["otherArm"] += 1
            continue
        case = by_id.get(line.get("case"))
        if case is None:
            skipped["unknownCase"] += 1
            continue
        if not line.get("ok"):
            skipped["failed"][arm] += 1
            continue
        outcome = match_review(line, case, cases, non_issues, window)
        m = matcher[arm]
        m["reviews"] += 1
        for k in ("matched", "ambiguous", "near", "unmatched"):
            m[k] += outcome[k]
        ambiguous += [{"case": case.get("id"), "arm": arm, **a} for a in outcome["ambiguousFindings"]]
        if line.get("commit"):
            commits[arm].add(line["commit"])
        values[arm].setdefault(case["id"], []).append(measure_values(outcome, line))
    measures = {}
    for name in MEASURES:
        per_case = {a: {c: [v[name] for v in vs if v[name] is not None] for c, vs in values[a].items()} for a in arms}
        paired = sorted(c for c in per_case[arms[0]] if per_case[arms[0]][c] and per_case[arms[1]].get(c))
        spreads = []
        for a in arms:
            attempts: dict[int, list[float]] = {}
            for c in paired:
                for k, v in enumerate(per_case[a][c]):
                    attempts.setdefault(k + 1, []).append(v)
            spreads.append(spread(attempts))
        row = {"label": LABELS[name], "cases": len(paired), "spread": dict(zip(arms, spreads))}
        if paired:
            boot = paired_bootstrap([mean(per_case[arms[0]][c]) for c in paired], [mean(per_case[arms[1]][c]) for c in paired],
                                    resamples, seed, level)
            row.update({arms[0]: boot["a"], arms[1]: boot["b"], "difference": boot["difference"],
                        **flags(boot["difference"], spreads)})
        measures[name] = row
    return {"arms": list(arms), "difference": f"{arms[0]} - {arms[1]}", "level": level, "resamples": resamples,
            "seed": seed, "window": window, "commits": {a: sorted(commits[a]) for a in arms}, "measures": measures,
            "matcher": matcher, "ambiguous": ambiguous, "skipped": skipped,
            "preregistration": None if prereg is None else {"hash": prereg["hash"], "refused": refused}}


def fmt(x: float | None) -> str:
    return "-" if x is None else f"{x:.3g}" if abs(x) < 1000 else f"{x:.0f}"


def render(r: dict) -> str:
    """The report as text: one block per measure, then the matcher's counts and what was left out."""
    a, b = r["arms"]
    out = [f"{r['difference']}, {round(r['level'] * 100)}% paired bootstrap intervals over cases "
           f"({r['resamples']} resamples, seed {r['seed']}); line window ±{r['window']}. No margin and no verdict: "
           "the maintainer judges."]
    pre = r.get("preregistration")
    if pre:
        out.append(f"pre-registration {pre['hash']}" + (f"; departs from it: {', '.join(pre['departures'])}"
                                                          if pre.get("departures") else ""))
        if pre.get("open"):
            out.append(f"  still open in it: {', '.join(pre['open'])}")
        n = pre["refused"]
        if n["otherPreregistration"]:
            seen = ", ".join(f"{h} ({c})" for h, c in sorted(n["hashes"].items()))
            out.append(f"  refused {n['otherPreregistration']} line{'s' if n['otherPreregistration'] != 1 else ''} "
                       f"from another pre-registration: {seen}")
        for key, what in (("otherCommit", "run at a commit other than their arm's registered one"),
                          ("unregisteredCase", "of cases not registered"),
                          ("extraAttempt", "past the registered attempts of their case and arm")):
            if n.get(key):
                out.append(f"  refused {n[key]} line{'s' if n[key] != 1 else ''} {what}")
    for name, m in r["measures"].items():
        out.append("")
        out.append(f"{m['label']}: {m['cases']} paired cases")
        if "difference" not in m:
            out.append("  no case reviewed by both arms")
            continue
        for arm in (a, b):
            f = m[arm]
            out.append(f"  {arm}: {fmt(f['estimate'])} [{fmt(f['low'])}, {fmt(f['high'])}]; spread between attempts "
                       f"{fmt(m['spread'][arm])}")
        d = m["difference"]
        notes = []
        if m["excludesZero"]:
            notes.append(f"excludes 0: {a} {m['excludesZero']}")
        if m["tooWide"]:
            notes.append("wider than the attempts' spread: too wide to read")
        elif m["tooWide"] is None:
            notes.append("no spread (fewer than two attempts)")
        out.append(f"  difference: {fmt(d['estimate'])} [{fmt(d['low'])}, {fmt(d['high'])}], width {fmt(d['width'])}"
                   + (f"; {'; '.join(notes)}" if notes else ""))
    out.append("")
    for arm, m in r["matcher"].items():
        out.append(f"matcher, {arm}: {m['reviews']} reviews; findings matched {m['matched']}, ambiguous {m['ambiguous']}, "
                   f"near (kind differs) {m['near']}, unmatched {m['unmatched']}")
    s = r["skipped"]
    out.append(f"left out: failed reviews {', '.join(f'{k} {v}' for k, v in s['failed'].items())}; unknown cases "
               f"{s['unknownCase']}; other arms {s['otherArm']}")
    return "\n".join(out)
