"""Live Kanban flow board with systems-thinking signals and longitudinal history: `discipline board`.

    discipline board [--out PATH] [--wip-limit N] [--record] [--history PATH] [--json]

Complement to `discipline report`: where `report` summarises retro signals over weeks, `board`
maps where every proposal, task, and open assumption sits right now across six columns (Proposals,
Queued, Building (WIP), Wait: Input, Review / Approval, Done) and weaves in deterministic
systems-thinking and continuous-improvement flow metrics:

- End-to-end flow: wait (`accepted` -> `started`), build (`started` -> `built`), review
  (`built` -> `reviewed`), lead time `p50` / `p85`, and **Flow Efficiency** (`build / lead`)
- Stability & Little's Law: weekly arrivals vs. completed throughput, flow balance ratio,
  implied queue drain time, and First-Pass Yield (rework / repair drag from `runs.jsonl`)
- Systems-thinking diagnosis: active feedback loop archetype paired with the single highest
  Theory-of-Constraints leverage point, ageing WIP > `p85`, constraint share bar, and dependency hubs
- Continuous improvement over time:
  1. Derived automatically from task & git history (weekly arrivals vs. completed SVG chart and
     earlier-half vs. recent-half improvement deltas)
  2. Optional append-only snapshot log (`--record` -> `.claude/review/flow.jsonl`, merge=union
     friendly) tracking queue depths and flow health across runs with deltas and a stacked
     queue-depth (CFD) SVG chart

No JavaScript, no external URL, nothing fetched: pure HTML, CSS, and inline SVG readable offline,
legible in light and dark (`prefers-color-scheme`), printable, and safe to attach to a pull request.

The default output is `.claude/board.html` in the repository; `--out` writes it elsewhere.
Default runs are strictly read-only; pass `--record` to append a snapshot to `.claude/review/flow.jsonl`.
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import math
import re
import statistics
import sys
from pathlib import Path

from . import assumptions, proposals, review, signals, tasks

DONE_SHOWN = 20
DEFAULT_WIP_LIMIT = 3
HIGH_WAIT_THRESHOLD = 5
HISTORY_SHOWN = 26
WEEKS_SHOWN = 16
MIN_TREND_SAMPLES = 4
FLOW_HISTORY_REL = Path(".claude") / "review" / "flow.jsonl"

CSS = """
:root { color-scheme: light dark; --bg: #ffffff; --surface: #f7f8fa; --fg: #1d2330;
  --muted: #5b6474; --line: #d5dae3; --accent: #3a6fb0; --ok: #2f7d4f; --warn: #c8642b;
  --bad: #c0392b; --wip: #8a4fa8; --prop: #6f8fb3; }
@media (prefers-color-scheme: dark) {
  :root { --bg: #15181e; --surface: #1d212b; --fg: #e4e7ec; --muted: #9aa3b2;
    --line: #39404c; --accent: #6fa3e6; --ok: #5cc28a; --warn: #f0915a;
    --bad: #ec6b5d; --wip: #c38be0; --prop: #8ab0db; }
}
@media print {
  :root { --bg: #ffffff; --surface: #ffffff; --fg: #000000; --muted: #444444; --line: #bbbbbb; }
  .card, .systems, .history { break-inside: avoid; }
}
* { box-sizing: border-box; }
body { background: var(--bg); color: var(--fg); font: 14px/1.4 system-ui, sans-serif;
  margin: 0; padding: 1.25rem; }
header { border-bottom: 1px solid var(--line); padding-bottom: .75rem; margin-bottom: 1rem; }
h1 { font-size: 1.45rem; margin: 0 0 .25rem; }
.meta { color: var(--muted); font-size: 13px; margin: 0; }
.summary { display: flex; flex-wrap: wrap; gap: .5rem 1.25rem; margin: .75rem 0 0; padding: 0;
  list-style: none; font-size: 13px; }
.summary strong { font-size: 1rem; }
.summary .flag { color: var(--bad); }
.systems, .history { background: var(--surface); border: 1px solid var(--line); border-radius: 6px;
  padding: .85rem 1rem; margin-bottom: 1rem; }
.systems-grid, .history-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
  gap: .85rem 1.25rem; align-items: start; }
.systems h2, .history h2 { font-size: .8rem; text-transform: uppercase; letter-spacing: .04em;
  color: var(--muted); margin: 0 0 .4rem; }
.callouts { display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
  gap: .6rem; margin-bottom: .75rem; }
.leverage { margin: 0; padding: .5rem .7rem; background: var(--bg);
  border: 1px solid var(--line); border-left: 3px solid var(--accent); border-radius: 4px;
  font-size: 13px; }
.leverage.warn { border-left-color: var(--warn); }
.leverage.bad { border-left-color: var(--bad); }
.leverage.ok { border-left-color: var(--ok); }
.kpis { display: flex; flex-wrap: wrap; gap: .5rem 1.05rem; margin: 0; padding: 0; list-style: none; }
.kpis li { font-size: 12px; color: var(--muted); }
.kpis strong { display: block; font-size: 1rem; color: var(--fg); font-variant-numeric: tabular-nums; }
.kpis strong.bad { color: var(--bad); }
.kpis strong.warn { color: var(--warn); }
.kpis strong.ok { color: var(--ok); }
.delta { font-size: 11px; font-weight: 500; margin-left: .25rem; color: var(--muted); }
.delta.ok { color: var(--ok); }
.delta.bad { color: var(--bad); }
.bar { display: flex; height: 12px; border-radius: 4px; overflow: hidden; border: 1px solid var(--line);
  background: var(--bg); margin: .25rem 0 .4rem; }
.seg-proposals { background: var(--prop); fill: var(--prop); }
.seg-queued { background: var(--muted); fill: var(--muted); }
.seg-building { background: var(--wip); fill: var(--wip); }
.seg-wait { background: var(--warn); fill: var(--warn); }
.seg-review { background: var(--accent); fill: var(--accent); }
.seg-done { background: var(--ok); fill: var(--ok); }
.legend { display: flex; flex-wrap: wrap; gap: .25rem .75rem; list-style: none; margin: 0; padding: 0;
  font-size: 11px; color: var(--muted); }
.sw { display: inline-block; width: .7em; height: .7em; border-radius: 2px; margin-right: .25rem;
  vertical-align: -1px; }
.hubs { list-style: none; margin: 0; padding: 0; font-size: 12px; }
.hubs li { display: flex; justify-content: space-between; gap: .5rem; padding: .15rem 0;
  border-bottom: 1px dashed var(--line); }
.hubs li:last-child { border-bottom: none; }
.hubs code { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 11px; }
svg.chart { display: block; width: 100%; max-width: 560px; height: auto; margin: .25rem 0 .4rem;
  background: var(--bg); border: 1px solid var(--line); border-radius: 4px; }
svg.chart text { fill: var(--muted); font: 10px system-ui, sans-serif; }
svg.chart .axis { stroke: var(--line); stroke-width: 1; }
svg.chart .line-arr { fill: none; stroke: var(--warn); stroke-width: 2; }
svg.chart .line-done { fill: none; stroke: var(--ok); stroke-width: 2; }
svg.chart .dot-arr { fill: var(--warn); }
svg.chart .dot-done { fill: var(--ok); }
.trend-note { font-size: 12px; color: var(--muted); margin: .3rem 0 0; }
.trend-note strong { color: var(--fg); }
.trend-note .ok { color: var(--ok); }
.trend-note .bad { color: var(--bad); }
.board { display: grid; grid-template-columns: repeat(6, minmax(220px, 1fr)); gap: .75rem;
  align-items: start; overflow-x: auto; padding-bottom: .5rem; }
.col { background: var(--surface); border: 1px solid var(--line); border-radius: 6px; padding: .6rem;
  min-height: 120px; }
.col h2 { font-size: .85rem; text-transform: uppercase; letter-spacing: .04em; margin: 0 0 .5rem;
  display: flex; justify-content: space-between; align-items: center; color: var(--muted); }
.count { background: var(--bg); border: 1px solid var(--line); border-radius: 999px;
  padding: 0 .45rem; font-size: .75rem; color: var(--fg); }
.card { background: var(--bg); border: 1px solid var(--line); border-left: 3px solid var(--accent);
  border-radius: 4px; padding: .5rem .6rem; margin-bottom: .5rem; }
.card:last-child { margin-bottom: 0; }
.card.wip { border-left-color: var(--wip); }
.card.wait { border-left-color: var(--warn); }
.card.blocking { border-left-color: var(--bad); }
.card.review { border-left-color: var(--accent); }
.card.done { border-left-color: var(--ok); }
.card.blocked { border-left-color: var(--bad); }
.id { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 11px;
  color: var(--muted); margin: 0 0 .2rem; word-break: break-word; }
.title { font-weight: 600; font-size: 13px; margin: 0 0 .3rem; word-break: break-word; }
.sub { color: var(--muted); font-size: 12px; margin: 0; word-break: break-word; }
.badge { display: inline-block; font-size: 11px; border: 1px solid var(--line); border-radius: 3px;
  padding: 0 .3rem; margin: .25rem .25rem 0 0; color: var(--muted); }
.badge.blocking, .badge.blocked { border-color: var(--bad); color: var(--bad); }
.badge.warn { border-color: var(--warn); color: var(--warn); }
.badge.ok { border-color: var(--ok); color: var(--ok); }
.badge.wip { border-color: var(--wip); color: var(--wip); }
.empty { color: var(--muted); font-style: italic; font-size: 12px; margin: .25rem 0; }
.more { color: var(--muted); font-size: 12px; margin: .4rem 0 0; }
""".strip()


def _esc(value: object) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def _parse_stamp(stamp: str) -> dt.datetime | None:
    if not stamp:
        return None
    text = stamp.strip()
    try:
        if len(text) == 10:
            day = dt.date.fromisoformat(text)
            return dt.datetime(day.year, day.month, day.day, tzinfo=dt.timezone.utc)
        parsed = dt.datetime.fromisoformat(text.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=dt.timezone.utc)
        return parsed
    except ValueError:
        return None


def _ms_to_dt(ms: int | None) -> dt.datetime | None:
    if not isinstance(ms, int) or ms <= 0:
        return None
    return dt.datetime.fromtimestamp(ms / 1000.0, tz=dt.timezone.utc)


def _age_minutes(stamp: str, now: dt.datetime) -> float | None:
    parsed = _parse_stamp(stamp)
    if parsed is None:
        return None
    return max(0.0, (now - parsed).total_seconds() / 60.0)


def _age_days(stamp: str, now: dt.datetime) -> int | None:
    mins = _age_minutes(stamp, now)
    return None if mins is None else int(mins // 1440)


def _fmt_duration(minutes: float | None) -> str:
    if minutes is None:
        return "n/a"
    if minutes < 120:
        return f"{round(minutes, 1):g}m"
    if minutes < 48 * 60:
        return f"{round(minutes / 60.0, 1):g}h"
    return f"{round(minutes / 1440.0, 1):g}d"


def _fmt_pct(value: float | None) -> str:
    return "n/a" if value is None else f"{round(value):g}%"


def _percentile(values: list[float], pct: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    rank = max(1, math.ceil(pct * len(ordered)))
    return round(ordered[min(rank, len(ordered)) - 1], 1)


def _median(values: list[float]) -> float | None:
    return round(statistics.median(values), 1) if values else None


def _iso_week(ts: dt.datetime) -> str:
    y, w, _ = ts.date().isocalendar()
    return f"{y}-W{w:02d}"


def _pct_change(earlier: float | None, recent: float | None) -> float | None:
    if earlier is None or recent is None or earlier <= 0:
        return None
    return round((recent - earlier) * 100.0 / earlier, 1)


# ---------------------------------------------------------------- flow & systems thinking

def _compute_flow(
    all_task_rows: list[dict],
    runs: list[dict],
    in_flight_count: int,
) -> dict:
    """Computes end-to-end flow efficiency, lead time, weekly arrivals vs. throughput, Little's Law
    drain estimate, rework/first-pass yield, and earlier-vs-recent improvement direction."""
    wait_mins: list[float] = []
    build_mins: list[float] = []
    review_mins: list[float] = []
    lead_mins: list[float] = []
    eff_samples: list[float] = []

    completed_timeline: list[dict] = []
    week_events: list[tuple[int, dict]] = []

    for row in all_task_rows:
        acc_ms = row.get("acceptedMs")
        st_dt = _parse_stamp(row.get("started", ""))
        bu_dt = _parse_stamp(row.get("built", ""))
        rev_ms = row.get("reviewedMs")
        st_ms = int(st_dt.timestamp() * 1000) if st_dt else None
        bu_ms = int(bu_dt.timestamp() * 1000) if bu_dt else None

        if acc_ms:
            week_events.append((acc_ms, {"arrived": 1}))
        elif st_ms:
            week_events.append((st_ms, {"arrived": 1}))

        wait_m = (st_ms - acc_ms) / 60000.0 if acc_ms and st_ms and st_ms >= acc_ms else None
        build_m = (bu_ms - st_ms) / 60000.0 if st_ms and bu_ms and bu_ms >= st_ms else None
        review_m = (rev_ms - bu_ms) / 60000.0 if bu_ms and rev_ms and rev_ms >= bu_ms else None

        if wait_m is not None:
            wait_mins.append(wait_m)
        if build_m is not None:
            build_mins.append(build_m)
        if review_m is not None:
            review_mins.append(review_m)

        end_ms = rev_ms or bu_ms
        start_anchor = acc_ms or st_ms
        lead_m = (end_ms - start_anchor) / 60000.0 if start_anchor and end_ms and end_ms >= start_anchor else None
        if lead_m is not None and row.get("state") == "done":
            lead_mins.append(lead_m)

        if build_m is not None and lead_m is not None and lead_m > 0 and acc_ms is not None and row.get("state") == "done":
            eff_samples.append(min(100.0, build_m * 100.0 / lead_m))

        if row.get("state") == "done" and (rev_ms or bu_ms):
            done_ms = rev_ms or bu_ms
            assert done_ms is not None
            week_events.append((done_ms, {"completed": 1}))
            completed_timeline.append({
                "id": row["id"],
                "doneMs": done_ms,
                "buildMin": round(build_m, 1) if build_m is not None else None,
                "leadMin": round(lead_m, 1) if lead_m is not None else None,
                "flowEffPct": round(min(100.0, build_m * 100.0 / lead_m), 1)
                if build_m is not None and lead_m is not None and lead_m > 0 and acc_ms is not None
                else None,
            })

    completed_timeline.sort(key=lambda r: (r["doneMs"], r["id"]))

    med_wait = _median(wait_mins)
    med_build = _median(build_mins)
    med_review = _median(review_mins)
    lead_p50 = _percentile(lead_mins, 0.50)
    lead_p85 = _percentile(lead_mins, 0.85)
    lead_max = round(max(lead_mins), 1) if lead_mins else None

    if eff_samples:
        flow_eff = round(statistics.median(eff_samples), 1)
    elif med_build is not None and (med_wait is not None or med_review is not None):
        denom = (med_wait or 0.0) + med_build + (med_review or 0.0)
        flow_eff = round(min(100.0, med_build * 100.0 / denom), 1) if denom > 0 else None
    else:
        flow_eff = None

    # Weekly arrivals vs. completed throughput (reuses signals.weeks so empty weeks are zero-filled)
    weekly_rows = signals.weeks(week_events, ("arrived", "completed"))[-WEEKS_SHOWN:]
    recent_weeks = weekly_rows[-4:]
    recent_arrived = sum(w["arrived"] for w in recent_weeks)
    recent_completed = sum(w["completed"] for w in recent_weeks)
    week_span = len(recent_weeks)
    avg_throughput_wk = round(recent_completed / week_span, 2) if week_span else 0.0
    avg_arrival_wk = round(recent_arrived / week_span, 2) if week_span else 0.0
    if recent_completed > 0:
        arrival_ratio = round(recent_arrived / recent_completed, 2)
    else:
        arrival_ratio = None

    if arrival_ratio is None:
        balance = "unknown"
    elif arrival_ratio > 1.15:
        balance = "accumulating"
    elif arrival_ratio < 0.85:
        balance = "draining"
    else:
        balance = "balanced"

    drain_weeks = round(in_flight_count / avg_throughput_wk, 1) if avg_throughput_wk > 0 and in_flight_count > 0 else None

    # First-pass yield / rework drag from build runs
    build_runs = [r for r in runs if r.get("loop") == "build"]
    tasks_started_runs = sum(len(r.get("tasks") or []) for r in build_runs)
    repairs_total = sum(r.get("repairs") or 0 for r in build_runs)
    if tasks_started_runs > 0:
        fpy = round(max(0.0, (1.0 - repairs_total / tasks_started_runs) * 100.0), 1)
    else:
        fpy = None

    # Continuous-improvement comparison: earlier half vs. recent half of completed tasks
    improvement: dict = {
        "enough": len(completed_timeline) >= MIN_TREND_SAMPLES,
        "sampleSize": len(completed_timeline),
        "minimum": MIN_TREND_SAMPLES,
        "cycleP50EarlierMin": None,
        "cycleP50RecentMin": None,
        "cycleP50ChangePct": None,
        "leadP50EarlierMin": None,
        "leadP50RecentMin": None,
        "leadP50ChangePct": None,
        "flowEffEarlierPct": None,
        "flowEffRecentPct": None,
        "flowEffDeltaPp": None,
        "direction": "insufficient",
    }
    if len(completed_timeline) >= MIN_TREND_SAMPLES:
        mid = len(completed_timeline) // 2
        earlier = completed_timeline[:mid]
        recent = completed_timeline[mid:]
        c_early = _median([r["buildMin"] for r in earlier if r["buildMin"] is not None])
        c_recent = _median([r["buildMin"] for r in recent if r["buildMin"] is not None])
        l_early = _median([r["leadMin"] for r in earlier if r["leadMin"] is not None])
        l_recent = _median([r["leadMin"] for r in recent if r["leadMin"] is not None])
        e_early = _median([r["flowEffPct"] for r in earlier if r["flowEffPct"] is not None])
        e_recent = _median([r["flowEffPct"] for r in recent if r["flowEffPct"] is not None])
        c_chg = _pct_change(c_early, c_recent)
        l_chg = _pct_change(l_early, l_recent)
        e_delta = round(e_recent - e_early, 1) if e_early is not None and e_recent is not None else None

        # Judge overall direction from lead time if available, else build cycle time
        primary_chg = l_chg if l_chg is not None else c_chg
        if primary_chg is None:
            direction = "steady"
        elif primary_chg <= -10.0:
            direction = "improving"
        elif primary_chg >= 10.0:
            direction = "degrading"
        else:
            direction = "steady"

        improvement.update({
            "cycleP50EarlierMin": c_early,
            "cycleP50RecentMin": c_recent,
            "cycleP50ChangePct": c_chg,
            "leadP50EarlierMin": l_early,
            "leadP50RecentMin": l_recent,
            "leadP50ChangePct": l_chg,
            "flowEffEarlierPct": e_early,
            "flowEffRecentPct": e_recent,
            "flowEffDeltaPp": e_delta,
            "direction": direction,
        })

    return {
        "stageMediansMinutes": {"wait": med_wait, "build": med_build, "review": med_review},
        "leadTimeSampleSize": len(lead_mins),
        "leadTimeMinutes": {"p50": lead_p50, "p85": lead_p85, "max": lead_max},
        "flowEfficiencyPct": flow_eff,
        "flowEfficiencySampleSize": len(eff_samples),
        "throughput": {
            "weeks": weekly_rows,
            "recentWeeks": week_span,
            "arrivedRecent": recent_arrived,
            "completedRecent": recent_completed,
            "avgArrivedPerWeek": avg_arrival_wk,
            "avgCompletedPerWeek": avg_throughput_wk,
            "arrivalDepartureRatio": arrival_ratio,
            "balance": balance,
            "impliedDrainWeeks": drain_weeks,
        },
        "quality": {
            "buildRuns": len(build_runs),
            "tasksStarted": tasks_started_runs,
            "repairs": repairs_total,
            "firstPassYieldPct": fpy,
        },
        "improvement": improvement,
    }


def _diagnose_system_loop(
    cols: dict[str, list[dict]],
    systems: dict,
    flow: dict,
) -> dict:
    """Names the active systems-thinking feedback loop currently dominating flow."""
    blocking_count = sum(1 for c in cols["wait"] if c["blocking"])
    wait_count = len(cols["wait"])
    review_count = len(cols["review"])
    wip_over = systems["wipOverLimit"]
    ageing = systems["ageingWip"]
    flow_eff = flow["flowEfficiencyPct"]
    tp = flow["throughput"]
    fpy = flow["quality"]["firstPassYieldPct"]

    if blocking_count > 0 or (systems["constraint"] and systems["constraint"]["stage"] == "wait" and wait_count >= HIGH_WAIT_THRESHOLD):
        return {
            "id": "human-feedback-delay",
            "name": "Human feedback-loop delay",
            "tone": "bad" if blocking_count else "warn",
            "explanation": (
                f"{wait_count} open assumption{'s' if wait_count != 1 else ''} "
                f"({blocking_count} blocking) hold the dominant queue; slow human answers amplify "
                "rework risk on downstream tasks."
            ),
        }
    if tp["balance"] == "accumulating" and (wip_over or ageing or len(cols["queued"]) > 0):
        return {
            "id": "queue-growth-loop",
            "name": "Reinforcing queue-growth loop",
            "tone": "bad",
            "explanation": (
                f"Arrivals ({tp['avgArrivedPerWeek']:g}/wk) exceed throughput "
                f"({tp['avgCompletedPerWeek']:g}/wk); by Little's Law, lead time will keep climbing "
                "until intake slows or WIP is capped."
            ),
        }
    if review_count > 0 and (review_count >= max(2, systems["wipCount"] + 1) or (flow["stageMediansMinutes"]["review"] or 0) > (flow["stageMediansMinutes"]["build"] or 0) * 2):
        return {
            "id": "downstream-review-bottleneck",
            "name": "Downstream review bottleneck",
            "tone": "warn",
            "explanation": (
                f"{review_count} built item{'s' if review_count != 1 else ''} waiting to clear review/approval; "
                "starting new builds before draining review increases WIP without increasing throughput."
            ),
        }
    if fpy is not None and fpy < 75.0 and flow["quality"]["tasksStarted"] >= 3:
        return {
            "id": "rework-failure-demand",
            "name": "Rework / failure-demand drag",
            "tone": "warn",
            "explanation": (
                f"First-pass yield is {_fmt_pct(fpy)} ({flow['quality']['repairs']} repairs across "
                f"{flow['quality']['tasksStarted']} starts); rework is silently consuming build capacity."
            ),
        }
    if flow_eff is not None and flow_eff < 25.0 and flow["leadTimeSampleSize"] >= 2:
        return {
            "id": "wait-dominated-flow",
            "name": "Queue-wait dominated flow",
            "tone": "warn",
            "explanation": (
                f"Flow efficiency is {_fmt_pct(flow_eff)} (active build {_fmt_duration(flow['stageMediansMinutes']['build'])} "
                f"vs. lead {_fmt_duration(flow['leadTimeMinutes']['p50'])}); speeding up coding moves lead time far less "
                "than cutting wait states."
            ),
        }
    if wip_over or ageing:
        return {
            "id": "wip-congestion",
            "name": "WIP congestion loop",
            "tone": "warn",
            "explanation": (
                f"WIP is {systems['wipCount']}/{systems['wipLimit']} with {len(ageing)} ageing item(s); "
                "context-switching and partial work are stretching cycle time."
            ),
        }
    return {
        "id": "balanced-pull",
        "name": "Balanced pull flow",
        "tone": "ok",
        "explanation": (
            "WIP is within cap with no dominant congestion loop; pull small batches and monitor "
            "flow efficiency across runs."
        ),
    }


def _compute_systems(cols: dict[str, list[dict]], wip_limit: int) -> dict:
    cycle_times: list[float] = []
    for t in cols["done"]:
        sd = _parse_stamp(t.get("started", ""))
        bd = _parse_stamp(t.get("built", ""))
        if sd is not None and bd is not None and bd >= sd:
            cycle_times.append((bd - sd).total_seconds() / 60.0)

    p50 = _percentile(cycle_times, 0.50)
    p85 = _percentile(cycle_times, 0.85)
    max_ct = round(max(cycle_times), 1) if cycle_times else None

    ageing_wip: list[str] = []
    for t in cols["building"]:
        age_m = t.get("ageMinutes")
        is_ageing = p85 is not None and age_m is not None and age_m > p85
        t["ageingOverP85"] = is_ageing
        if is_ageing:
            ageing_wip.append(t["id"])

    wip_count = len(cols["building"])
    wip_over = wip_count > wip_limit

    blocking_count = sum(1 for c in cols["wait"] if c["blocking"])
    blocked_tasks = [t["id"] for t in cols["queued"] if t["state"] == "blocked"]
    returned_props = [p["id"] for p in cols["proposals"] if p.get("returned")]

    fan_in: dict[str, int] = {}
    for col_name in ("queued", "building", "review", "done"):
        for t in cols[col_name]:
            for dep in t.get("dependsOn", []):
                fan_in[dep] = fan_in.get(dep, 0) + 1
    dep_hubs = [
        {"id": tid, "dependents": n}
        for tid, n in sorted(fan_in.items(), key=lambda kv: (-kv[1], kv[0]))[:5]
    ]

    active_stages = [
        ("proposals", "Proposals", len(cols["proposals"])),
        ("queued", "Queued", len(cols["queued"])),
        ("building", "Building (WIP)", wip_count),
        ("wait", "Wait: Input", len(cols["wait"])),
        ("review", "Review / Approval", len(cols["review"])),
    ]
    total_active = sum(n for _, _, n in active_stages)
    if total_active > 0:
        top_key, top_label, top_count = max(active_stages, key=lambda row: row[2])
        constraint = {
            "stage": top_key,
            "label": top_label,
            "count": top_count,
            "sharePct": round(top_count * 100.0 / total_active),
        }
    else:
        constraint = None

    if blocking_count:
        leverage_tone = "bad"
        leverage_text = (
            f"Resolve {blocking_count} blocking assumption{'s' if blocking_count != 1 else ''} first "
            "before pulling new work."
        )
    elif blocked_tasks:
        leverage_tone = "bad"
        leverage_text = (
            f"Unblock {len(blocked_tasks)} stuck task{'s' if len(blocked_tasks) != 1 else ''} "
            f"({', '.join(blocked_tasks[:3])}) before starting new WIP."
        )
    elif ageing_wip:
        leverage_tone = "bad"
        leverage_text = (
            f"Finish or split {len(ageing_wip)} ageing WIP item{'s' if len(ageing_wip) != 1 else ''} "
            f"exceeding p85 cycle time ({_fmt_duration(p85)}): {', '.join(ageing_wip[:3])}."
        )
    elif wip_over:
        leverage_tone = "warn"
        leverage_text = (
            f"WIP is {wip_count}/{wip_limit}. Stop starting new tasks and finish or unblock current work."
        )
    elif cols["review"]:
        leverage_tone = "warn"
        leverage_text = (
            f"Clear {len(cols['review'])} item{'s' if len(cols['review']) != 1 else ''} in "
            "Review / Approval so finished work exits the system."
        )
    elif len(cols["wait"]) >= HIGH_WAIT_THRESHOLD:
        leverage_tone = "warn"
        leverage_text = (
            f"Constraint is Wait: Input ({len(cols['wait'])} open assumptions). "
            "Settling these closes feedback loops before accepting more proposals."
        )
    elif returned_props:
        leverage_tone = "warn"
        leverage_text = (
            f"Revisit {len(returned_props)} returned proposal{'s' if len(returned_props) != 1 else ''} "
            f"({', '.join(returned_props[:3])})."
        )
    elif cols["queued"]:
        leverage_tone = "ok"
        leverage_text = f"Pull the next task from Queued ({len(cols['queued'])} waiting)."
    elif cols["proposals"]:
        leverage_tone = "ok"
        leverage_text = f"Review {len(cols['proposals'])} waiting proposal{'s' if len(cols['proposals']) != 1 else ''}."
    else:
        leverage_tone = "ok"
        leverage_text = "Flow is clear: no open WIP, queues, or waiting assumptions."

    return {
        "wipLimit": wip_limit,
        "wipCount": wip_count,
        "wipOverLimit": wip_over,
        "cycleTimeSampleSize": len(cycle_times),
        "cycleTimeMinutes": {"p50": p50, "p85": p85, "max": max_ct},
        "ageingWip": ageing_wip,
        "blockedTasks": blocked_tasks,
        "returnedProposals": returned_props,
        "totalActive": total_active,
        "stageShare": [
            {
                "key": k,
                "label": lbl,
                "count": n,
                "pct": round(n * 100.0 / total_active) if total_active else 0,
            }
            for k, lbl, n in active_stages
        ],
        "constraint": constraint,
        "leverage": {"tone": leverage_tone, "text": leverage_text},
        "dependencyHubs": dep_hubs,
    }


# ---------------------------------------------------------------- snapshot history (.claude/review/flow.jsonl)

def default_history_path(root: Path | None = None) -> Path:
    return (root or review.ROOT) / FLOW_HISTORY_REL


def read_history(path: Path) -> list[dict]:
    """Reads append-only JSONL flow snapshots, sorted chronologically by `at` (ms)."""
    if not path.is_file():
        return []
    entries: list[dict] = []
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict) and isinstance(row.get("at"), int):
            entries.append(row)
    entries.sort(key=lambda r: r["at"])
    return entries


def make_history_entry(data: dict) -> dict:
    """Builds one compact, append-only JSONL record from a board snapshot."""
    parsed_now = _parse_stamp(data["generatedAt"])
    at_ms = int(parsed_now.timestamp() * 1000) if parsed_now else review.now_ms()
    sys_info = data["systems"]
    flow = data["flow"]
    return {
        "at": at_ms,
        "date": data["generatedAt"][:10],
        "wipLimit": sys_info["wipLimit"],
        "counts": dict(data["counts"]),
        "totalActive": sys_info["totalActive"],
        "ageingWip": len(sys_info["ageingWip"]),
        "cycleP50Min": sys_info["cycleTimeMinutes"]["p50"],
        "cycleP85Min": sys_info["cycleTimeMinutes"]["p85"],
        "leadP50Min": flow["leadTimeMinutes"]["p50"],
        "flowEfficiencyPct": flow["flowEfficiencyPct"],
        "firstPassYieldPct": flow["quality"]["firstPassYieldPct"],
        "constraint": sys_info["constraint"]["stage"] if sys_info["constraint"] else None,
        "loop": sys_info["systemLoop"]["id"] if "systemLoop" in sys_info else None,
    }


def record_snapshot(data: dict, path: Path) -> dict:
    """Appends one snapshot line to `path` (creates parent dirs if needed) and returns the entry."""
    entry = make_history_entry(data)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, separators=(",", ":")) + "\n")
    return entry


def _delta_pair(curr: float | int | None, prev: float | int | None) -> float | int | None:
    if curr is None or prev is None:
        return None
    diff = curr - prev
    return round(diff, 1) if isinstance(diff, float) else diff


def _summarize_history(entries: list[dict], current_entry: dict, path_label: str) -> dict:
    """Computes deltas vs. previous recorded snapshot and baseline (first snapshot)."""
    recent = entries[-HISTORY_SHOWN:]
    # Compare against the latest recorded snapshot that isn't identical in timestamp to current
    prior = [e for e in entries if e.get("at") != current_entry["at"]]
    prev = prior[-1] if prior else None
    baseline = prior[0] if len(prior) >= 2 else None

    def deltas_against(ref: dict | None) -> dict | None:
        if ref is None:
            return None
        rc = ref.get("counts") or {}
        cc = current_entry["counts"]
        return {
            "at": ref.get("at"),
            "date": ref.get("date") or (_ms_to_dt(ref.get("at")).date().isoformat() if _ms_to_dt(ref.get("at")) else ""),
            "totalActive": _delta_pair(current_entry["totalActive"], ref.get("totalActive")),
            "wait": _delta_pair(cc.get("wait"), rc.get("wait")),
            "done": _delta_pair(cc.get("done"), rc.get("done")),
            "cycleP85Min": _delta_pair(current_entry["cycleP85Min"], ref.get("cycleP85Min")),
            "flowEfficiencyPct": _delta_pair(current_entry["flowEfficiencyPct"], ref.get("flowEfficiencyPct")),
        }

    return {
        "path": path_label,
        "count": len(entries),
        "snapshots": recent,
        "vsPrevious": deltas_against(prev),
        "vsBaseline": deltas_against(baseline),
    }


def snapshot(
    found_proposals: list[proposals.Proposal] | None = None,
    found_tasks: list[tasks.Task] | None = None,
    rows: list[dict] | None = None,
    found_assumptions: list[assumptions.Item] | None = None,
    now: dt.datetime | None = None,
    wip_limit: int = DEFAULT_WIP_LIMIT,
    accepted_by_rel: dict[str, int] | None = None,
    lenses_of: dict[str, list[str]] | None = None,
    runs: list[dict] | None = None,
    history_entries: list[dict] | None = None,
    history_path: Path | None = None,
) -> dict:
    """Builds the Kanban column snapshot, systems-thinking signals, derived flow metrics, and
    longitudinal history summary from repository records."""
    now = now or dt.datetime.now(dt.timezone.utc)
    from_repo = (
        found_proposals is None
        and found_tasks is None
        and rows is None
        and found_assumptions is None
    )

    if found_proposals is None:
        found_proposals = proposals.all_proposals()
    if found_tasks is None:
        found_tasks = tasks.all_tasks()
    if rows is None:
        rows = tasks.ledger_rows()
    if found_assumptions is None:
        found_assumptions = assumptions.all_items()

    if accepted_by_rel is None:
        if from_repo:
            raw_acc = signals.first_added(review.ROOT, "docs/tasks", re.compile(r"^(title): "))
            accepted_by_rel = {path_str: ms for (path_str, _), ms in raw_acc.items()}
        else:
            accepted_by_rel = {}
    if lenses_of is None:
        if from_repo:
            lenses_of = {u["id"]: list(u.get("lenses") or []) for u in review.UNITS.get("units") or []}
        else:
            lenses_of = {}
    if runs is None:
        runs = review.runs() if from_repo else []

    cols: dict[str, list[dict]] = {
        "proposals": [],
        "queued": [],
        "building": [],
        "wait": [],
        "review": [],
        "done": [],
    }

    for p in found_proposals:
        if p.status in ("dropped", "built"):
            continue
        if p.status == "building" and p.tasks > 0:
            continue
        if p.status == "accepted" and p.tasks > 0:
            continue
        cols["proposals"].append({
            "id": p.name,
            "title": p.title or p.name,
            "status": p.status or "proposal",
            "acceptedBy": p.accepted_by,
            "returned": bool(p.returned),
            "returnedWhy": p.returned_why,
            "tasks": p.tasks,
            "missing": p.missing,
            "error": p.error,
        })

    all_task_rows: list[dict] = []
    for t in found_tasks:
        st = tasks.state(t, rows)
        if st == "dropped":
            continue
        anchor = t.started if st == "building" else t.built
        rel = t.rel() if hasattr(t, "rel") else t.path.as_posix()
        acc_ms = accepted_by_rel.get(rel) or accepted_by_rel.get(t.id)
        built_ms = tasks.stamp_ms(t.built) if t.status == "built" and t.built else 0
        rev_ms = tasks.review_progress(built_ms, t.units, lenses_of, rows)[1] if built_ms else None

        base = {
            "id": t.id,
            "title": t.title or t.id,
            "proposal": t.proposal,
            "state": st,
            "ownsCount": len(t.owns),
            "dependsOn": list(t.depends_on),
            "blockedBy": t.blocked_by,
            "started": t.started,
            "built": t.built,
            "acceptedMs": acc_ms,
            "reviewedMs": rev_ms,
            "ageDays": _age_days(anchor, now),
            "ageMinutes": _age_minutes(anchor, now),
            "ageingOverP85": False,
            "error": t.error,
        }
        all_task_rows.append(base)
        if st in ("draft", "ready", "blocked"):
            cols["queued"].append(base)
        elif st == "building":
            cols["building"].append(base)
        elif st in ("built", "approval"):
            cols["review"].append(base)
        elif st == "done":
            cols["done"].append(base)

    for item in found_assumptions:
        if item.state() != "open":
            continue
        cols["wait"].append({
            "id": item.ref,
            "file": item.file,
            "n": item.n,
            "title": item.question,
            "blocking": item.blocking,
            "task": item.task,
            "note": item.note,
        })

    cols["wait"].sort(key=lambda c: (not c["blocking"], c["file"], c["n"]))
    cols["done"].sort(key=lambda c: (c["built"] or "", c["id"]), reverse=True)
    cols["queued"].sort(key=lambda c: ({"blocked": 0, "ready": 1, "draft": 2}.get(c["state"], 3), c["id"]))

    blocking_count = sum(1 for c in cols["wait"] if c["blocking"])
    systems = _compute_systems(cols, max(1, wip_limit))
    in_flight = len(cols["queued"]) + len(cols["building"]) + len(cols["review"])
    flow = _compute_flow(all_task_rows, runs, in_flight)
    systems["systemLoop"] = _diagnose_system_loop(cols, systems, flow)

    result = {
        "generatedAt": now.replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "counts": {k: len(v) for k, v in cols.items()} | {"blocking": blocking_count},
        "systems": systems,
        "flow": flow,
        "columns": cols,
    }

    hist_file = history_path or default_history_path()
    if history_entries is None:
        history_entries = read_history(hist_file) if (from_repo or history_path is not None) else []
    path_label = (
        hist_file.relative_to(review.ROOT).as_posix()
        if hist_file.is_relative_to(review.ROOT)
        else hist_file.as_posix()
    )
    result["history"] = _summarize_history(history_entries, make_history_entry(result), path_label)
    return result


# ---------------------------------------------------------------- HTML / inline SVG rendering

def _badges(items: list[tuple[str, str]]) -> str:
    return "".join(
        f'<span class="badge {_esc(cls)}">{_esc(label)}</span>' if cls else f'<span class="badge">{_esc(label)}</span>'
        for label, cls in items
    )


def _fmt_delta(value: float | int | None, unit: str = "", lower_is_better: bool = True) -> str:
    if value is None or value == 0:
        return ""
    sign = "+" if value > 0 else ""
    good = (value < 0) if lower_is_better else (value > 0)
    cls = "ok" if good else "bad"
    num_str = f"{value:g}" if isinstance(value, float) else str(value)
    return f'<span class="delta {cls}">{sign}{num_str}{_esc(unit)}</span>'


def _svg_throughput(weeks: list[dict]) -> str:
    """Pure inline SVG chart of weekly Arrivals vs. Completed throughput (zero JS)."""
    if not weeks:
        return '<p class="empty">No weekly arrival or completion timestamps yet.</p>'
    w, h = 540, 140
    left, right, top, bottom = 34, 14, 14, 24
    pw, ph = w - left - right, h - top - bottom
    vmax = max((max(row.get("arrived", 0), row.get("completed", 0)) for row in weeks), default=0) or 1
    step = pw / (len(weeks) - 1) if len(weeks) > 1 else 0

    def xy(i: int, val: float) -> tuple[float, float]:
        x = left + (i * step if len(weeks) > 1 else pw / 2)
        y = top + ph - (val / vmax) * ph
        return round(x, 1), round(y, 1)

    parts = [
        f'<svg class="chart" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="Weekly arrivals vs completed throughput">',
        "<title>Weekly arrivals vs. completed throughput</title>",
        f'<line class="axis" x1="{left}" y1="{top + ph}" x2="{w - right}" y2="{top + ph}"/>',
        f'<line class="axis" x1="{left}" y1="{top}" x2="{w - right}" y2="{top}"/>',
        f'<text x="{left - 5}" y="{top + ph + 3}" text-anchor="end">0</text>',
        f'<text x="{left - 5}" y="{top + 4}" text-anchor="end">{vmax}</text>',
    ]
    every = max(1, (len(weeks) + 4) // 5)
    for i, row in enumerate(weeks):
        if i % every == 0 or i == len(weeks) - 1:
            x, _ = xy(i, 0)
            parts.append(f'<text x="{x}" y="{h - 7}" text-anchor="middle">{_esc(row["week"])}</text>')

    arr_pts = [xy(i, row.get("arrived", 0)) for i, row in enumerate(weeks)]
    done_pts = [xy(i, row.get("completed", 0)) for i, row in enumerate(weeks)]
    if len(weeks) > 1:
        parts.append(f'<polyline class="line-arr" points="{" ".join(f"{x},{y}" for x, y in arr_pts)}"/>')
        parts.append(f'<polyline class="line-done" points="{" ".join(f"{x},{y}" for x, y in done_pts)}"/>')
    for (x, y), row in zip(arr_pts, weeks):
        parts.append(f'<circle class="dot-arr" cx="{x}" cy="{y}" r="3"><title>{_esc(row["week"])}: arrived {row.get("arrived", 0)}</title></circle>')
    for (x, y), row in zip(done_pts, weeks):
        parts.append(f'<circle class="dot-done" cx="{x}" cy="{y}" r="3"><title>{_esc(row["week"])}: completed {row.get("completed", 0)}</title></circle>')
    parts.append("</svg>")
    legend = (
        '<ul class="legend">'
        '<li><span class="sw seg-wait"></span>Arrived (tasks accepted)</li>'
        '<li><span class="sw seg-done"></span>Completed (tasks done)</li>'
        "</ul>"
    )
    return "".join(parts) + legend


def _svg_queue_history(snapshots: list[dict]) -> str:
    """Pure inline SVG stacked bar chart (CFD-style) of active queue depths across recorded snapshots."""
    if not snapshots:
        return (
            '<p class="empty">No snapshots recorded yet. Run <code>discipline board --record</code> '
            "periodically to track queue depth and flow improvement over time.</p>"
        )
    w, h = 540, 140
    left, right, top, bottom = 34, 14, 14, 24
    pw, ph = w - left - right, h - top - bottom
    stages = [
        ("review", "Review / Approval", "seg-review"),
        ("wait", "Wait: Input", "seg-wait"),
        ("building", "Building (WIP)", "seg-building"),
        ("queued", "Queued", "seg-queued"),
        ("proposals", "Proposals", "seg-proposals"),
    ]
    totals = [sum((s.get("counts") or {}).get(k, 0) for k, _, _ in stages) for s in snapshots]
    vmax = max(totals, default=0) or 1
    n = len(snapshots)
    slot = pw / max(1, n)
    bar_w = max(4.0, min(28.0, slot * 0.72))

    parts = [
        f'<svg class="chart" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="Active queue depth over recorded snapshots">',
        "<title>Active queue depth across recorded snapshots</title>",
        f'<line class="axis" x1="{left}" y1="{top + ph}" x2="{w - right}" y2="{top + ph}"/>',
        f'<line class="axis" x1="{left}" y1="{top}" x2="{w - right}" y2="{top}"/>',
        f'<text x="{left - 5}" y="{top + ph + 3}" text-anchor="end">0</text>',
        f'<text x="{left - 5}" y="{top + 4}" text-anchor="end">{vmax}</text>',
    ]
    every = max(1, (n + 4) // 5)
    for i, snap in enumerate(snapshots):
        cx = left + slot * i + slot / 2.0
        x = round(cx - bar_w / 2.0, 1)
        y_cursor = top + ph
        counts = snap.get("counts") or {}
        label_date = snap.get("date") or f"#{i + 1}"
        for k, lbl, cls in stages:
            val = counts.get(k, 0)
            if val <= 0:
                continue
            seg_h = (val / vmax) * ph
            y_cursor -= seg_h
            parts.append(
                f'<rect class="{cls}" x="{x}" y="{round(y_cursor, 1)}" width="{round(bar_w, 1)}" '
                f'height="{round(max(1.0, seg_h), 1)}"><title>{_esc(label_date)}: {_esc(lbl)} {val}</title></rect>'
            )
        if i % every == 0 or i == n - 1:
            parts.append(f'<text x="{round(cx, 1)}" y="{h - 7}" text-anchor="middle">{_esc(label_date)}</text>')
    parts.append("</svg>")
    legend = (
        '<ul class="legend">'
        + "".join(f'<li><span class="sw {cls}"></span>{_esc(lbl)}</li>' for _, lbl, cls in reversed(stages))
        + "</ul>"
    )
    return "".join(parts) + legend


def _render_systems(systems: dict, flow: dict, history: dict) -> str:
    ct = systems["cycleTimeMinutes"]
    lt = flow["leadTimeMinutes"]
    st_med = flow["stageMediansMinutes"]
    tp = flow["throughput"]
    qual = flow["quality"]
    vs_prev = history.get("vsPrevious")

    wip_cls = "bad" if systems["wipOverLimit"] else ""
    age_cls = "bad" if systems["ageingWip"] else ""
    eff = flow["flowEfficiencyPct"]
    eff_cls = "bad" if eff is not None and eff < 20 else ("ok" if eff is not None and eff >= 40 else "")
    fpy = qual["firstPassYieldPct"]
    fpy_cls = "warn" if fpy is not None and fpy < 75 else ("ok" if fpy is not None and fpy >= 90 else "")
    bal_cls = "bad" if tp["balance"] == "accumulating" else ("ok" if tp["balance"] == "draining" else "")

    kpis = (
        f'<li><strong class="{wip_cls}">{systems["wipCount"]} / {systems["wipLimit"]}</strong>WIP vs. cap</li>'
        f'<li><strong class="{eff_cls}">{_fmt_pct(eff)}'
        f'{_fmt_delta(vs_prev.get("flowEfficiencyPct") if vs_prev else None, "pp", lower_is_better=False)}</strong>'
        "Flow efficiency</li>"
        f'<li><strong>{_fmt_duration(ct["p50"])} / {_fmt_duration(ct["p85"])}'
        f'{_fmt_delta(vs_prev.get("cycleP85Min") if vs_prev else None, "m", lower_is_better=True)}</strong>'
        f'Build p50 / p85 ({systems["cycleTimeSampleSize"]})</li>'
        f'<li><strong>{_fmt_duration(lt["p50"])} / {_fmt_duration(lt["p85"])}</strong>'
        f'Lead p50 / p85 ({flow["leadTimeSampleSize"]})</li>'
        f'<li><strong class="{age_cls}">{len(systems["ageingWip"])}</strong>Ageing &gt; p85</li>'
        f'<li><strong class="{bal_cls}">{tp["avgArrivedPerWeek"]:g} / {tp["avgCompletedPerWeek"]:g}</strong>'
        f'Arr / Done wk ({_esc(tp["balance"])})</li>'
        f'<li><strong class="{fpy_cls}">{_fmt_pct(fpy)}</strong>First-pass yield</li>'
    )

    stage_breakdown = (
        f'<p class="trend-note">Median stage split: wait <strong>{_fmt_duration(st_med["wait"])}</strong> '
        f'&rarr; build <strong>{_fmt_duration(st_med["build"])}</strong> '
        f'&rarr; review <strong>{_fmt_duration(st_med["review"])}</strong>'
        + (
            f' &middot; Little&rsquo;s Law queue drain: <strong>~{tp["impliedDrainWeeks"]:g} wk</strong>'
            if tp["impliedDrainWeeks"] is not None
            else ""
        )
        + "</p>"
    )

    segs = []
    legend = []
    for s in systems["stageShare"]:
        if s["count"] > 0:
            segs.append(
                f'<span class="seg-{_esc(s["key"])}" style="flex-grow:{s["count"]}" '
                f'title="{_esc(s["label"])}: {s["count"]} ({s["pct"]}%)"></span>'
            )
            legend.append(
                f'<li><span class="sw seg-{_esc(s["key"])}"></span>'
                f'{_esc(s["label"])}: {s["count"]} ({s["pct"]}%)</li>'
            )
    bar_html = (
        f'<div class="bar">{"".join(segs)}</div><ul class="legend">{"".join(legend)}</ul>'
        if segs
        else '<p class="empty">No active work pooled in upstream or in-flight stages.</p>'
    )

    hubs = systems["dependencyHubs"]
    hubs_html = (
        '<ul class="hubs">'
        + "".join(
            f'<li><code>{_esc(h["id"])}</code><span>{h["dependents"]} dep{"s" if h["dependents"] != 1 else ""}</span></li>'
            for h in hubs
        )
        + "</ul>"
        if hubs
        else '<p class="empty">No task dependencies recorded.</p>'
    )

    lev = systems["leverage"]
    loop = systems["systemLoop"]
    return (
        '<section class="systems">'
        '<div class="callouts">'
        f'<p class="leverage {_esc(loop["tone"])}"><strong>System dynamic ({_esc(loop["name"])}):</strong> '
        f'{_esc(loop["explanation"])}</p>'
        f'<p class="leverage {_esc(lev["tone"])}"><strong>Next leverage point:</strong> {_esc(lev["text"])}</p>'
        "</div>"
        '<div class="systems-grid">'
        f'<div><h2>Flow Health &amp; Little&rsquo;s Law</h2><ul class="kpis">{kpis}</ul>{stage_breakdown}</div>'
        f'<div><h2>Constraint Distribution ({systems["totalActive"]} active)</h2>{bar_html}</div>'
        f'<div><h2>Dependency Hubs (fan-in)</h2>{hubs_html}</div>'
        "</div>"
        "</section>"
    )


def _render_history(flow: dict, history: dict) -> str:
    imp = flow["improvement"]
    if imp["enough"]:
        dir_cls = "ok" if imp["direction"] == "improving" else ("bad" if imp["direction"] == "degrading" else "")
        parts = [f'Trend ({imp["sampleSize"]} done, earlier vs. recent half): <strong class="{dir_cls}">{_esc(imp["direction"])}</strong>']
        if imp["cycleP50EarlierMin"] is not None and imp["cycleP50RecentMin"] is not None:
            chg = f" ({imp['cycleP50ChangePct']:+g}%)" if imp["cycleP50ChangePct"] is not None else ""
            parts.append(f'build p50 {_fmt_duration(imp["cycleP50EarlierMin"])} &rarr; {_fmt_duration(imp["cycleP50RecentMin"])}{chg}')
        if imp["leadP50EarlierMin"] is not None and imp["leadP50RecentMin"] is not None:
            chg = f" ({imp['leadP50ChangePct']:+g}%)" if imp["leadP50ChangePct"] is not None else ""
            parts.append(f'lead p50 {_fmt_duration(imp["leadP50EarlierMin"])} &rarr; {_fmt_duration(imp["leadP50RecentMin"])}{chg}')
        if imp["flowEffEarlierPct"] is not None and imp["flowEffRecentPct"] is not None:
            dpp = f" ({imp['flowEffDeltaPp']:+g}pp)" if imp["flowEffDeltaPp"] is not None else ""
            parts.append(f'flow efficiency {_fmt_pct(imp["flowEffEarlierPct"])} &rarr; {_fmt_pct(imp["flowEffRecentPct"])}{dpp}')
        imp_note = f'<p class="trend-note">{" &middot; ".join(parts)}.</p>'
    else:
        imp_note = (
            f'<p class="trend-note">Continuous improvement delta unlocks at {imp["minimum"]} completed tasks '
            f'({imp["sampleSize"]} so far).</p>'
        )

    vs_prev = history.get("vsPrevious")
    vs_base = history.get("vsBaseline")
    snap_notes: list[str] = []
    if vs_prev:
        snap_notes.append(
            f'vs. previous ({_esc(vs_prev["date"])}): active queue{_fmt_delta(vs_prev["totalActive"], "", True) or " ±0"}, '
            f'wait{_fmt_delta(vs_prev["wait"], "", True) or " ±0"}, '
            f'done{_fmt_delta(vs_prev["done"], "", False) or " ±0"}'
        )
    if vs_base:
        snap_notes.append(
            f'vs. baseline ({_esc(vs_base["date"])}): active queue{_fmt_delta(vs_base["totalActive"], "", True) or " ±0"}, '
            f'done{_fmt_delta(vs_base["done"], "", False) or " ±0"}'
        )
    snap_footer = (
        f'<p class="trend-note"><strong>{history["count"]}</strong> snapshot{"s" if history["count"] != 1 else ""} '
        f'in <code>{_esc(history["path"])}</code>'
        + (f' &middot; {" &middot; ".join(snap_notes)}' if snap_notes else "")
        + "</p>"
        if history["count"]
        else ""
    )

    return (
        '<section class="history">'
        '<div class="history-grid">'
        f'<div><h2>Throughput &amp; Improvement Over Time (derived)</h2>'
        f'{_svg_throughput(flow["throughput"]["weeks"])}{imp_note}</div>'
        f'<div><h2>Queue Depth History (<code>--record</code>)</h2>'
        f'{_svg_queue_history(history["snapshots"])}{snap_footer}</div>'
        "</div>"
        "</section>"
    )


def _render_proposal(c: dict) -> str:
    badges: list[tuple[str, str]] = [(c["status"], "warn" if c["returned"] else "")]
    if c["returned"]:
        badges.append(("returned", "warn"))
    if c["missing"]:
        badges.append((f"{len(c['missing'])} missing", "warn"))
    if c["error"]:
        badges.append(("error", "blocked"))
    sub = ""
    if c["returnedWhy"]:
        sub = f'<p class="sub">{_esc(c["returnedWhy"])}</p>'
    elif c["acceptedBy"]:
        sub = f'<p class="sub">accepted by {_esc(", ".join(c["acceptedBy"]))}</p>'
    return (
        '<article class="card">'
        f'<p class="id">{_esc(c["id"])}</p>'
        f'<p class="title">{_esc(c["title"])}</p>'
        f'{sub}'
        f'<div>{_badges(badges)}</div>'
        "</article>"
    )


def _render_task(c: dict, card_cls: str) -> str:
    badges: list[tuple[str, str]] = []
    if c["state"] == "blocked":
        badges.append(("blocked", "blocked"))
        card_cls = "blocked"
    elif c["state"] == "approval":
        badges.append(("needs approval", "warn"))
    elif c["state"] == "built":
        badges.append(("review pending", ""))
    elif c["state"] == "building":
        badges.append(("WIP", "wip"))
        if c.get("ageingOverP85"):
            badges.append(("ageing > p85", "blocked"))
            card_cls = "blocked"
        elif c["ageDays"] is not None:
            badges.append((f"{c['ageDays']}d", "warn" if c["ageDays"] >= 3 else ""))
    elif c["state"] == "done":
        badges.append(("done", "ok"))
    else:
        badges.append((c["state"], ""))
    if c["ownsCount"]:
        badges.append((f"{c['ownsCount']} path" + ("s" if c["ownsCount"] != 1 else ""), ""))
    if c["dependsOn"]:
        badges.append((f"{len(c['dependsOn'])} dep" + ("s" if len(c["dependsOn"]) != 1 else ""), ""))
    sub = ""
    if c["blockedBy"]:
        sub = f'<p class="sub">blocked by {_esc(c["blockedBy"])}</p>'
    elif c["proposal"]:
        sub = f'<p class="sub">proposal: {_esc(c["proposal"])}</p>'
    return (
        f'<article class="card {_esc(card_cls)}">'
        f'<p class="id">{_esc(c["id"])}</p>'
        f'<p class="title">{_esc(c["title"])}</p>'
        f'{sub}'
        f'<div>{_badges(badges)}</div>'
        "</article>"
    )


def _render_assumption(c: dict) -> str:
    cls = "blocking" if c["blocking"] else "wait"
    badges = [("blocking", "blocking")] if c["blocking"] else [("assumption", "warn")]
    if c["task"]:
        badges.append((f"task {c['task']}", ""))
    return (
        f'<article class="card {cls}">'
        f'<p class="id">{_esc(c["id"])}</p>'
        f'<p class="title">{_esc(c["title"])}</p>'
        f'<div>{_badges(badges)}</div>'
        "</article>"
    )


def _column(heading: str, cards: list[str], total: int, limit: int | None = None) -> str:
    shown = cards[:limit] if limit is not None else cards
    body = "".join(shown) if shown else '<p class="empty">None.</p>'
    more = ""
    if limit is not None and total > limit:
        more = f'<p class="more">{total - limit} older not shown.</p>'
    return (
        '<section class="col">'
        f'<h2><span>{_esc(heading)}</span><span class="count">{total}</span></h2>'
        f'{body}{more}'
        "</section>"
    )


def render(data: dict) -> str:
    """Renders the board snapshot, systems-thinking panel, and flow history as one self-contained HTML page."""
    cols = data["columns"]
    counts = data["counts"]
    blocking_cls = ' class="flag"' if counts["blocking"] else ""
    blocking_note = f' ({counts["blocking"]} blocking)' if counts["blocking"] else ""
    summary = (
        f'<li><strong>{counts["proposals"]}</strong> proposals</li>'
        f'<li><strong>{counts["queued"]}</strong> queued</li>'
        f'<li><strong>{counts["building"]}</strong> WIP</li>'
        f'<li{blocking_cls}><strong>{counts["wait"]}</strong> waiting on input{blocking_note}</li>'
        f'<li><strong>{counts["review"]}</strong> review / approval</li>'
        f'<li><strong>{counts["done"]}</strong> done</li>'
    )

    sections = [
        _column("Proposals", [_render_proposal(c) for c in cols["proposals"]], counts["proposals"]),
        _column("Queued", [_render_task(c, "") for c in cols["queued"]], counts["queued"]),
        _column("Building (WIP)", [_render_task(c, "wip") for c in cols["building"]], counts["building"]),
        _column("Wait: Input", [_render_assumption(c) for c in cols["wait"]], counts["wait"]),
        _column("Review / Approval", [_render_task(c, "review") for c in cols["review"]], counts["review"]),
        _column("Done", [_render_task(c, "done") for c in cols["done"]], counts["done"], limit=DONE_SHOWN),
    ]

    systems_html = (
        _render_systems(data["systems"], data["flow"], data["history"])
        if "systems" in data and "flow" in data
        else ""
    )
    history_html = (
        _render_history(data["flow"], data["history"])
        if "flow" in data and "history" in data
        else ""
    )

    return "\n".join([
        "<!doctype html>",
        '<html lang="en">',
        "<head>",
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        "<title>discipline board</title>",
        f"<style>\n{CSS}\n</style>",
        "</head>",
        "<body>",
        "<header>",
        "<h1>discipline board</h1>",
        f'<p class="meta">Generated {_esc(data["generatedAt"])} by <code>discipline board</code> '
        "from <code>docs/proposals/</code>, <code>docs/tasks/</code>, <code>docs/assumptions/</code>, "
        "git, and the review logs. No scripts, nothing fetched.</p>",
        f'<ul class="summary">{summary}</ul>',
        "</header>",
        systems_html,
        history_html,
        f'<main class="board">{"".join(sections)}</main>',
        "</body>",
        "</html>",
    ]) + "\n"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        prog="discipline board",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument("--out", help="where to write the HTML file (default .claude/board.html in the repository)")
    p.add_argument(
        "--wip-limit",
        type=int,
        default=DEFAULT_WIP_LIMIT,
        help=f"maximum healthy Building (WIP) tasks before warning (default {DEFAULT_WIP_LIMIT})",
    )
    p.add_argument(
        "--record",
        action="store_true",
        help="append this snapshot to the flow history log (default .claude/review/flow.jsonl)",
    )
    p.add_argument(
        "--history",
        help="path to the flow history JSONL file (default .claude/review/flow.jsonl)",
    )
    p.add_argument("--json", action="store_true", help="print the board snapshot as JSON instead of writing HTML")
    a = p.parse_args(argv)

    if a.wip_limit < 1:
        print("discipline board: --wip-limit must be at least 1", file=sys.stderr)
        return 2

    hist_path = Path(a.history) if a.history else default_history_path()
    data = snapshot(wip_limit=a.wip_limit, history_path=hist_path)

    if a.record:
        try:
            entry = record_snapshot(data, hist_path)
            entries = read_history(hist_path)
            data["history"] = _summarize_history(entries, entry, data["history"]["path"])
        except OSError as e:
            print(f"discipline board: can't write history {hist_path}: {e}", file=sys.stderr)
            return 1

    if a.json:
        print(json.dumps(data, indent=2))
        return 0

    out = Path(a.out) if a.out else review.ROOT / ".claude" / "board.html"
    text = render(data)
    try:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8")
    except OSError as e:
        print(f"discipline board: can't write {out}: {e}", file=sys.stderr)
        return 1
    print(out)
    return 0
