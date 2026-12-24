"""Live Kanban flow board with systems-thinking signals: `discipline board`.

    discipline board [--out PATH] [--wip-limit N] [--json]

Complement to `discipline report`: where `report` shows historical retro signals over weeks,
`board` shows where every proposal, task, and open assumption sits right now across six columns
(Proposals, Queued, Building (WIP), Wait: Input, Review / Approval, Done), paired with
deterministic flow-health signals:

- Cycle time p50 / p85 / max from completed tasks' `started` -> `built` timestamps
- Ageing WIP vs. p85 and WIP cap alerts (`--wip-limit`, default 3)
- Theory-of-Constraints bottleneck share bar and single next leverage point
- Top dependency hubs (tasks the most other tasks depend on)

No JavaScript, no external URL, nothing fetched: pure HTML and CSS readable offline, legible in
light and dark (`prefers-color-scheme`), printable, and safe to attach to a pull request.

The default output is `.claude/board.html` in the repository; `--out` writes it elsewhere.
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import math
import sys
from pathlib import Path

from . import assumptions, proposals, review, tasks

DONE_SHOWN = 20
DEFAULT_WIP_LIMIT = 3
HIGH_WAIT_THRESHOLD = 5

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
  .card, .systems { break-inside: avoid; }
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
.systems { background: var(--surface); border: 1px solid var(--line); border-radius: 6px;
  padding: .8rem 1rem; margin-bottom: 1rem; }
.systems-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
  gap: .85rem 1.25rem; align-items: start; }
.systems h2 { font-size: .8rem; text-transform: uppercase; letter-spacing: .04em;
  color: var(--muted); margin: 0 0 .35rem; }
.leverage { margin: 0 0 .7rem; padding: .5rem .7rem; background: var(--bg);
  border: 1px solid var(--line); border-left: 3px solid var(--accent); border-radius: 4px;
  font-size: 13px; }
.leverage.warn { border-left-color: var(--warn); }
.leverage.bad { border-left-color: var(--bad); }
.leverage.ok { border-left-color: var(--ok); }
.kpis { display: flex; flex-wrap: wrap; gap: .5rem 1rem; margin: 0; padding: 0; list-style: none; }
.kpis li { font-size: 12px; color: var(--muted); }
.kpis strong { display: block; font-size: 1rem; color: var(--fg); font-variant-numeric: tabular-nums; }
.kpis strong.bad { color: var(--bad); }
.kpis strong.warn { color: var(--warn); }
.bar { display: flex; height: 12px; border-radius: 4px; overflow: hidden; border: 1px solid var(--line);
  background: var(--bg); margin: .25rem 0 .4rem; }
.seg-proposals { background: var(--prop); }
.seg-queued { background: var(--muted); }
.seg-building { background: var(--wip); }
.seg-wait { background: var(--warn); }
.seg-review { background: var(--accent); }
.legend { display: flex; flex-wrap: wrap; gap: .25rem .75rem; list-style: none; margin: 0; padding: 0;
  font-size: 11px; color: var(--muted); }
.sw { display: inline-block; width: .7em; height: .7em; border-radius: 2px; margin-right: .25rem;
  vertical-align: -1px; }
.hubs { list-style: none; margin: 0; padding: 0; font-size: 12px; }
.hubs li { display: flex; justify-content: space-between; gap: .5rem; padding: .1rem 0;
  border-bottom: 1px dashed var(--line); }
.hubs li:last-child { border-bottom: none; }
.hubs code { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 11px; }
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


def _percentile(values: list[float], pct: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    rank = max(1, math.ceil(pct * len(ordered)))
    return round(ordered[min(rank, len(ordered)) - 1], 1)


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


def snapshot(
    found_proposals: list[proposals.Proposal] | None = None,
    found_tasks: list[tasks.Task] | None = None,
    rows: list[dict] | None = None,
    found_assumptions: list[assumptions.Item] | None = None,
    now: dt.datetime | None = None,
    wip_limit: int = DEFAULT_WIP_LIMIT,
) -> dict:
    """Builds the Kanban column snapshot and systems-thinking signals from repository records."""
    now = now or dt.datetime.now(dt.timezone.utc)
    if found_proposals is None:
        found_proposals = proposals.all_proposals()
    if found_tasks is None:
        found_tasks = tasks.all_tasks()
    if rows is None:
        rows = tasks.ledger_rows()
    if found_assumptions is None:
        found_assumptions = assumptions.all_items()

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

    for t in found_tasks:
        st = tasks.state(t, rows)
        if st == "dropped":
            continue
        anchor = t.started if st == "building" else t.built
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
            "ageDays": _age_days(anchor, now),
            "ageMinutes": _age_minutes(anchor, now),
            "ageingOverP85": False,
            "error": t.error,
        }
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

    return {
        "generatedAt": now.replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "counts": {k: len(v) for k, v in cols.items()} | {"blocking": blocking_count},
        "systems": systems,
        "columns": cols,
    }


def _badges(items: list[tuple[str, str]]) -> str:
    return "".join(
        f'<span class="badge {_esc(cls)}">{_esc(label)}</span>' if cls else f'<span class="badge">{_esc(label)}</span>'
        for label, cls in items
    )


def _render_systems(systems: dict) -> str:
    ct = systems["cycleTimeMinutes"]
    wip_cls = "bad" if systems["wipOverLimit"] else ""
    age_cls = "bad" if systems["ageingWip"] else ""
    kpis = (
        f'<li><strong class="{wip_cls}">{systems["wipCount"]} / {systems["wipLimit"]}</strong>WIP vs. cap</li>'
        f'<li><strong>{_fmt_duration(ct["p50"])}</strong>Cycle p50</li>'
        f'<li><strong>{_fmt_duration(ct["p85"])}</strong>Cycle p85</li>'
        f'<li><strong>{_fmt_duration(ct["max"])}</strong>Cycle max ({systems["cycleTimeSampleSize"]})</li>'
        f'<li><strong class="{age_cls}">{len(systems["ageingWip"])}</strong>Ageing &gt; p85</li>'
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
    return (
        '<section class="systems">'
        f'<p class="leverage {_esc(lev["tone"])}"><strong>Next leverage point:</strong> {_esc(lev["text"])}</p>'
        '<div class="systems-grid">'
        f'<div><h2>Flow Health</h2><ul class="kpis">{kpis}</ul></div>'
        f'<div><h2>Constraint Distribution ({systems["totalActive"]} active)</h2>{bar_html}</div>'
        f'<div><h2>Dependency Hubs (fan-in)</h2>{hubs_html}</div>'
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
    """Renders the board snapshot and systems-thinking panel as one self-contained HTML page."""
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

    systems_html = _render_systems(data["systems"]) if "systems" in data else ""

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
        "and the review ledger. No scripts, nothing fetched.</p>",
        f'<ul class="summary">{summary}</ul>',
        "</header>",
        systems_html,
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
    p.add_argument("--json", action="store_true", help="print the board snapshot as JSON instead of writing HTML")
    a = p.parse_args(argv)

    if a.wip_limit < 1:
        print("discipline board: --wip-limit must be at least 1", file=sys.stderr)
        return 2

    data = snapshot(wip_limit=a.wip_limit)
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
