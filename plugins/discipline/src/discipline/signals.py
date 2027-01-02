"""The method's signals, computed from what the repository already records: `discipline retro`.

    discipline retro [--since YYYY-MM-DD] [--json]

Nothing is stored for it and nothing calls a model: the review history and ledger, the runs log, the
tasks, the assumption checklists, the proposals and git are read, and every signal is worked out from
them (docs/proposals/feedback-loop.md §3). Markdown for people; `--json` for /discipline:retro and
`discipline report`. `--since` keeps what happened on or after that day (UTC); coverage is always now.

A signal with too little data says so (`status`) instead of showing a misleading number: its ratios
are null until it has at least `minimum` data points.

JSON (stable keys; a new key may be added, none is renamed or removed without a migration note):

    {"version": 1, "generated": ms, "since": "YYYY-MM-DD" | null, "reworkDays": N,
     "escapedDays": N,
     "signals": {<name>: {"title", "from", "action", "status": "ok" | "little" | "none",
                          "note", "n", "minimum", ...the signal's own keys}}}

Times are milliseconds since the epoch (UTC), durations in days (one decimal); `weeks` are ISO weeks
("2026-W49"), every week from the first to the last with data, empty ones as zeros. The signals:

  findings     per lens: {lens, reviews, raised, fixed, refuted, rejected, questions, open,
               refutedShare}; `silent`: lenses reviewed that raised nothing; weeks: {week, raised,
               fixed, refuted, rejected}. A finding is one (unit, file, title), counted at its latest
               outcome: `refuted` is rejected by a verifier, `rejected` is rejected by the fixer
               (reason "fixer: ..."), `questions` are questions, assumptions and answers.
  kinds        kinds: {kind, count, lenses, units, fixed}, most frequent first; `repeated`: the kinds
               counted at least twice; `unknown`: findings recorded without a kind; weeks: {week,
               known, unknown}.
  assumptions  areas: {area, confirmed, changed, open, changedShare} (an area from the proposal's
               `area:`, `general` for general.md); answerDays and openDays: {n, median, max} (days
               from the day the commit that added the question was made to the day of its answer,
               and how long open ones have waited); weeks: {week, confirmed, changed}.
  tasks        runs, started (tasks build runs started), built, repairs, repairRate (repairs per task
               started), failing: [ids a build run started that are still building or blocked];
               weeks: {week, started, repairs}.
  flakes       reviewRuns, buildRuns, lenses: {lens, flakes}, steps: {step, flakes} (build steps
               whose agent returned nothing, by step name without the task); weeks: {week, flakes}.
  rework       days, taskCommits, lines, commits: {sha, task, taskCommit, at, lines, afterDays}
               (commits without a `Task:` trailer that changed lines a task's commit wrote within `days`
               of it, one entry per (commit, task commit); records under docs/, .agents/ and
               .discipline/review/ aside; `taskCommit` is the task's commit, `task` its `Task:` trailers,
               joined with commas when it has several), tasks: {task, lines}; weeks: {week, lines}.
  flow         tasks: {id, accepted, started, built, reviewed, waitDays, buildDays, reviewDays}
               (accepted is when the task file was first committed; reviewed is when the last of its
               units' lenses was reviewed after it was built, as `discipline tasks` judges it: when it
               was built if its units have no lenses); medianDays: {wait, build, review}.
  coverage     pairs, states: {ok, baseline, stale, never}, oldestDays, stale: {unit, lens, state,
               ageDays} for every pair not `ok`, oldest first.
  cost         review: {runs, agents, minutes, fixed, agentsPerRun, minutesPerRun, agentsPerFixed,
               minutesPerFixed}; build: {runs, agents, minutes, built, agentsPerRun, minutesPerRun,
               agentsPerTask, minutesPerTask}; fixed findings and built tasks count from the first
               run of that loop in the log (earlier work has no runs to divide); runs that didn't
               count their agents are left out of the agent figures, and so are the findings fixed and
               tasks built while such a run ran; ratios need `minimum` runs of
               that loop; weeks:
               {week, reviewAgents, reviewMinutes, fixed, buildAgents, buildMinutes, built}; steps: the
               agent steps of the runs log (`kind: step`), judged on their own like a signal (`title`,
               `status`, `n`, `minimum`...): failed (steps whose agent returned nothing), noTokens,
               noCost (steps the runtime reported no tokens or cost for), untimed (steps with no time:
               Claude Code's workflow runtime gives a script no clock), roles: {role, steps, seconds,
               medianSeconds, p90Seconds, failed, tokens, noTokens, cost, noCost, untimed} per role, most
               steps first; the median and the 90th percentile (nearest rank) need `minimum` timed steps of the role,
               tokens and cost are sums of what was reported (null when nothing was).
  gates        the gate runs of the runs log (`kind: gate`): runs, passed, failed (full gate runs);
               median (seconds, of the passing full runs: a failing run stops early); firstMedian,
               lastMedian (the earlier and later half of those runs), change (later over earlier),
               growing (change at least 1.25), advice (what to do when growing, else ""); affected:
               {n, median} of passing affected-only runs; weeks: {week, runs, median}. Ratios need
               `minimum` passing full runs.
  quality      first-time quality per batch size: sizes: {size, tasks, firstTime, firstTimeShare,
               findings, findingsPerTask, batches, batchesFirstTime, batchFirstTimeShare, reworkLines,
               reworkPerTask}; batch: {current, propose: "smaller" | "larger" | null, why}. A task counts
               once a `tasks built` gate verified it (first time: its first verification passed); its
               batch size is the number of tasks of the latest `build commit` gate that named it (1
               without one); a batch passes first time when its first commit gate passed; a confirmed
               finding (fixed or rejected by the fixer) counts for the task built last into its unit
               before it was raised; reworked lines for the batch size of the task commit they rework.
               A size's ratios need `minimum` tasks (batch shares `minimum` batches). Smaller is
               proposed when the current size is worse than one task at a time (a share 0.1 lower, or
               findings or reworked lines per task 25% and 0.5 higher); larger after 10 batches at the
               current size, none worse.
  verified     commits by their `Verified:` line (docs/proposals/gate-speed.md §3.8), merges aside, from
               the first commit carrying one: commits, verified (it names a check), none (`none`, with
               or without a reason), missing (no readable line), verifiedShare (verified over commits;
               needs `minimum` commits); stamps: {stamp, count} (each line as written the one way,
               `gate (cached)` apart from `gate`), checks: {check, count}, reasons: {reason, count} of
               the `none` lines; weeks: {week, verified, none, missing}.
  escaped      defects that got past review (docs/proposals/harness-independence.md §3.12): days (the
               window, `retro.escapedDays`), fixes (fix commits looked at: a `Fixes:` trailer, or a fix
               task's `Task:` trailer; merges aside), findings (confirmed findings the records place),
               untold, untoldWhy: {noLine, noTree, noPassTree} (findings they can't place), escaped,
               fromFixes, fromFindings, share (escaped over fixes plus findings placed; needs
               `minimum`); lenses: {lens, escaped}; events: {kind: "fix" | "finding", fix, escapedFrom,
               lens, at, afterDays, ...}: a fix's changed lines blamed to a reviewed commit (`Verified:`
               naming `review`, or a task commit whose units the ledger shows reviewed) within the
               window, {fix (sha), subject, fixes, fixTask, task, how: "verified" | "ledger", lines};
               a finding on a line the latest earlier pass of its lens already held, {fix (its title),
               unit, file, line, status, passedTree, passedAt; escapedFrom the commit of that tree,
               null when none}; weeks: {week, fixes, findings}.

The rework window is `retro.reworkDays` in .discipline/project.yaml (default 14); escaped defects
have a window of their own, `retro.escapedDays` (default 90): a defect is often found long after its review.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import statistics
import subprocess
import sys
from functools import partial
from pathlib import Path

from . import config, frontmatter, paths, review

VERSION = 1
DAY_MS = 24 * 60 * 60 * 1000
REWORK_DAYS = 14
ESCAPED_DAYS = 90  # docs/decisions/2026-12-30-escaped-defects-have-their-own-window-retro-escapeddays-90-d.md
RECORDS = ("docs/", ".agents/", *paths.prefixes("review", "project", "units"))  # rework counts code, not the records people answer in


def _record(name: str) -> str:
    """Review record `name` as the repository names it, in the place in use (`paths`)."""
    return paths.under("review", review.ROOT, name)


# The data points a signal needs before its ratios mean anything.
MINIMUM = {"findings": 10, "kinds": 5, "assumptions": 3, "tasks": 3, "flakes": 3, "rework": 1, "flow": 1,
           "coverage": 1, "cost": 2, "steps": review.TIMED_STEPS_MINIMUM, "gates": 6, "quality": 3,
           "verified": 5, "escaped": 5}
# Gate time: the full gate is growing when the median of its later half of passing runs is this many
# times the median of its earlier half.
GATE_GROWTH = 1.25
# First-time quality: a batch size is worse than one task at a time when a share (tasks verified first
# time, batch gates passing first time) drops by more than SHARE_DROP, or a count per task (confirmed
# findings, reworked lines) rises by more than PER_TASK_RISE of the baseline and by at least PER_TASK_MIN.
SHARE_DROP = 0.1
PER_TASK_RISE = 0.25
PER_TASK_MIN = 0.5
# Batches at the current size, all healthy, before retro may propose a larger one (decision
# 2026-12-14-gate-speed-answers-reviewers-always-know-why-code-changed.md).
GROW_AFTER = 10

ABOUT = {
    "findings": ("Findings funnel per lens", "review history and ledger",
                 "A noisy lens (many refuted); one that never finds anything"),
    "kinds": ("Repeated kinds of finding", "review history (`kind`)", "Move the check into the gate"),
    "assumptions": ("Assumptions confirmed vs changed", "docs/assumptions/, proposals' `area:`, git",
                    "A spec gap (an area guessed wrong); questions waiting too long"),
    "tasks": ("Tasks failing verification", "runs log (build runs), tasks",
              "Tasks too big; unclear acceptance"),
    "flakes": ("Verifier and step flakes", "runs log", "A confusing prompt"),
    "rework": ("Rework of agents' lines", "git (`Task:` trailers, blame)", "What the process missed"),
    "flow": ("Flow: accepted, built, reviewed", "tasks, git, review ledger", "Review falling behind"),
    "coverage": ("Review coverage", "review ledger, units", "Where the risk is now"),
    "cost": ("Cost per run, fixed finding and built task", "runs log, review history, tasks",
             "What a change costs"),
    "steps": ("Time and cost per agent step", "runs log (step lines)",
              "The roles that take longest or fail most: their prompts, their inputs, their model"),
    "gates": ("Gate time", "runs log (gate runs)",
              "A full gate that keeps getting slower (its later runs' median 25% above its earlier ones'): run "
              "only the affected checks while building, make the gate itself faster"),
    "quality": ("First-time quality per batch size", "runs log (gate runs), review history, tasks, git",
                "Smaller batches as soon as first-time quality drops below one task at a time; larger ones "
                "only after 10 healthy batches at the current size"),
    "verified": ("Commits verified", "git (`Verified:` lines)",
                 "Commits made with nothing run on them (`none`, or no line): the gate before every commit, and "
                 "people stamping their own (`discipline build stamp`)"),
    "escaped": ("Escaped defects", "git (`Fixes:` trailers, fix tasks, blame, `Verified:`), review history, ledger, trees",
                "What review let through: the cheapest check that would have stopped it (a gate check, the "
                "builder's brief or a principle, a checklist overlay for the lens that passed it)"),
}


# ---------------------------------------------------------------- small helpers

def week(ms: int) -> str:
    y, w, _ = dt.datetime.fromtimestamp(ms / 1000, dt.timezone.utc).date().isocalendar()
    return f"{y}-W{w:02d}"


def weeks(events: list[tuple[int, dict]], keys: tuple[str, ...]) -> list[dict]:
    """Sum each event's counts into its ISO week; every week from the first event's to the last's."""
    if not events:
        return []
    sums: dict[str, dict] = {}
    for at, counts in events:
        row = sums.setdefault(week(at), dict.fromkeys(keys, 0))
        for k in keys:
            row[k] += counts.get(k) or 0
    first = dt.datetime.fromtimestamp(min(a for a, _ in events) / 1000, dt.timezone.utc).date()
    last = dt.datetime.fromtimestamp(max(a for a, _ in events) / 1000, dt.timezone.utc).date()
    day = first - dt.timedelta(days=first.weekday())
    out = []
    while day <= last:
        label = week(int(dt.datetime(day.year, day.month, day.day, tzinfo=dt.timezone.utc).timestamp() * 1000))
        row = sums.get(label, dict.fromkeys(keys, 0))
        out.append({"week": label, **{k: round(v, 1) if isinstance(v, float) else v for k, v in row.items()}})
        day += dt.timedelta(days=7)
    return out


def days(ms: int | float) -> float:
    return round(ms / DAY_MS, 1)


def ratio(a: float, b: float, enough: bool, digits: int = 2) -> float | None:
    return round(a / b, digits) if enough and b else None


def spread(values: list[float]) -> dict:
    return {"n": len(values), "median": round(statistics.median(values), 1) if values else None,
            "max": round(max(values), 1) if values else None}


def judged(name: str, n: int, note_none: str, **body) -> dict:
    """A signal with its title, source, action and whether its data is enough."""
    title, source, action = ABOUT[name]
    minimum = MINIMUM[name]
    status = "none" if n == 0 else ("little" if n < minimum else "ok")
    note = {"none": note_none, "little": f"too little data to read: {n} of at least {minimum}", "ok": ""}[status]
    return {"title": title, "from": source, "action": action, "status": status, "note": note, "n": n,
            "minimum": minimum, **body}


def parse_date(text: str) -> int:
    """YYYY-MM-DD as milliseconds at the start of that day, UTC. ValueError otherwise."""
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", text or ""):
        raise ValueError(f"not a date (YYYY-MM-DD): {text!r}")
    d = dt.date.fromisoformat(text)
    return int(dt.datetime(d.year, d.month, d.day, tzinfo=dt.timezone.utc).timestamp() * 1000)


def stamp_ms(stamp: str) -> int:
    """A task's stamp in milliseconds: one parser, shared with `discipline tasks` (imported lazily, as
    imports between command modules are)."""
    from . import tasks
    return tasks.stamp_ms(stamp)


# ---------------------------------------------------------------- findings and kinds

def outcomes(history: list[dict]) -> list[dict]:
    """One entry per finding (unit, file, title): its latest row, with `kind` from its latest row that has
    one (an `answered` row appended by `assumptions settle` carries none) and `raisedAt`."""
    latest: dict[tuple, dict] = {}
    for h in sorted(history, key=lambda r: r.get("at") or 0):
        key = (h.get("unit"), h.get("file"), h.get("title"))
        prev = latest.get(key)
        kind = review.finding_kind(h)
        if kind == review.UNKNOWN_KIND and prev:
            kind = prev["kind"]
        latest[key] = {**h, "kind": kind, "raisedAt": prev["raisedAt"] if prev else h.get("at") or 0}
    return list(latest.values())


def category(row: dict) -> str:
    status = row.get("status")
    if status == "rejected":
        return "rejected" if str(row.get("reason") or "").startswith("fixer:") else "refuted"
    if status in ("question", "assumed", "answered") or (status == "open" and review.is_question(row)):
        return "questions"
    return "fixed" if status == "fixed" else "open"


FUNNEL = ("fixed", "refuted", "rejected", "questions", "open")


def findings(history: list[dict], ledger: list[dict], lenses: list[str], since: int = 0) -> dict:
    found = [f for f in outcomes(history) if (f.get("at") or 0) >= since]
    reviews: dict[str, int] = {}
    for r in ledger:
        if not r.get("requeue") and not r.get("baseline") and (r.get("at") or 0) >= since:
            reviews[r.get("lens")] = reviews.get(r.get("lens"), 0) + 1
    names = list(dict.fromkeys([*lenses, *sorted({str(f.get("lens")) for f in found if f.get("lens")}),
                                *sorted(k for k in reviews if k)]))
    enough = len(found) >= MINIMUM["findings"]
    rows = []
    for lens in names:
        mine = [f for f in found if f.get("lens") == lens]
        counts = {c: sum(1 for f in mine if category(f) == c) for c in FUNNEL}
        rows.append({"lens": lens, "reviews": reviews.get(lens, 0), "raised": len(mine), **counts,
                     "refutedShare": ratio(counts["refuted"], len(mine), enough)})
    silent = [r["lens"] for r in rows if r["reviews"] and not r["raised"]]
    events = [(f.get("at") or 0, {"raised": 1, category(f): 1}) for f in found]
    return judged("findings", len(found), f"no findings recorded yet ({_record('history.jsonl')})",
                  lenses=rows, silent=silent, weeks=weeks(events, ("raised", "fixed", "refuted", "rejected")))


def kinds(history: list[dict], since: int = 0) -> dict:
    found = [f for f in outcomes(history) if (f.get("at") or 0) >= since]
    known = [f for f in found if f["kind"] != review.UNKNOWN_KIND]
    by: dict[str, list[dict]] = {}
    for f in known:
        by.setdefault(f["kind"], []).append(f)
    rows = [{"kind": k, "count": len(fs), "lenses": sorted({str(f.get("lens")) for f in fs if f.get("lens")}),
             "units": sorted({str(f.get("unit")) for f in fs if f.get("unit")}),
             "fixed": sum(1 for f in fs if f.get("status") == "fixed")} for k, fs in by.items()]
    rows.sort(key=lambda r: (-r["count"], r["kind"]))
    events = [(f.get("at") or 0, {"known" if f["kind"] != review.UNKNOWN_KIND else "unknown": 1}) for f in found]
    none = ("no findings recorded yet" if not found else
            f"none of the {len(found)} findings has a kind (recorded before kinds existed)")
    return judged("kinds", len(known), none, kinds=rows, repeated=[r["kind"] for r in rows if r["count"] >= 2],
                  unknown=len(found) - len(known), weeks=weeks(events, ("known", "unknown")))


# ---------------------------------------------------------------- assumptions

def assumptions_signal(items: list[dict], now: int, since: int = 0) -> dict:
    """`items`: {area: [..], state: confirmed | changed | open | ..., asked: ms | None, answered: ms | None}
    (answered: the start of the day it was settled, UTC; None while it is ticked but not settled yet)."""
    answered = [i for i in items if i["state"] in ("confirmed", "changed")
                and (i.get("answered") or now) >= since]
    waiting = [i for i in items if i["state"] == "open"]
    enough = len(answered) >= MINIMUM["assumptions"]
    areas: dict[str, dict] = {}
    for i in answered + waiting:
        for a in i.get("area") or ["(none)"]:
            row = areas.setdefault(a, {"area": a, "confirmed": 0, "changed": 0, "open": 0})
            row[i["state"]] += 1
    for row in areas.values():
        row["changedShare"] = ratio(row["changed"], row["confirmed"] + row["changed"], enough)
    # The answer carries only its day: count from the start of the day it was asked.
    took = [max(0, i["answered"] - i["asked"] // DAY_MS * DAY_MS) / DAY_MS
            for i in answered if i.get("asked") and i.get("answered")]
    waited = [(now - i["asked"]) / DAY_MS for i in waiting if i.get("asked")]
    events = [(i["answered"], {i["state"]: 1}) for i in answered if i.get("answered")]
    none = ("no assumption answered yet" + (f"; {len(waiting)} open" if waiting else ""))
    return judged("assumptions", len(answered), none, areas=sorted(areas.values(), key=lambda r: r["area"]),
                  answerDays=spread(took), openDays=spread(waited), weeks=weeks(events, ("confirmed", "changed")))


# ---------------------------------------------------------------- runs: tasks, flakes, cost

def run_minutes(r: dict) -> float:
    s, f = r.get("started"), r.get("finished")
    return round((f - s) / 60000, 1) if isinstance(s, int) and isinstance(f, int) and f >= s else 0.0


def tasks_signal(runs: list[dict], task_states: dict[str, str], since: int = 0) -> dict:
    """`task_states`: {task id: its status now}."""
    build = [r for r in runs if r.get("loop") == "build" and (r.get("started") or 0) >= since]
    started = [t for r in build for t in (r.get("tasks") or [])]
    repairs = sum(r.get("repairs") or 0 for r in build)
    distinct = list(dict.fromkeys(started))
    failing = [t for t in distinct if task_states.get(t) in ("building", "blocked")]
    enough = len(started) >= MINIMUM["tasks"]
    events = [(r.get("started") or 0, {"started": len(r.get("tasks") or []), "repairs": r.get("repairs") or 0})
              for r in build]
    return judged("tasks", len(started), f"no build run logged yet ({_record('runs.jsonl')})", runs=len(build),
                  started=len(started), built=sum(1 for t in distinct if task_states.get(t) == "built"),
                  repairs=repairs, repairRate=ratio(repairs, len(started), enough), failing=failing,
                  weeks=weeks(events, ("started", "repairs")))


def flakes(runs: list[dict], since: int = 0) -> dict:
    kept = [r for r in runs if (r.get("started") or 0) >= since]
    by_lens: dict[str, int] = {}
    by_step: dict[str, int] = {}
    for r in kept:
        for f in r.get("flakes") or []:
            if r.get("loop") == "review":
                lens = str(f.get("lens") or "?")
                by_lens[lens] = by_lens.get(lens, 0) + 1
            else:
                step = str(f.get("step") or "?").split(":", 1)[0]
                by_step[step] = by_step.get(step, 0) + 1
    events = [(r.get("started") or 0, {"flakes": len(r.get("flakes") or [])}) for r in kept]
    rows = lambda d, key: sorted(({key: k, "flakes": v} for k, v in d.items()), key=lambda x: (-x["flakes"], x[key]))  # noqa: E731
    return judged("flakes", len(kept), f"no loop run logged yet ({_record('runs.jsonl')})",
                  reviewRuns=sum(1 for r in kept if r.get("loop") == "review"),
                  buildRuns=sum(1 for r in kept if r.get("loop") == "build"),
                  lenses=rows(by_lens, "lens"), steps=rows(by_step, "step"), weeks=weeks(events, ("flakes",)))


def _during(run: dict, at: int) -> bool:
    """Whether `at` falls between the run's start and finish (its start alone when it has no finish)."""
    s, f = run.get("started"), run.get("finished")
    if not isinstance(s, int):
        return False
    return s <= at <= (f if isinstance(f, int) and f >= s else s)


def cost(runs: list[dict], history: list[dict], built_at: list[int], since: int = 0) -> dict:
    """`built_at`: when each built task was built (ms)."""
    kept = [r for r in runs if (r.get("started") or 0) >= since]
    # Only what was fixed or built while the runs log was kept: earlier work has no runs to divide.
    logged = {loop: min((r.get("started") or 0 for r in kept if r.get("loop") == loop), default=None)
              for loop in ("review", "build")}
    found = outcomes(history)
    fixed = [f for f in found if f.get("status") == "fixed" and logged["review"] is not None
             and (f.get("at") or 0) >= max(since, logged["review"])]
    built = [b for b in built_at if logged["build"] is not None and b >= max(since, logged["build"])]

    def side(loop: str, done: list[int], per: str) -> dict:
        """`done`: when each finding was fixed or task built."""
        rs = [r for r in kept if r.get("loop") == loop]
        enough = len(rs) >= MINIMUM["cost"]
        counted = [r for r in rs if isinstance(r.get("agents"), int)]
        agents = sum(r["agents"] for r in counted)
        minutes = round(sum(run_minutes(r) for r in rs), 1)
        # What an uncounted run fixed or built is left out of the agent figures with the run's agents.
        uncounted = [r for r in rs if r not in counted]
        by_counted = sum(1 for at in done if not any(_during(r, at) for r in uncounted))
        return {"runs": len(rs), "agents": agents if counted else None, "minutes": minutes,
                "agentsPerRun": ratio(agents, len(counted), enough and bool(counted), 1),
                "minutesPerRun": ratio(minutes, len(rs), enough, 1),
                f"agentsPer{per}": ratio(agents, by_counted, enough and bool(counted), 1),
                f"minutesPer{per}": ratio(minutes, len(done), enough, 1)}

    review_side = {**side("review", [f.get("at") or 0 for f in fixed], "Fixed"), "fixed": len(fixed)}
    build_side = {**side("build", built, "Task"), "built": len(built)}
    events = [(r.get("started") or 0, {"reviewAgents" if r.get("loop") == "review" else "buildAgents": r.get("agents") or 0,
                                       "reviewMinutes" if r.get("loop") == "review" else "buildMinutes": run_minutes(r)})
              for r in kept]
    events += [(f.get("at") or 0, {"fixed": 1}) for f in fixed] + [(b, {"built": 1}) for b in built]
    return judged("cost", len(kept), f"no loop run logged yet ({_record('runs.jsonl')})", review=review_side,
                  build=build_side, weeks=weeks(events, ("reviewAgents", "reviewMinutes", "fixed", "buildAgents",
                                                         "buildMinutes", "built")))


def _p90(values: list[float]) -> float | None:
    """`review.p90` (the one percentile the runner's ceilings use too), rounded to a tenth for the report."""
    v = review.p90(values)
    return None if v is None else round(v, 1)


_measure = review.measure  # the one non-negative-number check (`_seconds` reads with it too)
_seconds = review.step_seconds


def steps_signal(steps: list[dict], since: int = 0) -> dict:
    """`steps`: the agent steps of the runs log (`review.steps()`): per role, how many, how long (median and
    90th percentile, from MINIMUM["steps"] timed steps of the role; null with fewer, as under Claude Code's
    workflow runtime, which gives a script no clock, with how many steps have no time: `untimed`), how many
    failed (no result: the flakes), and the tokens and cost the runtime reported, with how many steps it
    reported none for (never estimated)."""
    kept = [s for s in steps if _started(s) is not None and s["started"] >= since]
    by_role: dict[str, list[dict]] = {}
    for s in kept:
        by_role.setdefault(str(s.get("role") or "unknown"), []).append(s)
    rows = []
    for role, mine in by_role.items():
        secs = review.timed_seconds(mine)
        enough = len(secs) >= MINIMUM["steps"]
        tokens = [t for t in (_measure(s.get("tokens"), whole=True) for s in mine) if t is not None]
        costs = [c for c in (_measure(s.get("cost")) for s in mine) if c is not None]
        rows.append({"role": role, "steps": len(mine), "seconds": round(sum(secs), 1) if secs else None,
                     "medianSeconds": _median(secs) if enough else None, "p90Seconds": _p90(secs) if enough else None,
                     "failed": sum(1 for s in mine if s.get("result") == "failed"),
                     "tokens": sum(tokens) if tokens else None, "noTokens": len(mine) - len(tokens),
                     "cost": round(sum(costs), 4) if costs else None, "noCost": len(mine) - len(costs),
                     "untimed": len(mine) - len(secs)})
    rows.sort(key=lambda r: (-r["steps"], r["role"]))
    return judged("steps", len(kept), "no agent step logged yet (the loops log one per agent from this release)",
                  failed=sum(r["failed"] for r in rows), noTokens=sum(r["noTokens"] for r in rows),
                  noCost=sum(r["noCost"] for r in rows), untimed=sum(r["untimed"] for r in rows), roles=rows)


# ---------------------------------------------------------------- gates: time and first-time quality

def _started(g: dict) -> int | None:
    s = g.get("started")
    return s if isinstance(s, int) and not isinstance(s, bool) else None


def _gate_tasks(g: dict) -> list[str]:
    ts = g.get("tasks")
    return list(dict.fromkeys(t for t in ts if isinstance(t, str) and t)) if isinstance(ts, list) else []


def _median(values: list[float]) -> float | None:
    return round(statistics.median(values), 1) if values else None


def gate_time(gates: list[dict], since: int = 0) -> dict:
    """`gates`: the gate runs of the runs log ({started, seconds, passed, scope, ...}, `review.gates()`).
    Timed are the full gate's passing runs: a failing one stops early and would read as fast."""
    kept = sorted((g for g in gates if (_started(g) or 0) >= since and _started(g) is not None
                   and _seconds(g) is not None), key=lambda g: g["started"])
    full = [g for g in kept if (g.get("scope") or "full") == "full"]
    passed = [g for g in full if g.get("passed") is True]
    secs = [_seconds(g) or 0.0 for g in passed]
    n = len(secs)
    enough = n >= MINIMUM["gates"]
    half = n // 2
    first = _median(secs[:half]) if enough else None
    last = _median(secs[-half:]) if enough else None
    change = ratio(last or 0, first or 0, enough)
    growing = change is not None and change >= GATE_GROWTH
    by_week: dict[str, list[float]] = {}
    for g, s in zip(passed, secs):
        by_week.setdefault(week(g["started"]), []).append(s)
    rows = weeks([(g["started"], {"runs": 1}) for g in passed], ("runs",))
    for r in rows:
        r["median"] = _median(by_week.get(r["week"], []))
    affected = [_seconds(g) or 0.0 for g in kept if g.get("scope") == "affected" and g.get("passed") is True]
    advice = (f"the full gate's median grew from {first} s to {last} s (x{change}): run only the affected checks "
              "while building, and make the gate faster" if growing else "")
    none = ("no gate run logged yet (`discipline tasks built` and `discipline build commit` log them)" if not full
            else f"none of the {len(full)} full gate runs logged passed")
    return judged("gates", n, none, runs=len(full), passed=n, failed=len(full) - n, median=_median(secs),
                  firstMedian=first, lastMedian=last, change=change, growing=growing, advice=advice,
                  affected={"n": len(affected), "median": _median(affected)}, weeks=rows)


def _worse(row: dict, base: dict) -> list[str]:
    """How a batch size's first-time quality is worse than one task at a time ([] when it isn't, or
    when either has too little data to say)."""
    out = []
    for key, what in (("firstTimeShare", "tasks verified first time"),
                      ("batchFirstTimeShare", "batch gates passing first time")):
        a, b = row.get(key), base.get(key)
        if a is not None and b is not None and a < b - SHARE_DROP:
            out.append(f"{what} {a} against {b}")
    for key, what in (("findingsPerTask", "confirmed findings per task"), ("reworkPerTask", "reworked lines per task")):
        a, b = row.get(key), base.get(key)
        if a is not None and b is not None and a > b * (1 + PER_TASK_RISE) and a - b >= PER_TASK_MIN:
            out.append(f"{what} {a} against {b}")
    return out


def advise(rows: list[dict], current: int | None) -> dict:
    """What retro may propose for the batch size, from the rows of `quality`: smaller when the current
    size is worse than one task at a time; larger after GROW_AFTER batches at the current size, with the
    data to compare and nothing worse; otherwise nothing, saying how far it is."""
    by = {r["size"]: r for r in rows}
    row = by.get(current) if current else None
    if not row:
        return {"current": current, "propose": None, "why": "no batch committed through the gate yet"}
    base = by.get(1)
    reasons = _worse(row, base) if current > 1 and base else []
    if reasons:
        return {"current": current, "propose": "smaller",
                "why": f"at {current} tasks per batch, " + "; ".join(reasons) + " at one task at a time"}
    compared = row["firstTimeShare"] is not None and (current == 1 or (base is not None and base["firstTimeShare"] is not None))
    if row["batches"] >= GROW_AFTER and compared:
        return {"current": current, "propose": "larger",
                "why": f"{row['batches']} batches of {current} task{'s' if current > 1 else ''}, first-time quality "
                       "no worse than one task at a time"}
    if not compared:
        return {"current": current, "propose": None, "why": "too few tasks to compare with one task at a time"}
    return {"current": current, "propose": None,
            "why": f"{row['batches']} of {GROW_AFTER} batches at this size, none worse than one task at a time"}


def quality(gates: list[dict], task_rows: list[dict], history: list[dict], rework_events: list[dict],
            since: int = 0) -> dict:
    """First-time quality per batch size. `gates`: the gate runs; `task_rows`: {id, built: ms, units};
    `rework_events`: `rework_events()`. A task counts once its verification ran the gate (`step: verify`):
    verified first time when its first verification passed. Its batch is the latest commit gate
    (`step: commit`) that named it, its size the number of tasks that gate named (1 without one). A batch
    gate passes first time when the first commit gate of that set of tasks passed. A confirmed finding
    (fixed, or rejected by the fixer) counts for the task built last into its unit before it was raised;
    reworked lines for the batch size of the task commit they rework."""
    verify: dict[str, list[dict]] = {}
    commits: list[tuple[tuple[str, ...], dict]] = []
    for g in sorted(gates, key=lambda g: _started(g) or 0):
        if _started(g) is None or g["started"] < since:
            continue
        ts = _gate_tasks(g)
        if g.get("step") == "verify":
            for t in ts:
                verify.setdefault(t, []).append(g)
        elif g.get("step") == "commit" and ts:
            commits.append((tuple(sorted(ts)), g))
    size_of: dict[str, int] = {}
    first_gate: dict[tuple[str, ...], bool] = {}
    order: list[tuple[str, ...]] = []
    for key, g in commits:
        if key not in first_gate:
            first_gate[key] = g.get("passed") is True
            order.append(key)
        for t in key:
            size_of[t] = len(key)
    first_time = {t: rows[0].get("passed") is True for t, rows in verify.items()}

    built = sorted((r.get("built") or 0, r["id"], set(r.get("units") or [])) for r in task_rows if r.get("built"))
    found = dict.fromkeys(first_time, 0)
    for f in outcomes(history):
        if category(f) not in ("fixed", "rejected"):
            continue
        at = f.get("raisedAt") or f.get("at") or 0
        owner = None
        for b, tid, units in built:
            if b > at:
                break
            if f.get("unit") in units:
                owner = tid
        if owner in found:
            found[owner] += 1

    reworked: dict[int, int] = {}
    for e in rework_events:
        named = [t.strip() for t in str(e.get("task") or "").split(",") if t.strip()]
        mine = [t for t in named if t in first_time]
        if mine:
            size = size_of.get(mine[0], len(named))
            reworked[size] = reworked.get(size, 0) + (e.get("lines") or 0)

    rows = []
    for s in sorted({size_of.get(t, 1) for t in first_time} | {len(k) for k in first_gate}):
        mine = [t for t in first_time if size_of.get(t, 1) == s]
        batches = [k for k in first_gate if len(k) == s]
        enough = len(mine) >= MINIMUM["quality"]
        ok, confirmed, ok_batches, lines = (sum(first_time[t] for t in mine), sum(found[t] for t in mine),
                                            sum(first_gate[k] for k in batches), reworked.get(s, 0))
        rows.append({"size": s, "tasks": len(mine), "firstTime": ok, "firstTimeShare": ratio(ok, len(mine), enough),
                     "findings": confirmed, "findingsPerTask": ratio(confirmed, len(mine), enough),
                     "batches": len(batches), "batchesFirstTime": ok_batches,
                     "batchFirstTimeShare": ratio(ok_batches, len(batches), len(batches) >= MINIMUM["quality"]),
                     "reworkLines": lines, "reworkPerTask": ratio(lines, len(mine), enough)})
    current = len(order[-1]) if order else None
    return judged("quality", len(first_time), "no task verified through the gate since gate runs were logged",
                  sizes=rows, batch=advise(rows, current))


# ---------------------------------------------------------------- flow and coverage

def reviewed_at(built: int, units: list[str], lenses_of: dict[str, list[str]], ledger: list[dict]) -> int | None:
    """When every (unit, lens) pair of the task's units had been reviewed after it was built, as
    `discipline tasks` judges it now (`tasks.review_progress`: a baseline doesn't count; a requeue makes
    the pair due again; a task whose units have no lenses is reviewed when built), or None while one is
    still pending or the task isn't built."""
    from . import tasks
    return tasks.review_progress(built, units, lenses_of, ledger)[1] if built else None


def flow(task_rows: list[dict], ledger: list[dict], lenses_of: dict[str, list[str]], since: int = 0) -> dict:
    """`task_rows`: {id, accepted: ms | None, started: ms, built: ms, units}."""
    out = []
    for t in task_rows:
        if not t.get("started") or (t.get("built") or t["started"]) < since:
            continue
        rev = reviewed_at(t.get("built") or 0, t.get("units") or [], lenses_of, ledger)
        span = lambda a, b: days(b - a) if a and b and b >= a else None  # noqa: E731
        out.append({"id": t["id"], "accepted": t.get("accepted"), "started": t["started"], "built": t.get("built") or None,
                    "reviewed": rev, "waitDays": span(t.get("accepted"), t["started"]),
                    "buildDays": span(t["started"], t.get("built")), "reviewDays": span(t.get("built"), rev)})
    out.sort(key=lambda r: r["started"])
    med = lambda key: spread([r[key] for r in out if r[key] is not None])["median"]  # noqa: E731
    done = sum(1 for r in out if r["built"])
    return judged("flow", done, "no task built yet", tasks=out,
                  medianDays={"wait": med("waitDays"), "build": med("buildDays"), "review": med("reviewDays")}
                  if done >= MINIMUM["flow"] else {"wait": None, "build": None, "review": None})


def coverage(pairs: list[dict], now: int) -> dict:
    """`pairs`: {unit, lens, state: ok | baseline | stale | never, last: ms | None}."""
    states = {s: sum(1 for p in pairs if p["state"] == s) for s in ("ok", "baseline", "stale", "never")}
    ages = [(now - p["last"]) / DAY_MS for p in pairs if p.get("last")]
    behind = [{"unit": p["unit"], "lens": p["lens"], "state": p["state"],
               "ageDays": days(now - p["last"]) if p.get("last") else None} for p in pairs if p["state"] != "ok"]
    behind.sort(key=lambda p: (p["ageDays"] is not None, -(p["ageDays"] or 0), p["unit"], p["lens"]))
    return judged("coverage", len(pairs), f"no review units configured ({config.rel('units', review.ROOT)})", pairs=len(pairs),
                  states=states, oldestDays=round(max(ages), 1) if ages else None, stale=behind)


# ---------------------------------------------------------------- rework (git)

def _git(root: Path, *args: str) -> str:
    # core.quotePath=false: non-ASCII paths as they are, not quoted octal escapes; diff.suppressBlankEmpty
    # =false: an empty context line keeps its leading space (patch_lines reads "" in a hunk as one anyway).
    r = subprocess.run(["git", "-c", "core.quotePath=false", "-c", "diff.suppressBlankEmpty=false", *args], cwd=root, capture_output=True, text=True,
                       errors="replace")
    return r.stdout if r.returncode == 0 else ""


# Patches read the same whatever the user's git config says: no external diff or textconv driver, and the
# a/ and b/ prefixes the parsers expect even with diff.noprefix or diff.mnemonicPrefix set.
PATCH = ("--no-color", "--no-ext-diff", "--no-textconv", "--src-prefix=a/", "--dst-prefix=b/")

_ESCAPES = {"a": 7, "b": 8, "t": 9, "n": 10, "v": 11, "f": 12, "r": 13, '"': 34, "\\": 92}


def header_path(line: str, prefix: str) -> str | None:
    """The path of a `--- a/...` or `+++ b/...` patch header without its prefix; None for /dev/null or
    another prefix. Git ends a name containing a space with a TAB, and C-quotes one with a quote, a
    backslash or a control character (octal escapes for its bytes)."""
    name = line[4:].rstrip("\t")
    if len(name) >= 2 and name[0] == name[-1] == '"':
        raw, body, i = bytearray(), name[1:-1], 0
        while i < len(body):
            if body[i] == "\\" and i + 1 < len(body):
                if body[i + 1:i + 4].isdigit() and len(body[i + 1:i + 4]) == 3:
                    raw.append(int(body[i + 1:i + 4], 8) & 0xFF)
                    i += 4
                    continue
                raw.append(_ESCAPES.get(body[i + 1], ord(body[i + 1]) & 0xFF))
                i += 2
                continue
            raw += body[i].encode("utf-8")
            i += 1
        name = raw.decode("utf-8", errors="replace")
    return name[len(prefix):] if name.startswith(prefix) else None


def log(root: Path) -> list[dict]:
    """Every commit reachable from HEAD, oldest first: sha, parents, author time (ms), `Task:` trailers,
    `verified`, its `Verified:` line parsed (`trace.parse_verified`; None without one), `fixes`, its
    `Fixes:` values (`trace.parse_fixes`; [] without one), its `tree` and its `subject`."""
    from .trace import parse_fixes, parse_verified  # noqa: PLC0415 -- as `stamp_ms`: imports between command modules are lazy
    fmt = ("%H%x1f%P%x1f%at%x1f%(trailers:key=Task,valueonly,separator=%x2C)%x1f"
           "%(trailers:key=Verified,valueonly,separator=%x1d)%x1f%(trailers:key=Fixes,valueonly,separator=%x2C)%x1f%T%x1f%s%x1e")
    out = []
    for rec in _git(root, "log", "--reverse", f"--format={fmt}").split("\x1e"):
        parts = rec.strip("\n").split("\x1f")
        if len(parts) < 8 or not parts[0]:
            continue
        out.append({"sha": parts[0], "parents": parts[1].split(), "at": int(parts[2]) * 1000,
                    "tasks": [x.strip() for x in parts[3].split(",") if x.strip()],
                    "verified": parse_verified(parts[4]), "fixes": parse_fixes(parts[5]), "tree": parts[6],
                    "subject": parts[7]})
    return out


_HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+\d+(?:,(\d+))? @@")


def patch_lines(text: str):
    """Classify the lines of `git diff` / `git log -p` output: ("old", path) and ("new", path) for the
    `---` / `+++` headers (path None for /dev/null), ("hunk", (first, count)) for a hunk's old lines, the
    hunk's own lines as ("-" | "+" | " ", text), and ("other", line) for anything else. A hunk's lines are
    counted off its header, so a deleted line `-- x` or an added `++ x` is never read as a header."""
    old = new = 0
    # split("\n"), not splitlines(): a path may hold characters splitlines() breaks on, and the log's
    # \x1e commit marker is one of them.
    for line in text.split("\n"):
        if (old or new) and (line == "" or line[:1] in ("-", "+", " ")):
            # An empty line inside a hunk is an empty context line (diff.suppressBlankEmpty drops its space).
            mark = line[:1] or " "
            if mark != "+":
                old -= 1
            if mark != "-":
                new -= 1
            yield mark, line[1:]
        elif (old or new) and line.startswith("\\"):
            continue  # "\ No newline at end of file"
        elif line.startswith("--- "):
            old = new = 0
            yield "old", header_path(line, "a/")
        elif line.startswith("+++ "):
            old = new = 0
            yield "new", header_path(line, "b/")
        elif m := _HUNK.match(line):
            old = 1 if m.group(2) is None else int(m.group(2))
            new = 1 if m.group(3) is None else int(m.group(3))
            yield "hunk", (int(m.group(1)), old)
        else:
            old = new = 0
            yield "other", line


def changed_old_lines(root: Path, sha: str, parent: str) -> dict[str, list[tuple[int, int]]]:
    """{path: [(first, count)]}: the lines of `parent` the commit changed or deleted, per file."""
    out: dict[str, list[tuple[int, int]]] = {}
    path = None
    for kind, value in patch_lines(_git(root, "diff", "-U0", "--no-renames", *PATCH, parent, sha, "--")):
        if kind == "old":
            path = value
        elif kind == "hunk" and path and value[1]:
            out.setdefault(path, []).append(value)
    return out


def blamed(root: Path, parent: str, path: str, ranges: list[tuple[int, int]]) -> list[str]:
    """The commit that wrote each of those lines of `path` in `parent`."""
    args = [a for first, count in ranges for a in ("-L", f"{first},+{count}")]
    text = _git(root, "blame", "--porcelain", "--no-textconv", *args, parent, "--", path)
    return re.findall(r"^([0-9a-f]{40}) \d+ \d+", text, re.M)


def blame_counts(root: Path, c: dict, keep=None) -> dict[str, int]:
    """{sha: lines}: the commits that wrote the code lines commit `c` (one parent) changed or deleted, the
    one reading rework and escaped defects share. The records (RECORDS) are not code; `keep(path)`, when
    given, limits it to the files it accepts."""
    counts: dict[str, int] = {}
    for path, ranges in changed_old_lines(root, c["sha"], c["parents"][0]).items():
        if path.startswith(RECORDS) or (keep is not None and not keep(path)):
            continue
        for sha in blamed(root, c["parents"][0], path, ranges):
            counts[sha] = counts.get(sha, 0) + 1
    return counts


def rework_events(root: Path, window_days: int, since: int = 0, commits: list[dict] | None = None) -> list[dict]:
    """Commits without a `Task:` trailer that changed lines a task's commit wrote at most `window_days`
    before them: {sha, at, task, taskCommit, lines, afterDays}, one per (commit, task commit). `commits`
    is `log(root)` when the caller already read it."""
    commits = log(root) if commits is None else commits
    task_commits = {c["sha"]: c for c in commits if c["tasks"]}
    if not task_commits:
        return []
    window = window_days * DAY_MS
    times = sorted(c["at"] for c in task_commits.values())
    out = []
    for c in commits:
        if c["tasks"] or len(c["parents"]) != 1 or c["at"] < since:
            continue
        if not any(0 <= c["at"] - t <= window for t in times):
            continue
        counts = {sha: n for sha, n in blame_counts(root, c).items()
                  if sha in task_commits and 0 <= c["at"] - task_commits[sha]["at"] <= window}
        for sha, n in counts.items():
            tc = task_commits[sha]
            out.append({"sha": c["sha"][:10], "at": c["at"], "task": ",".join(tc["tasks"]), "taskCommit": sha[:10],
                        "lines": n, "afterDays": days(c["at"] - tc["at"])})
    return out


def verified(commits: list[dict], since: int = 0) -> dict:
    """Commits by their `Verified:` line (docs/proposals/gate-speed.md §3.8): `commits` as `log` reads
    them, oldest first. Counted are the commits (merges aside) from the first one carrying a line on
    (history from before the project stamped its commits says nothing), on or after `since`: `verified`
    names a check, `none` says nothing ran, `missing` has no readable line."""
    from .trace import verified_text  # noqa: PLC0415 -- see `log`
    kept = [c for c in commits if len(c.get("parents") or []) <= 1]
    first = next((i for i, c in enumerate(kept) if c.get("verified")), None)
    rows = [c for c in kept[first:] if c["at"] >= since] if first is not None else []
    states = {"verified": 0, "none": 0, "missing": 0}
    stamps: dict[str, int] = {}
    checks: dict[str, int] = {}
    reasons: dict[str, int] = {}
    events = []
    for c in rows:
        v = c.get("verified")
        state = "missing" if not v else "none" if v["none"] else "verified"
        states[state] += 1
        events.append((c["at"], {state: 1}))
        if not v:
            continue
        text = verified_text(v)
        stamps[text] = stamps.get(text, 0) + 1
        for name in v["checks"]:
            checks[name] = checks.get(name, 0) + 1
        if v["none"]:
            why = v["reason"] or "(no reason given)"
            reasons[why] = reasons.get(why, 0) + 1
    n = len(rows)
    enough = n >= MINIMUM["verified"]

    def ranked(counts: dict[str, int], key: str) -> list[dict]:
        return [{key: k, "count": v} for k, v in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))]

    return judged("verified", n, "no commit carries a `Verified:` line yet (`discipline build commit` writes it; "
                  "`discipline build stamp` prints it for a person's own commit)",
                  commits=n, **states, verifiedShare=ratio(states["verified"], n, enough),
                  stamps=ranked(stamps, "stamp"), checks=ranked(checks, "check"), reasons=ranked(reasons, "reason"),
                  weeks=weeks(events, ("verified", "none", "missing")))


def rework(events: list[dict], task_commits: int, window_days: int) -> dict:
    per: dict[str, int] = {}
    for e in events:
        per[e["task"]] = per.get(e["task"], 0) + e["lines"]
    return judged("rework", task_commits, "no commit with a `Task:` trailer yet", days=window_days,
                  taskCommits=task_commits, lines=sum(e["lines"] for e in events),
                  commits=sorted(events, key=lambda e: e["at"]),
                  tasks=sorted(({"task": k, "lines": v} for k, v in per.items()), key=lambda x: (-x["lines"], x["task"])),
                  weeks=weeks([(e["at"], {"lines": e["lines"]}) for e in events], ("lines",)))


# ---------------------------------------------------------------- escaped defects (git, history, ledger)

def is_reviewed(c: dict, before: int, reviewed_tasks: dict[str, int | None]) -> str:
    """How the records show commit `c` was reviewed before `before` (ms): "verified" when its `Verified:`
    line names `review`, "ledger" when a task its `Task:` trailer names had every lens of its units
    reviewed after it was built (`reviewed_tasks`: {task id: when, None while pending}) by then; ""."""
    from .tasks import norm_id  # noqa: PLC0415 -- see `log`
    v = c.get("verified")
    if v and "review" in v.get("checks", []):
        return "verified"
    for t in c.get("tasks") or []:
        at = reviewed_tasks.get(norm_id(t))
        if at is not None and at <= before:
            return "ledger"
    return ""


def escaped_fixes(root: Path, window_days: int, fix_tasks: set[str], reviewed_tasks: dict[str, int | None],
                  since: int = 0, commits: list[dict] | None = None,
                  fix_owns: dict[str, list[str]] | None = None) -> tuple[list[dict], int]:
    """Fixes of reviewed lines (docs/proposals/harness-independence.md §3.12): (the events, the fixes
    looked at). A fix is a commit (merges aside) with a `Fixes:` trailer, or whose `Task:` trailer names
    a fix task (`fix_tasks`). Each line it changed or deleted (records aside, as for rework) is blamed;
    a line written at most `window_days` before the fix by a commit the records show reviewed
    (`is_reviewed`) escaped review. A batch commit naming fix tasks and other tasks is the fix only in
    the files the fix tasks own (`fix_owns`: {task id: its `owns`}), not in the other tasks' edits
    (docs/decisions/2026-12-30-only-the-files-a-batch-commit-s-fix-tasks-own-count-as-its-f.md); a commit whose tasks
    are all fix tasks, or none of them (a hand-written `Fixes:`), is blamed whole. One event per (fix,
    commit escaped from): {kind: "fix", fix, subject, fixes, fixTask, escapedFrom, task, how, lens (None:
    a commit's review names no lens), lines, at, afterDays}."""
    from .tasks import norm_id, owned  # noqa: PLC0415 -- see `log`
    commits = log(root) if commits is None else commits
    by_sha = {c["sha"]: c for c in commits}
    window = window_days * DAY_MS
    out, looked = [], 0
    for c in commits:
        tids = [norm_id(t) for t in c["tasks"]]
        fixers = [t for t in tids if t in fix_tasks]
        if not (c.get("fixes") or fixers) or len(c["parents"]) != 1 or c["at"] < since:
            continue
        looked += 1
        keep = None
        if fixers and len(fixers) < len(tids):  # a batch mixing fix tasks and others: the fix tasks' files only
            owns = [o for t in fixers for o in (fix_owns or {}).get(t, [])]
            keep = partial(owned, owns=owns)
        for sha, n in blame_counts(root, c, keep).items():
            src = by_sha.get(sha)
            if not src or not 0 <= c["at"] - src["at"] <= window:
                continue
            how = is_reviewed(src, c["at"], reviewed_tasks)
            if how:
                out.append({"kind": "fix", "fix": c["sha"][:10], "subject": c.get("subject", ""), "fixes": c.get("fixes") or [],
                            "fixTask": ",".join(c["tasks"]), "escapedFrom": sha[:10], "task": ",".join(src["tasks"]),
                            "how": how, "lens": None, "lines": n, "at": c["at"], "afterDays": days(c["at"] - src["at"])})
    return out, looked


def tree_exists(root: Path, tree: str) -> bool:
    """Whether `tree` names a tree object of the repository at `root`."""
    r = subprocess.run(["git", "cat-file", "-e", f"{tree}^{{tree}}"], cwd=root, capture_output=True)
    return r.returncode == 0


_NEW_HUNK = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")


def added_lines(root: Path, old: str, new: str, path: str) -> list[tuple[int, int]] | None:
    """The line ranges of `path` in tree `new` that differ from tree `old` ([(first, count)]), or None
    when `old` doesn't hold the file at all."""
    if not _git(root, "ls-tree", "--full-tree", old, "--", path).strip():
        return None
    out = []
    for line in _git(root, "diff", "-U0", "--no-renames", *PATCH, old, new, "--", path).split("\n"):
        if m := _NEW_HUNK.match(line):
            first, count = int(m.group(1)), 1 if m.group(2) is None else int(m.group(2))
            if count:
                out.append((first, count))
    return out


def raised_rows(history: list[dict]) -> dict[tuple, dict]:
    """{(unit, file, title): the finding's first row}, the row it was raised with (the earliest `at`)."""
    first: dict[tuple, dict] = {}
    for h in sorted(history, key=lambda r: r.get("at") or 0):
        first.setdefault((h.get("unit"), h.get("file"), h.get("title")), h)
    return first


def placement(f: dict, first: dict[tuple, dict]) -> tuple[dict, object, object]:
    """Where a finding (a row of `outcomes`) was raised: (its first row, the tree it was raised on, its
    line), each from the first row and, when that row lacks it, from the finding's latest row. Used by
    `escaped_findings` and by the runner benchmark's harvest (bench/bench.py), so both place a finding
    alike."""
    raised = first.get((f.get("unit"), f.get("file"), f.get("title"))) or f
    return raised, raised.get("run") or f.get("run"), raised.get("line") or f.get("line")


def has_line(path, line) -> bool:
    """Whether a finding names a file and a line in it (a positive integer, never a boolean)."""
    return bool(path) and isinstance(line, int) and not isinstance(line, bool) and line >= 1


def escaped_findings(root: Path, history: list[dict], ledger: list[dict], trees: list[dict], window_days: int,
                     since: int = 0, commits: list[dict] | None = None) -> tuple[list[dict], int, dict[str, int]]:
    """Findings in code the same lens passed before (docs/proposals/harness-independence.md §3.12): (the
    events, the findings the records could place, those they couldn't, by why). Looked at are the
    confirmed defects (fixed, or rejected by the fixer; questions aside) raised on or after `since`. A
    finding is placed when its first row names its file, its line and the tree it was raised on (`run`)
    and that tree still exists; the pass is the latest real review of its (unit, lens) before it was
    raised (a baseline or requeue isn't one), and its tree is the unit's row in trees.jsonl written with
    it (the same `at`); when that pass wrote none (the unit wasn't fully current then, or its tree was
    the last one recorded), the tree of the latest earlier pass of the lens that wrote one, while the
    window and the days stay measured from the latest pass. It escaped when that tree held the line already (the line is not among those
    changed from the passed tree to the one raised on) and the pass was at most `window_days` before.
    A finding whose pair was never passed before, or passed on a tree without the line, is placed and
    did not escape. Unplaced (`untold`): `noLine` (no file or line recorded), `noTree` (no tree recorded,
    or gone), `noPassTree` (passed before, but no tree is known for any earlier pass). One event per
    finding: {kind: "finding", fix (its title), unit, lens, file, line, status, escapedFrom (the commit
    whose tree the lens passed, None when none has it), passedTree, passedAt, at, afterDays}. The line
    is judged by position only: a finding about new code beside unchanged lines may point at an
    unchanged one, and then counts."""
    window = window_days * DAY_MS
    commit_of = {c["tree"]: c["sha"] for c in (log(root) if commits is None else commits) if c.get("tree")}
    first = raised_rows(history)
    tree_at = {(t.get("unit"), t.get("at")): t.get("tree") for t in trees if t.get("tree")}
    passes: dict[tuple, list[dict]] = {}
    for r in ledger:
        if not r.get("requeue") and not r.get("baseline") and isinstance(r.get("at"), int):
            passes.setdefault((r.get("unit"), r.get("lens")), []).append(r)
    out, told = [], 0
    untold = {"noLine": 0, "noTree": 0, "noPassTree": 0}
    for f in outcomes(history):
        if category(f) not in ("fixed", "rejected") or review.is_question(f) or f["raisedAt"] < since:
            continue
        _, tree, line = placement(f, first)
        path = f.get("file")
        if not has_line(path, line):
            untold["noLine"] += 1
            continue
        if not isinstance(tree, str) or not tree or not tree_exists(root, tree):
            untold["noTree"] += 1
            continue
        earlier = sorted((r for r in passes.get((f.get("unit"), f.get("lens")), []) if r["at"] < f["raisedAt"]),
                         key=lambda r: r["at"], reverse=True)
        if not earlier:
            told += 1
            continue
        old = next((tree_at[(f.get("unit"), r["at"])] for r in earlier
                    if (f.get("unit"), r["at"]) in tree_at and tree_exists(root, tree_at[(f.get("unit"), r["at"])])), None)
        if old is None:
            untold["noPassTree"] += 1
            continue
        told += 1
        row = earlier[0]  # the latest pass: the window and the days are from it, whichever tree it is compared on
        if f["raisedAt"] - row["at"] > window:
            continue
        changed = added_lines(root, old, tree, path)
        if changed is None or any(a <= line < a + n for a, n in changed):
            continue
        out.append({"kind": "finding", "fix": f.get("title"), "unit": f.get("unit"), "lens": f.get("lens"),
                    "file": path, "line": line, "status": f.get("status"),
                    "escapedFrom": commit_of[old][:10] if old in commit_of else None, "passedTree": old[:10],
                    "passedAt": row["at"], "at": f["raisedAt"], "afterDays": days(f["raisedAt"] - row["at"])})
    return out, told, untold


def escaped(fix_events: list[dict], fixes: int, finding_events: list[dict], findings_placed: int,
            untold: dict[str, int], window_days: int) -> dict:
    """Escaped defects: fixes of reviewed lines and findings in code the same lens passed before, from
    `escaped_fixes` and `escaped_findings`. Its data points are the fixes looked at and the findings
    placed; `escaped` counts the same things, the fixes (however many commits each escaped from: `events`
    keeps one per fix and commit) and the findings, so `share` (escaped over those, at most 1) needs
    `minimum` of them."""
    events = sorted(fix_events + finding_events, key=lambda e: (e["at"], e["kind"]))
    n = fixes + findings_placed
    first_of_fix: dict[str, dict] = {}
    for e in sorted(fix_events, key=lambda e: e["at"]):
        first_of_fix.setdefault(e["fix"], e)
    counted = sorted(list(first_of_fix.values()) + finding_events, key=lambda e: (e["at"], e["kind"]))
    from_fixes = len(first_of_fix)
    by_lens: dict[str, int] = {}
    for e in counted:
        lens = e.get("lens") or "(no lens: a fix)"
        by_lens[lens] = by_lens.get(lens, 0) + 1
    unplaced = sum(untold.values())
    none = ("no fix (a `Fixes:` trailer, or a fix task's commit) and no confirmed finding the records can place yet"
            + (f"; {unplaced} findings they can't place (no line or tree recorded, or no tree for an earlier pass)"
               if unplaced else ""))
    return judged("escaped", n, none, days=window_days, fixes=fixes, findings=findings_placed,
                  untold=unplaced, untoldWhy=dict(untold), escaped=len(counted), fromFixes=from_fixes,
                  fromFindings=len(finding_events),
                  share=ratio(len(counted), n, n >= MINIMUM["escaped"]),
                  lenses=sorted(({"lens": k, "escaped": v} for k, v in by_lens.items()), key=lambda r: (-r["escaped"], r["lens"])),
                  events=events,
                  weeks=weeks([(e["at"], {"fixes" if e["kind"] == "fix" else "findings": 1}) for e in counted],
                              ("fixes", "findings")))


# ---------------------------------------------------------------- reading the records

def _days_setting(project: dict, key: str, default: int) -> int:
    """`retro.<key>` from the project settings: a whole number of days of at least 1, else `default`."""
    value = (project.get("retro") or {}).get(key) if isinstance(project.get("retro"), dict) else None
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 1 else default


def rework_days(project: dict) -> int:
    """`retro.reworkDays`: the rework window (default 14)."""
    return _days_setting(project, "reworkDays", REWORK_DAYS)


def escaped_days(project: dict) -> int:
    """`retro.escapedDays`: the escaped-defect window (default 90), apart from rework's."""
    return _days_setting(project, "escapedDays", ESCAPED_DAYS)


def _project() -> dict:
    """The project settings, unchecked: only a missing, unparsable or doubled file gives {}. A wrong type in
    another setting (`gate: 5`) doesn't drop the retro windows, which `_days_setting` checks itself."""
    try:
        data = config.load("project", review.ROOT, default={}, validate=False)
    except config.ConfigError:
        return {}
    return data if isinstance(data, dict) else {}


def first_added(root: Path, under: str, pattern: re.Pattern[str]) -> dict[tuple[str, str], int]:
    """{(path, match): ms}: when each line matching `pattern` first appeared in a file under `under`."""
    out: dict[tuple[str, str], int] = {}
    at, path = 0, None
    for kind, value in patch_lines(_git(root, "log", "--reverse", "-p", *PATCH, "--format=%x1e%at", "--", under)):
        if kind == "other" and value.startswith("\x1e"):
            at = int(value[1:] or 0) * 1000
        elif kind == "new":
            path = value
        elif kind == "+" and path and (m := pattern.match(value)):
            out.setdefault((path, m.group(1)), at)
    return out


_SETTLED_LINE = re.compile(r"^- A(\d+)\. .*?(\(changed from what was built\) )?\([^()]*?(\d{4}-\d{2}-\d{2})\) → ")


def assumption_items(root: Path) -> list[dict]:
    from . import assumptions  # noqa: PLC0415
    asked = first_added(root, "docs/assumptions", re.compile(r"^- \[[ xX]\] \*\*A(\d+)\. "))
    areas = {}
    for path, meta in _proposal_meta():
        areas[path.stem] = [a for a in frontmatter.as_list(meta.get("area")) if a] or ["(none)"]
    out = []
    for p in assumptions.checklists():
        rel = p.relative_to(root).as_posix() if p.is_relative_to(root) else p.as_posix()
        area = ["general"] if p.stem == assumptions.GENERAL else areas.get(p.stem, ["(none)"])
        try:
            items, _ = assumptions.parse(p)
            text = p.read_text(encoding="utf-8")
        except (assumptions.AssumptionError, OSError, UnicodeDecodeError):
            continue
        for i in items:
            out.append({"ref": f"{p.stem}#a{i.n}", "area": area, "state": i.state(),
                        "asked": asked.get((rel, str(i.n))), "answered": None})
        section = ""
        for line in text.splitlines():
            if line.startswith("## "):
                section = line[3:].strip().lower()
            elif section == "settled" and (m := _SETTLED_LINE.match(line)):
                out.append({"ref": f"{p.stem}#a{m.group(1)}", "area": area,
                            "state": "changed" if m.group(2) else "confirmed",
                            "asked": asked.get((rel, m.group(1))), "answered": parse_date(m.group(3))})
    return out


def _proposal_meta() -> list[tuple[Path, dict]]:
    from . import decisions  # noqa: PLC0415
    return decisions.proposals(review.ROOT / "docs" / "proposals")


def coverage_pairs() -> list[dict]:
    hashes = review.all_hashes(review.repo_files())
    ledger = review.reviewed()
    base = review.baselined()
    last: dict[tuple, int] = {}
    for r in review.read_jsonl(review.LEDGER):
        if not r.get("requeue"):
            last[(r["unit"], r["lens"])] = r.get("at", 0)
    return [{"unit": u["id"], "lens": l, "state": review.pair_state(u["id"], l, hashes[u["id"]][l], ledger, base),
             "last": last.get((u["id"], l))} for u in review.UNITS["units"] for l in u["lenses"]]


def escaped_signal(root: Path, commits: list[dict], history: list[dict], ledger: list[dict], all_tasks: list,
                   task_rows: list[dict], lenses_of: dict[str, list[str]], window: int, since: int = 0) -> dict:
    """The `escaped` signal from this repository's records: the fix tasks (`trace.fix_of`), when each
    built task was reviewed (`reviewed_at`), and the trees units were reviewed at."""
    from .trace import fix_of  # noqa: PLC0415 -- see `log`
    views: dict[str, list[dict]] = {}
    fix_owns = {t.id: list(t.owns) for t in all_tasks if fix_of(t, views)[0]}
    fix_tasks = set(fix_owns)
    reviewed_tasks = {r["id"]: reviewed_at(r["built"], r["units"] or [], lenses_of, ledger) for r in task_rows if r["built"]}
    fixes, looked = escaped_fixes(root, window, fix_tasks, reviewed_tasks, since, commits, fix_owns)
    found, placed, untold = escaped_findings(root, history, ledger, review.read_jsonl(review.TREES), window, since, commits)
    return escaped(fixes, looked, found, placed, untold, window)


def retro(since: str | None = None, now: int | None = None) -> dict:
    """Every signal, from this repository's records."""
    root = review.ROOT
    now = now or review.now_ms()
    since_ms = parse_date(since) if since else 0
    history = review.history()
    ledger = review.read_jsonl(review.LEDGER)
    runs = review.runs()
    from . import tasks
    all_tasks = [t for t in tasks.all_tasks() if not t.error]
    lenses = list(review.UNITS.get("lenses") or {})
    lenses_of = {u["id"]: list(u.get("lenses") or []) for u in review.UNITS.get("units") or []}
    accepted = first_added(root, "docs/tasks", re.compile(r"^(title): "))
    task_rows = [{"id": t.id, "accepted": accepted.get((t.rel(), "title")), "started": stamp_ms(t.started),
                  "built": stamp_ms(t.built) if t.status == "built" else 0, "units": t.units} for t in all_tasks]
    project = _project()
    window, escaped_window = rework_days(project), escaped_days(project)
    commits = log(root)
    gates = review.gates()
    reworked = rework_events(root, window, since_ms, commits)
    signals = {
        "findings": findings(history, ledger, lenses, since_ms),
        "kinds": kinds(history, since_ms),
        "assumptions": assumptions_signal(assumption_items(root), now, since_ms),
        "tasks": tasks_signal(runs, {t.id: t.status for t in all_tasks}, since_ms),
        "flakes": flakes(runs, since_ms),
        "rework": rework(reworked, sum(1 for c in commits if c["tasks"] and c["at"] >= since_ms), window),
        "flow": flow(task_rows, ledger, lenses_of, since_ms),
        "coverage": coverage(coverage_pairs(), now),
        # The cost per agent step beside it (harness-independence/02): judged on its own, cost keeps its meaning.
        "cost": {**cost(runs, history, [r["built"] for r in task_rows if r["built"]], since_ms),
                 "steps": steps_signal(review.steps(), since_ms)},
        "gates": gate_time(gates, since_ms),
        "quality": quality(gates, task_rows, history, reworked, since_ms),
        "verified": verified(commits, since_ms),
        "escaped": escaped_signal(root, commits, history, ledger, all_tasks, task_rows, lenses_of, escaped_window, since_ms),
    }
    return {"version": VERSION, "generated": now, "since": since, "reworkDays": window, "escapedDays": escaped_window,
            "signals": signals}


# ---------------------------------------------------------------- Markdown

def _fmt(v) -> str:
    return "–" if v is None else str(v)


def _table(head: list[str], rows: list[list]) -> list[str]:
    """A Markdown table. A `|` in a cell is escaped: some cells are free text from commit messages (a
    `Verified:` stamp's reason), and an unescaped one would split the row into more cells."""
    def cell(c) -> str:
        return _fmt(c).replace("|", "\\|")
    return ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)] + ["| " + " | ".join(cell(c) for c in r) + " |" for r in rows]


def _trend(rows: list[dict], key: str) -> str:
    return ", ".join(f"{r['week']}: {_fmt(r.get(key))}" for r in rows[-8:])  # no value is '–', never 'None'


def markdown(data: dict) -> str:
    s = data["signals"]
    out = ["# Retro" + (f" since {data['since']}" if data.get("since") else ""), "",
           "Computed from the repository's records; each section says from what, and the action it points at.", ""]
    for name, sig in s.items():
        out += [f"## {sig['title']}", "", f"From: {sig['from']}. Points at: {sig['action']}.", ""]
        if sig["status"] == "none":
            out += [f"No data: {sig['note']}."] + _logged_steps(sig) + [""]
            continue
        if sig["status"] == "little":
            out += [f"Too little data to read a trend ({sig['n']} of at least {sig['minimum']}); ratios are left out.", ""]
        out += _section(name, sig, data) + [""]
    return "\n".join(out).rstrip("\n") + "\n"


def _logged_steps(sig: dict) -> list[str]:
    """The per-step part of a cost signal that has no loop run in its window: still drawn when steps are
    (each step is filtered by its own start, so a step can fall inside `--since` while its run does not)."""
    steps = sig.get("steps")
    return _steps_section(steps) if steps and steps.get("status") != "none" else []


def steps_time_note(sig: dict) -> str:
    """Why a role of the steps signal has no median, said only where it applies: steps with no time (their
    time is unknown, never zero), and roles with some timed steps but fewer than `minimum`."""
    roles = sig.get("roles") or []
    untimed = sum(r.get("untimed", 0) for r in roles)
    parts = []
    if untimed:
        parts.append(f"No time recorded for {untimed} of them (the runtime gives no clock): their time is unknown.")
    if any(r["medianSeconds"] is None and r["steps"] - r.get("untimed", 0) > 0 for r in roles):
        parts.append(f"Median and 90th percentile need at least {sig['minimum']} timed steps of a role.")
    return " ".join(parts)


def _steps_section(sig: dict | None) -> list[str]:
    """The cost signal's per-step part: a sub-heading, then its data or why there is none."""
    if not sig:
        return []
    out = ["", f"### {sig['title']}", ""]
    if sig["status"] == "none":
        return out + [f"No data: {sig['note']}."]
    if sig["status"] == "little":
        out += [f"Too little data to read a trend ({sig['n']} of at least {sig['minimum']}); ratios are left out.", ""]
    out += [f"Steps: {sig['n']}, {sig['failed']} failed (no result); the runtime reported no tokens for {sig['noTokens']} "
            f"and no cost for {sig['noCost']}{' (their cost unknown, never estimated)' if sig['noCost'] else ''}. "
            f"{steps_time_note(sig)}", ""]
    return out + _table(["Role", "Steps", "Seconds", "Median s", "90th percentile s", "Failed", "Tokens", "No tokens",
                         "Cost", "No cost"],
                        [[r["role"], r["steps"], r["seconds"], r["medianSeconds"], r["p90Seconds"], r["failed"], r["tokens"],
                          r["noTokens"], r["cost"], r["noCost"]] for r in sig["roles"]])


def _section(name: str, sig: dict, data: dict) -> list[str]:
    if name == "findings":
        lines = _table(["Lens", "Reviews", "Raised", "Fixed", "Refuted", "Rejected", "Questions", "Open", "Refuted share"],
                       [[r["lens"], r["reviews"], r["raised"], r["fixed"], r["refuted"], r["rejected"], r["questions"],
                         r["open"], r["refutedShare"]] for r in sig["lenses"]])
        if sig["silent"]:
            lines += ["", f"Reviewed but raised nothing: {', '.join(sig['silent'])}."]
        return lines + ["", f"Raised per week: {_trend(sig['weeks'], 'raised')}."]
    if name == "kinds":
        lines = _table(["Kind", "Count", "Fixed", "Lenses", "Units"],
                       [[r["kind"], r["count"], r["fixed"], ", ".join(r["lenses"]), ", ".join(r["units"])] for r in sig["kinds"][:20]])
        lines += ["", f"Repeated: {', '.join(sig['repeated']) or 'none'}. Without a kind: {sig['unknown']}."]
        return lines
    if name == "assumptions":
        lines = _table(["Area", "Confirmed", "Changed", "Open", "Changed share"],
                       [[r["area"], r["confirmed"], r["changed"], r["open"], r["changedShare"]] for r in sig["areas"]])
        a, o = sig["answerDays"], sig["openDays"]
        return lines + ["", f"Days to answer: median {_fmt(a['median'])}, longest {_fmt(a['max'])} ({a['n']} known). "
                            f"Open questions have waited: median {_fmt(o['median'])}, longest {_fmt(o['max'])} days ({o['n']} known)."]
    if name == "tasks":
        return [f"Build runs: {sig['runs']}; tasks started: {sig['started']}; built now: {sig['built']}; repairs: "
                f"{sig['repairs']} (per task started: {_fmt(sig['repairRate'])}).",
                f"Started by a run and still not built: {', '.join(sig['failing']) or 'none'}."]
    if name == "flakes":
        lines = [f"Review runs: {sig['reviewRuns']}; build runs: {sig['buildRuns']}."]
        if sig["lenses"]:
            lines += ["Verifiers without a verdict, per lens: " + ", ".join(f"{r['lens']} {r['flakes']}" for r in sig["lenses"]) + "."]
        if sig["steps"]:
            lines += ["Build steps that returned nothing: " + ", ".join(f"{r['step']} {r['flakes']}" for r in sig["steps"]) + "."]
        if not sig["lenses"] and not sig["steps"]:
            lines += ["No flakes."]
        return lines
    if name == "rework":
        lines = [f"Window: {sig['days']} days after a task's commit. Task commits: {sig['taskCommits']}; "
                 f"their lines changed by commits without a `Task:` trailer: {sig['lines']}."]
        if sig["tasks"]:
            lines += [""] + _table(["Task", "Lines reworked"], [[r["task"], r["lines"]] for r in sig["tasks"]])
        return lines
    if name == "flow":
        m = sig["medianDays"]
        lines = [f"Median days: accepted to started {_fmt(m['wait'])}, started to built {_fmt(m['build'])}, "
                 f"built to reviewed {_fmt(m['review'])}.", ""]
        return lines + _table(["Task", "Wait", "Build", "Review"],
                              [[r["id"], r["waitDays"], r["buildDays"], r["reviewDays"] if r["reviewed"] else
                                ("pending" if r["built"] else None)] for r in sig["tasks"][-20:]])
    if name == "coverage":
        st = sig["states"]
        lines = [f"Pairs (unit × lens): {sig['pairs']}: {st['ok']} ok, {st['baseline']} baseline, {st['stale']} stale, "
                 f"{st['never']} never reviewed. Oldest review: {_fmt(sig['oldestDays'])} days."]
        if sig["stale"]:
            lines += [""] + _table(["Unit", "Lens", "State", "Days since reviewed"],
                                   [[p["unit"], p["lens"], p["state"], p["ageDays"]] for p in sig["stale"][:20]])
        return lines
    if name == "cost":
        r, b = sig["review"], sig["build"]
        return [f"Review: {r['runs']} runs, {_fmt(r['agents'])} agents, {r['minutes']} minutes, {r['fixed']} findings fixed; "
                f"per run {_fmt(r['agentsPerRun'])} agents and {_fmt(r['minutesPerRun'])} minutes; per fixed finding "
                f"{_fmt(r['agentsPerFixed'])} agents and {_fmt(r['minutesPerFixed'])} minutes.",
                f"Build: {b['runs']} runs, {_fmt(b['agents'])} agents, {b['minutes']} minutes, {b['built']} tasks built; "
                f"per built task {_fmt(b['agentsPerTask'])} agents and {_fmt(b['minutesPerTask'])} minutes."] + _steps_section(sig.get("steps"))
    if name == "gates":
        lines = [f"Full gate runs: {sig['runs']}, {sig['passed']} passed, {sig['failed']} failed. Median of the passing "
                 f"runs: {_fmt(sig['median'])} s; earlier half {_fmt(sig['firstMedian'])} s, later half "
                 f"{_fmt(sig['lastMedian'])} s (x{_fmt(sig['change'])})."]
        if sig["affected"]["n"]:
            lines += [f"Affected-only runs passing: {sig['affected']['n']}, median {_fmt(sig['affected']['median'])} s."]
        lines += [f"Act: {sig['advice']}." if sig["growing"] else "Not growing: nothing to act on."]
        return lines + [f"Median seconds per week: {_trend(sig['weeks'], 'median')}."]
    if name == "quality":
        lines = _table(["Tasks per batch", "Tasks", "Verified first time", "Share", "Confirmed findings per task",
                        "Batches", "Batch gates passing first time", "Share", "Reworked lines per task"],
                       [[r["size"], r["tasks"], r["firstTime"], r["firstTimeShare"], r["findingsPerTask"], r["batches"],
                         r["batchesFirstTime"], r["batchFirstTimeShare"], r["reworkPerTask"]] for r in sig["sizes"]])
        b = sig["batch"]
        verdict = {"smaller": "Act: propose a smaller batch", "larger": "Act: a larger batch may be proposed",
                   None: "No change to the batch size"}[b["propose"]]
        return lines + ["", f"Tasks per batch now: {_fmt(b['current'])}. {verdict}: {b['why']}."]
    if name == "verified":
        lines = [f"Commits since the first `Verified:` line: {sig['commits']}: {sig['verified']} verified, {sig['none']} "
                 f"`none`, {sig['missing']} without a line. Share verified: {_fmt(sig['verifiedShare'])}."]
        if sig["stamps"]:
            lines += [""] + _table(["Verified:", "Commits"], [[r["stamp"], r["count"]] for r in sig["stamps"][:20]])
        if sig["reasons"]:
            lines += ["", "Why nothing ran: " + "; ".join(f"{r['reason']} ({r['count']})" for r in sig["reasons"][:10]) + "."]
        return lines + ["", f"Verified per week: {_trend(sig['weeks'], 'verified')}."]
    if name == "escaped":
        return escaped_lines(sig)
    return []


def escaped_lines(sig: dict) -> list[str]:
    """The `escaped` signal in Markdown: the counts, what the records can't place, and each event."""
    why = sig.get("untoldWhy") or {}
    lines = [f"Window: {sig['days']} days after the review (`retro.escapedDays`). Fixes looked at: {sig['fixes']}; confirmed findings placed: {sig['findings']}. "
             f"Escaped: {sig['escaped']} ({sig['fromFixes']} fixes of reviewed lines, {sig['fromFindings']} findings in code "
             f"the same lens passed before). Share: {_fmt(sig['share'])}."]
    if sig["untold"]:
        lines.append(f"The records can't place {sig['untold']} findings: {why.get('noLine', 0)} without a file and line, "
                     f"{why.get('noTree', 0)} without the tree they were raised on, {why.get('noPassTree', 0)} with no tree "
                     "known for the lens's earlier pass.")
    if sig["events"]:
        rows = [[e["kind"], e["fix"] if e["kind"] == "finding" else f"{e['fix']} {e.get('subject') or ''}".strip(),
                 e["escapedFrom"] or f"tree {e.get('passedTree')}", e.get("lens") or "–", e["afterDays"]]
                for e in sig["events"][-20:]]
        lines += [""] + _table(["Kind", "Fix", "Escaped from", "Lens", "Days between"], rows)
    return lines


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="discipline retro", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--since", help="only what happened on or after this day (YYYY-MM-DD, UTC)")
    p.add_argument("--json", action="store_true", help="the signals as JSON (stable keys, in this help)")
    a = p.parse_args(argv)
    try:
        if a.since:
            parse_date(a.since)
    except ValueError as e:
        print(f"discipline retro: {e}", file=sys.stderr)
        return 2
    data = retro(a.since)
    print(json.dumps(data, indent=1) if a.json else markdown(data), end="\n" if a.json else "")
    return 0
