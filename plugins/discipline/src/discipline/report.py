"""The method's signals as one self-contained HTML file: `discipline report`.

    discipline report [--since YYYY-MM-DD] [--out PATH]

The same data as `discipline retro --json` (`signals.retro`), drawn with CSS and inline SVG written by
the standard library: bar and line charts over weeks, the findings funnel, a units x lenses coverage
grid (docs/proposals/feedback-loop.md §3), the full gate's time as a trend and first-time quality by
batch size (docs/proposals/gate-speed.md §3.1), the share of commits verified by their `Verified:`
line (§3.8), and, beside the cost, the time and cost per agent step by role
(docs/proposals/harness-independence.md §3.9), and the defects that escaped review (§3.12); after the
signals, the runs of `discipline run` with their scope, duration, cost and outcome
(docs/proposals/dag-runner.md §3.8, `runstatus.report_rows`). No
JavaScript, no external URL, nothing fetched: the file reads offline and can be attached to a pull
request. Each section has a title, its charts, one line on what it is computed from and one on the
action it points at, and says so when there is no data.
Printable, legible in light and dark (prefers-color-scheme), and every chart has an SVG title with the
values written next to the bars or in a table of the weeks.

The default output is `.claude/report.html` in the repository; `--out` writes it elsewhere.
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import sys
from pathlib import Path

from . import eta, review, runs, runstatus, signals

WEEKS_SHOWN = 26  # the trend charts show the latest half year of weeks
ROWS_SHOWN = 20   # bar charts show at most this many rows, and say so when they leave rows out
WIDTH = 640

CSS = """
:root { color-scheme: light dark; --bg: #ffffff; --fg: #1d2330; --muted: #5b6474; --line: #d5dae3;
  --c0: #2f7d4f; --c1: #c8642b; --c2: #7a8494; --c3: #3a6fb0; --c4: #8a4fa8; --c5: #b08a1e;
  --ok: #2f7d4f; --baseline: #6f8fb3; --stale: #d19a22; --never: #c0392b; --na: transparent; }
@media (prefers-color-scheme: dark) {
  :root { --bg: #15181e; --fg: #e4e7ec; --muted: #9aa3b2; --line: #39404c;
    --c0: #5cc28a; --c1: #f0915a; --c2: #a3acba; --c3: #6fa3e6; --c4: #c38be0; --c5: #e0bd4f;
    --ok: #5cc28a; --baseline: #7f9fc6; --stale: #e8b54a; --never: #ec6b5d; }
}
@media print {
  :root { --bg: #ffffff; --fg: #000000; --muted: #444444; --line: #bbbbbb; }
  section { break-inside: avoid; } nav { display: none; }
}
body { background: var(--bg); color: var(--fg); font: 15px/1.45 system-ui, sans-serif; margin: 0 auto;
  max-width: 760px; padding: 1.5rem; }
h1 { font-size: 1.6rem; margin-bottom: .2rem; } h2 { font-size: 1.2rem; margin: 0 0 .4rem; }
h3 { font-size: 1rem; margin: 1rem 0 .3rem; }
section { border-top: 1px solid var(--line); padding: 1rem 0; }
p { margin: .3rem 0; } .from, .action, .meta { color: var(--muted); }
.empty { font-style: italic; } .little { color: var(--stale); }
nav ul { columns: 2; padding-left: 1.2rem; } a { color: var(--c3); }
svg { display: block; max-width: 100%; height: auto; margin: .4rem 0; }
svg text { fill: var(--fg); font: 12px system-ui, sans-serif; } svg .axis { stroke: var(--line); }
.legend { list-style: none; padding: 0; margin: .2rem 0; display: flex; flex-wrap: wrap; gap: .3rem 1rem; }
.sw { display: inline-block; width: .8em; height: .8em; margin-right: .3em; vertical-align: -.05em; }
table { border-collapse: collapse; margin: .4rem 0; font-size: 13px; }
th, td { border: 1px solid var(--line); padding: .15rem .45rem; text-align: right; }
th:first-child, td:first-child { text-align: left; }
.s0 { fill: var(--c0); background: var(--c0); } .s1 { fill: var(--c1); background: var(--c1); }
.s2 { fill: var(--c2); background: var(--c2); } .s3 { fill: var(--c3); background: var(--c3); }
.s4 { fill: var(--c4); background: var(--c4); } .s5 { fill: var(--c5); background: var(--c5); }
.l0 { stroke: var(--c0); } .l1 { stroke: var(--c1); } .l2 { stroke: var(--c2); } .l3 { stroke: var(--c3); }
.l4 { stroke: var(--c4); } .l5 { stroke: var(--c5); }
polyline { fill: none; stroke-width: 2; }
.ok { fill: var(--ok); background: var(--ok); } .baseline { fill: var(--baseline); background: var(--baseline); }
.stale { fill: var(--stale); background: var(--stale); } .never { fill: var(--never); background: var(--never); }
.na { fill: var(--na); stroke: var(--line); }
svg text.on { fill: #ffffff; }
""".strip()


def _fmt(value) -> str:
    return "–" if value is None else str(value)


def esc(value) -> str:
    """Text and attribute values, escaped (quotes too: they go into attributes); None as a dash."""
    return html.escape(_fmt(value), quote=True)


def num(value) -> str:
    """A number for display: whole numbers without a decimal point."""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return _fmt(value)


def _day(ms) -> str:
    return dt.datetime.fromtimestamp(ms / 1000, dt.timezone.utc).date().isoformat() if ms else "–"


class Ids:
    """Element ids that are unique in one report and the same on every run (the golden test)."""

    def __init__(self) -> None:
        self.n = 0

    def __call__(self, stem: str) -> str:
        self.n += 1
        return f"{stem}-{self.n}"


# ---------------------------------------------------------------- charts

def legend(names: list[str], classes: list[str] | None = None) -> str:
    classes = classes or [f"s{i % 6}" for i in range(len(names))]
    items = "".join(f'<li><span class="sw {c}"></span>{esc(n)}</li>' for n, c in zip(names, classes))
    return f'<ul class="legend">{items}</ul>'


def bars(ids: Ids, title: str, rows: list[tuple[str, list[float]]], series: list[str],
         classes: list[str] | None = None, scale: float | None = None, latest: bool = False) -> str:
    """Horizontal bars, one per row, stacked by series; each segment's value written in it when it fits,
    the row's total next to the bar. `rows`: (label, a value per series); `classes`: a CSS class per
    series (the palette s0..s5 by default); `scale`: the value a full bar stands for (the largest row
    total by default; 1.0 for shares, so a bar's length is its share of 100%). Past ROWS_SHOWN rows only
    the first are drawn (the last ones with `latest`), and a note under the chart says how many of how
    many."""
    count = len(rows)
    rows = rows[-ROWS_SHOWN:] if latest else rows[:ROWS_SHOWN]
    classes = classes or [f"s{i % 6}" for i in range(len(series))]
    if not rows:
        return ""
    label_w, gap, row_h = 170, 8, 22
    area = WIDTH - label_w - gap - 60
    top = scale or max((sum(v or 0 for v in vals) for _, vals in rows), default=0) or 1
    height = row_h * len(rows) + 4
    tid = ids("t")
    out = [f'<svg viewBox="0 0 {WIDTH} {height}" width="{WIDTH}" height="{height}" role="img" aria-labelledby="{tid}">',
           f'<title id="{tid}">{esc(title)}</title>']
    for i, (label, vals) in enumerate(rows):
        y = 2 + i * row_h
        short = label if len(label) <= 26 else label[:25] + "…"
        out.append(f'<text x="{label_w}" y="{y + 15}" text-anchor="end">{esc(short)}<title>{esc(label)}</title></text>')
        x = label_w + gap
        total = 0.0
        for s, v in enumerate(vals):
            v = v or 0
            total += v
            if v <= 0:
                continue
            w = round(min(v, top) / top * area, 1)
            name = series[s] if s < len(series) else ""
            out.append(f'<rect class="{classes[s] if s < len(classes) else f"s{s % 6}"}" x="{round(x, 1)}" y="{y + 3}" width="{w}" height="{row_h - 6}">'
                       f'<title>{esc(label)}: {esc(name)} {num(v)}</title></rect>')
            if len(vals) > 1 and w >= 18:
                out.append(f'<text class="on" x="{round(x + w / 2, 1)}" y="{y + 15}" text-anchor="middle">{num(v)}</text>')
            x += w
        out.append(f'<text x="{round(x + 6, 1)}" y="{y + 15}">{num(round(total, 1))}</text>')
    out.append("</svg>")
    note = (f'<p class="meta">Showing the {"latest" if latest else "first"} {num(len(rows))} of {num(count)} rows.</p>'
            if count > len(rows) else "")
    return "".join(out) + (legend(series, classes) if len(series) > 1 else "") + note


def lines(ids: Ids, title: str, weeks: list[dict], keys: list[str], names: list[str]) -> str:
    """A line per key over the weeks (the latest WEEKS_SHOWN), each point titled with its value, and a
    table of the values under it."""
    weeks = weeks[-WEEKS_SHOWN:]
    if not weeks:
        return ""
    left, right, top_pad, bottom = 44, 16, 10, 28
    height = 170
    plot_w, plot_h = WIDTH - left - right, height - top_pad - bottom
    top = max((w.get(k) or 0 for w in weeks for k in keys), default=0) or 1
    step = plot_w / (len(weeks) - 1) if len(weeks) > 1 else 0

    def xy(i: int, v: float) -> tuple[float, float]:
        x = left + (i * step if len(weeks) > 1 else plot_w / 2)
        return round(x, 1), round(top_pad + plot_h - (v or 0) / top * plot_h, 1)

    tid = ids("t")
    out = [f'<svg viewBox="0 0 {WIDTH} {height}" width="{WIDTH}" height="{height}" role="img" aria-labelledby="{tid}">',
           f'<title id="{tid}">{esc(title)}</title>',
           f'<line class="axis" x1="{left}" y1="{top_pad + plot_h}" x2="{WIDTH - right}" y2="{top_pad + plot_h}"/>',
           f'<line class="axis" x1="{left}" y1="{top_pad}" x2="{WIDTH - right}" y2="{top_pad}"/>',
           f'<text x="{left - 6}" y="{top_pad + plot_h + 4}" text-anchor="end">0</text>',
           f'<text x="{left - 6}" y="{top_pad + 4}" text-anchor="end">{num(top)}</text>']
    every = max(1, (len(weeks) + 5) // 6)
    for i, w in enumerate(weeks):
        if i % every == 0 or i == len(weeks) - 1:
            x, _ = xy(i, 0)
            out.append(f'<text x="{x}" y="{height - 8}" text-anchor="middle">{esc(w["week"])}</text>')
    for s, (k, name) in enumerate(zip(keys, names)):
        # A week without a value (None: the gate's median of a week with no passing run) is no point at
        # all, and the line breaks there: drawn at 0 it would read as a week that cost nothing.
        pts = [xy(i, w[k]) if w.get(k) is not None else None for i, w in enumerate(weeks)]
        runs: list[list[tuple[float, float]]] = [[]]
        for p in pts:
            if p is None:
                runs.append([])
            else:
                runs[-1].append(p)
        for seg in runs:
            if len(seg) > 1:
                out.append(f'<polyline class="l{s % 6}" points="{" ".join(f"{x},{y}" for x, y in seg)}"/>')
        for p, w in zip(pts, weeks):
            if p is not None:
                out.append(f'<circle class="s{s % 6}" cx="{p[0]}" cy="{p[1]}" r="3"><title>{esc(w["week"])}: '
                           f'{esc(name)} {num(w.get(k))}</title></circle>')
    out.append("</svg>")
    head = "".join(f"<th>{esc(n)}</th>" for n in names)
    body = "".join(f"<tr><td>{esc(w['week'])}</td>" + "".join(f"<td>{num(w.get(k))}</td>" for k in keys) + "</tr>"
                   for w in weeks)
    table = f'<table><caption class="meta">{esc(title)}: the values</caption><tr><th>Week</th>{head}</tr>{body}</table>'
    return "".join(out) + legend(names) + table


STATES = ("ok", "baseline", "stale", "never")
SHORT = {"ok": "ok", "baseline": "base", "stale": "stale", "never": "never"}


def grid(ids: Ids, pairs: list[dict], now: int) -> str:
    """Units as rows, lenses as columns: each cell the pair's state, its age in days in its title and
    written in it; a lens that doesn't apply to a unit is an empty outlined cell."""
    if not pairs:
        return ""
    units = list(dict.fromkeys(p["unit"] for p in pairs))
    lens_names = list(dict.fromkeys(p["lens"] for p in pairs))
    at = {(p["unit"], p["lens"]): p for p in pairs}
    label_w, head_h, cell_w, cell_h = 150, 90, 64, 22
    width = label_w + cell_w * len(lens_names) + 70  # room for the last lens name, slanted
    height = head_h + cell_h * len(units) + 4
    tid = ids("t")
    out = [f'<svg viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img" aria-labelledby="{tid}">',
           f'<title id="{tid}">Review coverage: units by lenses</title>']
    for j, lens in enumerate(lens_names):
        x = label_w + j * cell_w + cell_w / 2
        out.append(f'<text transform="translate({round(x + 4, 1)},{head_h - 6}) rotate(-50)">{esc(lens)}</text>')
    for i, unit in enumerate(units):
        y = head_h + i * cell_h
        out.append(f'<text x="{label_w - 6}" y="{y + 15}" text-anchor="end">{esc(unit)}</text>')
        for j, lens in enumerate(lens_names):
            x = label_w + j * cell_w
            p = at.get((unit, lens))
            if not p:
                out.append(f'<rect class="na" x="{x + 1}" y="{y + 1}" width="{cell_w - 2}" height="{cell_h - 2}">'
                           f'<title>{esc(unit)} × {esc(lens)}: does not apply</title></rect>')
                continue
            state = p["state"] if p["state"] in STATES else "never"
            age = signals.days(now - p["last"]) if p.get("last") else None
            when = (f", reviewed {num(age)} day{'' if age == 1 else 's'} ago" if age is not None
                    else ", never reviewed")
            out.append(f'<rect class="{state}" x="{x + 1}" y="{y + 1}" width="{cell_w - 2}" height="{cell_h - 2}">'
                       f'<title>{esc(unit)} × {esc(lens)}: {state}{when}</title></rect>')
            text = SHORT[state] if age is None else f"{SHORT[state]} {num(age)}d"
            out.append(f'<text class="on" x="{x + cell_w / 2}" y="{y + 15}" text-anchor="middle">{esc(text)}</text>')
    out.append("</svg>")
    return "".join(out) + legend(list(STATES), list(STATES)) + \
        '<p class="meta">Each cell: the pair\'s state and the days since it was last reviewed.</p>'


def _p(text: str, cls: str = "") -> str:
    return f'<p class="{cls}">{text}</p>' if cls else f"<p>{text}</p>"


def _list(values: list) -> str:
    return esc(", ".join(str(v) for v in values)) if values else "none"


# ---------------------------------------------------------------- sections

def steps_part(sig: dict | None, ids: Ids) -> list[str]:
    """The cost signal's per-step part (`signals.steps_signal`), drawn beside it: time per role (median and
    90th percentile), failures, and tokens and cost where the runtime reported them."""
    if not sig:
        return []
    out = [f"<h3>{esc(sig['title'])}</h3>"]
    if sig["status"] == "none":
        return out + [_p(f"No data: {esc(sig['note'])}.", "empty")]
    if sig["status"] == "little":
        out.append(_p(f"Too little data to read a trend ({num(sig['n'])} of at least {num(sig['minimum'])}); "
                      "ratios are left out.", "little"))
    rows = sig["roles"]
    out.append(_p(f"Steps: {num(sig['n'])}, {num(sig['failed'])} failed (no result). The runtime reported no tokens for "
                  f"{num(sig['noTokens'])} and no cost for {num(sig['noCost'])} of them"
                  + (": their cost is unknown, never estimated." if sig["noCost"] else ".")
                  + (f" {esc(note)}" if (note := signals.steps_time_note(sig)) else "")))
    timed = [(r["role"], [r["medianSeconds"], round((r["p90Seconds"] or 0) - r["medianSeconds"], 1)]) for r in rows
             if r["medianSeconds"] is not None]
    if timed:
        out.append(bars(ids, "Seconds per step by role: median, and up to the 90th percentile", timed,
                        ["median", "to the 90th percentile"]))
    head = "".join(f"<th>{esc(h)}</th>" for h in ("Role", "Steps", "Seconds", "Median s", "90th percentile s", "Failed",
                                                   "Tokens", "No tokens", "Cost", "No cost"))
    cells = "".join(f"<tr><td>{esc(r['role'])}</td><td>{num(r['steps'])}</td><td>{num(r['seconds'])}</td>"
                    f"<td>{num(r['medianSeconds'])}</td><td>{num(r['p90Seconds'])}</td><td>{num(r['failed'])}</td>"
                    f"<td>{num(r['tokens'])}</td><td>{num(r['noTokens'])}</td><td>{num(r['cost'])}</td>"
                    f"<td>{num(r['noCost'])}</td></tr>" for r in rows)
    return out + [f'<table><caption class="meta">Agent steps per role</caption><tr>{head}</tr>{cells}</table>',
                  _p(f"Computed from: {esc(sig['from'])}. Points at: {esc(sig['action'])}.", "from")]

def body(name: str, sig: dict, ids: Ids, pairs: list[dict] | None, now: int) -> list[str]:
    """The charts and figures of one signal with data."""
    if name == "findings":
        series = list(signals.FUNNEL)
        out = ["<h3>The funnel per lens: how each raised finding ended</h3>",
               bars(ids, "Findings per lens, by outcome",
                    [(r["lens"], [r[c] for c in series]) for r in sig["lenses"] if r["raised"]], series)]
        if not any(r["raised"] for r in sig["lenses"]):
            out.append(_p("No lens raised a finding in this period."))
        out.append(_p(f"Reviewed but raised nothing: {_list(sig['silent'])}."))
        shares = [(r["lens"], [r["refutedShare"]]) for r in sig["lenses"] if r["refutedShare"] is not None]
        if shares:
            out += ["<h3>Share of raised findings refuted, per lens</h3>",
                    bars(ids, "Refuted share per lens", shares, ["refuted share"], scale=1.0)]
        return out + ["<h3>Over weeks</h3>", lines(ids, "Findings per week", sig["weeks"],
                                                     ["raised", "fixed", "refuted", "rejected"],
                                                     ["raised", "fixed", "refuted", "rejected"])]
    if name == "kinds":
        out = [_p(f"Repeated: {_list(sig['repeated'])}. Findings without a kind: {num(sig['unknown'])}.")]
        if sig["kinds"]:
            out += ["<h3>Findings per kind</h3>", bars(ids, "Findings per kind, fixed and not",
                                                        [(r["kind"], [r["fixed"], r["count"] - r["fixed"]]) for r in sig["kinds"]],
                                                        ["fixed", "not fixed"])]
        return out + ["<h3>Over weeks</h3>", lines(ids, "Findings with and without a kind per week", sig["weeks"],
                                                     ["known", "unknown"], ["with a kind", "without"])]
    if name == "assumptions":
        a, o = sig["answerDays"], sig["openDays"]
        out = [_p(f"Days to answer: median {num(a['median'])}, longest {num(a['max'])} ({num(a['n'])} known). "
                  f"Open questions have waited: median {num(o['median'])}, longest {num(o['max'])} days "
                  f"({num(o['n'])} known).")]
        if sig["areas"]:
            out += ["<h3>Per area</h3>", bars(ids, "Assumptions per area: confirmed, changed, open",
                                               [(r["area"], [r["confirmed"], r["changed"], r["open"]]) for r in sig["areas"]],
                                               ["confirmed", "changed", "open"])]
        return out + ["<h3>Over weeks</h3>", lines(ids, "Assumptions answered per week", sig["weeks"],
                                                     ["confirmed", "changed"], ["confirmed", "changed"])]
    if name == "tasks":
        return [_p(f"Build runs: {num(sig['runs'])}; tasks started: {num(sig['started'])}; built now: "
                   f"{num(sig['built'])}; repairs: {num(sig['repairs'])} (per task started: {num(sig['repairRate'])})."),
                _p(f"Started by a run and still not built: {_list(sig['failing'])}."),
                "<h3>Over weeks</h3>", lines(ids, "Tasks started and repairs per week", sig["weeks"],
                                             ["started", "repairs"], ["tasks started", "repairs"])]
    if name == "flakes":
        out = [_p(f"Review runs: {num(sig['reviewRuns'])}; build runs: {num(sig['buildRuns'])}.")]
        if sig["lenses"]:
            out += ["<h3>Verifiers without a verdict, per lens</h3>",
                    bars(ids, "Verifier flakes per lens", [(r["lens"], [r["flakes"]]) for r in sig["lenses"]], ["flakes"])]
        if sig["steps"]:
            out += ["<h3>Build steps that returned nothing</h3>",
                    bars(ids, "Build step flakes per step", [(r["step"], [r["flakes"]]) for r in sig["steps"]], ["flakes"])]
        if not sig["lenses"] and not sig["steps"]:
            out.append(_p("No flakes."))
        return out + ["<h3>Over weeks</h3>", lines(ids, "Flakes per week", sig["weeks"], ["flakes"], ["flakes"])]
    if name == "rework":
        out = [_p(f"Window: {num(sig['days'])} days after a task's commit. Task commits: {num(sig['taskCommits'])}; "
                  f"their lines changed by commits without a Task: trailer: {num(sig['lines'])}.")]
        if sig["tasks"]:
            out += ["<h3>Lines reworked per task</h3>",
                    bars(ids, "Lines reworked per task", [(r["task"], [r["lines"]]) for r in sig["tasks"]], ["lines"])]
        return out + ["<h3>Over weeks</h3>", lines(ids, "Lines reworked per week", sig["weeks"], ["lines"], ["lines"])]
    if name == "flow":
        m = sig["medianDays"]
        rows = sig["tasks"]
        return [_p(f"Median days: accepted to started {num(m['wait'])}, started to built {num(m['build'])}, "
                   f"built to reviewed {num(m['review'])}."),
                "<h3>Days per task, from accepted to reviewed</h3>",
                bars(ids, "Days per task: waiting, building, waiting for review",
                     [(r["id"], [r["waitDays"], r["buildDays"], r["reviewDays"]]) for r in rows],
                     ["waiting", "building", "in review"], latest=True),
                _p("Not yet built or reviewed: " + _list([r["id"] for r in rows if not r["reviewed"]]) + ".")]
    if name == "coverage":
        st = sig["states"]
        out = [_p(f"Pairs (unit × lens): {num(sig['pairs'])}: {num(st['ok'])} ok, {num(st['baseline'])} baseline, "
                  f"{num(st['stale'])} stale, {num(st['never'])} never reviewed. Oldest review: "
                  f"{num(sig['oldestDays'])} days."),
               bars(ids, "Pairs by state", [("pairs", [st[s] for s in STATES])], list(STATES), list(STATES))]
        if pairs:
            out += ["<h3>Units by lenses</h3>", grid(ids, pairs, now)]
        return out
    if name == "cost":
        r, b = sig["review"], sig["build"]
        return [_p(f"Review: {num(r['runs'])} runs, {num(r['agents'])} agents, {num(r['minutes'])} minutes, "
                   f"{num(r['fixed'])} findings fixed; per run {num(r['agentsPerRun'])} agents and "
                   f"{num(r['minutesPerRun'])} minutes; per fixed finding {num(r['agentsPerFixed'])} agents and "
                   f"{num(r['minutesPerFixed'])} minutes."),
                _p(f"Build: {num(b['runs'])} runs, {num(b['agents'])} agents, {num(b['minutes'])} minutes, "
                   f"{num(b['built'])} tasks built; per built task {num(b['agentsPerTask'])} agents and "
                   f"{num(b['minutesPerTask'])} minutes."),
                "<h3>Minutes per week</h3>", lines(ids, "Loop minutes per week", sig["weeks"],
                                                   ["reviewMinutes", "buildMinutes"], ["review minutes", "build minutes"]),
                "<h3>Agents and results per week</h3>",
                lines(ids, "Agents, findings fixed and tasks built per week", sig["weeks"],
                      ["reviewAgents", "buildAgents", "fixed", "built"],
                      ["review agents", "build agents", "findings fixed", "tasks built"])] + steps_part(sig.get("steps"), ids)
    if name == "gates":
        a = sig["affected"]
        out = [_p(f"Full gate runs: {num(sig['runs'])}, {num(sig['passed'])} passed, {num(sig['failed'])} failed. Median "
                  f"of the passing runs: {num(sig['median'])} s; earlier half {num(sig['firstMedian'])} s, later half "
                  f"{num(sig['lastMedian'])} s (x{num(sig['change'])})."
                  + (f" Affected-only runs passing: {num(a['n'])}, median {num(a['median'])} s." if a["n"] else "")),
               _p(f"Act: {esc(sig['advice'])}." if sig["growing"] else "Not growing: nothing to act on.")]
        return out + ["<h3>The full gate's time over weeks</h3>",
                      lines(ids, "Median seconds of the passing full gate per week", sig["weeks"], ["median"],
                            ["median seconds"]),
                      lines(ids, "Passing full gate runs per week", sig["weeks"], ["runs"], ["passing runs"])]
    if name == "quality":
        rows = sig["sizes"]
        label = lambda s: f"{s} task{'' if s == 1 else 's'} per batch"  # noqa: E731
        b = sig["batch"]
        verdict = {"smaller": "Act: propose a smaller batch", "larger": "Act: a larger batch may be proposed",
                   None: "No change to the batch size"}.get(b["propose"], "No change to the batch size")
        out = [_p(f"Tasks per batch now: {num(b['current'])}. {verdict}: {esc(b['why'])}.")]
        shares = [(label(r["size"]), [r["firstTimeShare"]]) for r in rows if r["firstTimeShare"] is not None]
        batch_shares = [(label(r["size"]), [r["batchFirstTimeShare"]]) for r in rows if r["batchFirstTimeShare"] is not None]
        per_task = [(label(r["size"]), [r["findingsPerTask"], r["reworkPerTask"]]) for r in rows
                    if r["findingsPerTask"] is not None]
        if shares:
            out += ["<h3>Share of tasks verified first time, by batch size</h3>",
                    bars(ids, "Tasks verified first time, by batch size", shares, ["share"], scale=1.0)]
        if batch_shares:
            out += ["<h3>Share of batch gates passing first time, by batch size</h3>",
                    bars(ids, "Batch gates passing first time, by batch size", batch_shares, ["share"], scale=1.0)]
        if per_task:
            out += ["<h3>Confirmed findings and reworked lines per task, by batch size</h3>",
                    bars(ids, "Confirmed findings and reworked lines per task, by batch size", per_task,
                         ["findings per task", "reworked lines per task"])]
        head = "".join(f"<th>{esc(h)}</th>" for h in ("Tasks per batch", "Tasks", "Verified first time",
                                                         "Confirmed findings", "Batches", "Batch gates first time",
                                                         "Reworked lines"))
        cells = "".join(f"<tr><td>{num(r['size'])}</td><td>{num(r['tasks'])}</td><td>{num(r['firstTime'])}</td>"
                        f"<td>{num(r['findings'])}</td><td>{num(r['batches'])}</td><td>{num(r['batchesFirstTime'])}</td>"
                        f"<td>{num(r['reworkLines'])}</td></tr>" for r in rows)
        return out + [f'<table><caption class="meta">First-time quality by batch size: the counts</caption>'
                      f"<tr>{head}</tr>{cells}</table>"]
    if name == "verified":
        series = ["verified", "none", "missing"]
        out = [_p(f"Commits since the first <code>Verified:</code> line: {num(sig['commits'])}: {num(sig['verified'])} "
                  f"verified, {num(sig['none'])} <code>none</code>, {num(sig['missing'])} without a line. Share verified: "
                  f"{num(sig['verifiedShare'])}."),
               "<h3>Commits by how they were verified</h3>",
               bars(ids, "Commits verified, none and without a line", [("commits", [sig[s] for s in series])], series)]
        if sig["verifiedShare"] is not None:
            out.append(bars(ids, "Share of commits verified", [("verified", [sig["verifiedShare"]])], ["share"], scale=1.0))
        if sig["stamps"]:
            out += ["<h3>Commits per Verified: line</h3>",
                    bars(ids, "Commits per Verified: line", [(r["stamp"], [r["count"]]) for r in sig["stamps"]], ["commits"])]
        if sig["reasons"]:
            out.append(_p("Why nothing ran: " + esc("; ".join(f"{r['reason']} ({r['count']})" for r in sig["reasons"][:10])) + "."))
        return out + ["<h3>Over weeks</h3>", lines(ids, "Commits verified, none and without a line per week", sig["weeks"],
                                                     series, ["verified", "none", "without a line"])]
    if name == "escaped":
        return escaped_part(sig, ids)
    return []


def escaped_part(sig: dict, ids: Ids) -> list[str]:
    """Escaped defects (`signals.escaped`): the counts as bars, per lens, the events in a table and over weeks."""
    why = sig.get("untoldWhy") or {}
    out = [_p(f"Window: {num(sig['days'])} days after the review (<code>retro.escapedDays</code>). "
              f"Fixes looked at: {num(sig['fixes'])}; confirmed findings placed: "
              f"{num(sig['findings'])}. Escaped: {num(sig['escaped'])} ({num(sig['fromFixes'])} fixes of reviewed lines, "
              f"{num(sig['fromFindings'])} findings in code the same lens passed before). Share: {num(sig['share'])}."),
           "<h3>What was looked at, and what escaped</h3>",
           bars(ids, "Fixes and findings: escaped and not",
                [("fixes", [sig["fromFixes"], sig["fixes"] - sig["fromFixes"]]),
                 ("findings", [sig["fromFindings"], sig["findings"] - sig["fromFindings"]])], ["escaped", "not escaped"])]
    if sig["share"] is not None:
        out.append(bars(ids, "Share escaped", [("escaped", [sig["share"]])], ["share"], scale=1.0))
    if sig["untold"]:
        out.append(_p(f"The records can't place {num(sig['untold'])} findings: {num(why.get('noLine', 0))} without a "
                      f"file and line, {num(why.get('noTree', 0))} without the tree they were raised on, "
                      f"{num(why.get('noPassTree', 0))} with no tree known for the lens's earlier pass.", "meta"))
    if sig["lenses"]:
        out += ["<h3>Escaped per lens</h3>",
                bars(ids, "Escaped defects per lens", [(r["lens"], [r["escaped"]]) for r in sig["lenses"]], ["escaped"])]
    if sig["events"]:
        head = "".join(f"<th>{esc(h)}</th>" for h in ("Kind", "Fix", "Escaped from", "Lens", "Days between"))
        def fix(e: dict) -> str:
            return e["fix"] if e["kind"] == "finding" else f"{e['fix']} {e.get('subject') or ''}".strip()
        cells = "".join(f"<tr><td>{esc(e['kind'])}</td><td>{esc(fix(e))}</td>"
                        f"<td>{esc(e['escapedFrom'] or 'tree ' + str(e.get('passedTree')))}</td><td>{esc(e.get('lens'))}</td>"
                        f"<td>{num(e['afterDays'])}</td></tr>" for e in sig["events"][-ROWS_SHOWN:])
        out.append(f'<table><caption class="meta">Escaped defects, the latest {num(min(len(sig["events"]), ROWS_SHOWN))} '
                   f"of {num(len(sig['events']))}</caption><tr>{head}</tr>{cells}</table>")
        out += ["<h3>Over weeks</h3>", lines(ids, "Escaped defects per week", sig["weeks"], ["fixes", "findings"],
                                             ["fixes of reviewed lines", "findings in code passed before"])]
    return out


def section(name: str, sig: dict, ids: Ids, pairs: list[dict] | None = None, now: int = 0) -> str:
    """One signal: its title, its charts (or the empty state), what it is computed from, and the action."""
    out = [f'<section id="sig-{esc(name)}" aria-labelledby="h-{esc(name)}">', f'<h2 id="h-{esc(name)}">{esc(sig["title"])}</h2>']
    if sig["status"] == "none":
        out.append(_p(f"No data: {esc(sig['note'])}.", "empty"))
        steps = sig.get("steps") if name == "cost" else None
        if steps and steps.get("status") != "none":  # steps in the window whose runs are not (signals._logged_steps)
            out += steps_part(steps, ids)
    else:
        if sig["status"] == "little":
            out.append(_p(f"Too little data to read a trend ({num(sig['n'])} of at least {num(sig['minimum'])}); "
                          "ratios are left out.", "little"))
        out += [part for part in body(name, sig, ids, pairs, now) if part]
    out += [_p(f"Computed from: {esc(sig['from'])}.", "from"), _p(f"Points at: {esc(sig['action'])}.", "action"),
            "</section>"]
    return "\n".join(out)


RUNS_TITLE = "Runs of the DAG runner"


def runs_section(rows: list[dict]) -> str:
    """The runs of `discipline run` (`runstatus.report_rows`): each with its scope, when it was made, how long
    it took, its cost and its outcome; the empty state when there are none."""
    out = ['<section id="sig-runs" aria-labelledby="h-runs">', f'<h2 id="h-runs">{esc(RUNS_TITLE)}</h2>']
    if not rows:
        out.append(_p("No data: no run of <code>discipline run</code> in this checkout.", "empty"))
    else:
        out.append("<table><thead><tr><th>run</th><th>scope</th><th>made</th><th>duration</th><th>cost</th>"
                   "<th>outcome</th></tr></thead><tbody>")
        for r in rows:
            cost = None if r.get("cost") is None else f"${r['cost']:.2f}"
            scope = r.get("scope") or ""
            if r.get("target"):
                scope = f"{scope} → {r['target']}"
            out.append(f"<tr><td>{esc(r.get('id'))}</td><td>{esc(scope)}</td><td>{esc(_day((r.get('created') or 0) * 1000))}</td>"
                       f"<td>{esc(eta.duration(r.get('seconds')))}</td><td>{esc(cost)}</td><td>{esc(r.get('outcome'))}</td></tr>")
        out.append("</tbody></table>")
    out += [_p("Computed from: each run's folder in <code>.discipline/runs/</code> (its <code>run.json</code> and "
               "events), which stays in the checkout that ran it.", "from"),
            _p("Points at: a run that stopped or whose delivery waits: <code>discipline run status &lt;run&gt;</code> "
               "says why and what a person does next.", "action"), "</section>"]
    return "\n".join(out)


def render(data: dict, pairs: list[dict] | None = None, runs: list[dict] | None = None) -> str:
    """The report for `data` (the shape `discipline retro --json` prints) and, for the coverage grid, every
    (unit, lens) pair with its state and when it was last reviewed (`signals.coverage_pairs`); with `runs`
    (`runstatus.report_rows`), a section of the DAG runner's runs after the signals."""
    ids = Ids()
    now = data.get("generated") or 0
    sigs = data.get("signals") or {}
    since = f" since {esc(data['since'])}" if data.get("since") else ""
    # retro data from before harness-independence/06 has no escapedDays: the header leaves it out.
    escaped_window = (f"; escaped-defect window: {num(data['escapedDays'])} days"
                      if data.get("escapedDays") is not None else "")
    nav = "".join(f'<li><a href="#sig-{esc(n)}">{esc(s["title"])}</a></li>' for n, s in sigs.items())
    if runs is not None:
        nav += f'<li><a href="#sig-runs">{esc(RUNS_TITLE)}</a></li>'
    head = ['<!DOCTYPE html>', '<html lang="en">', "<head>", '<meta charset="utf-8">',
            '<meta name="viewport" content="width=device-width, initial-scale=1">',
            f"<title>discipline report{since}</title>", f"<style>\n{CSS}\n</style>", "</head>", "<body>",
            "<header>", f"<h1>discipline report{since}</h1>",
            _p(f"Generated {esc(_day(now))} by <code>discipline report</code> from this repository's records (the "
               f"same data as <code>discipline retro --json</code>). Rework window: {num(data.get('reworkDays'))} "
               f"days{escaped_window}. Nothing in this file is fetched from anywhere.", "meta"),
            f"<nav><ul>{nav}</ul></nav>", "</header>", "<main>"]
    parts = [section(n, s, ids, pairs, now) for n, s in sigs.items()]
    if not parts:
        parts = [_p("No signals.", "empty")]
    if runs is not None:
        parts.append(runs_section(runs))
    return "\n".join(head + parts + ["</main>", "</body>", "</html>"]) + "\n"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="discipline report", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--since", help="only what happened on or after this day (YYYY-MM-DD, UTC)")
    p.add_argument("--out", help="where to write the HTML file (default .claude/report.html in the repository)")
    a = p.parse_args(argv)
    try:
        if a.since:
            signals.parse_date(a.since)
    except ValueError as e:
        print(f"discipline report: {e}", file=sys.stderr)
        return 2
    out = Path(a.out) if a.out else review.ROOT / ".claude" / "report.html"
    since = signals.parse_date(a.since) / 1000 if a.since else None
    try:
        rows = runstatus.report_rows(review.ROOT, since=since)
    except runs.RunError:
        rows = []
    text = render(signals.retro(a.since), signals.coverage_pairs(), rows)
    try:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8")
    except OSError as e:
        print(f"discipline report: can't write {out}: {e}", file=sys.stderr)
        return 1
    print(out)
    return 0
