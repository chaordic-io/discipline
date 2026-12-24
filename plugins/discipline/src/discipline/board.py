"""Live Kanban flow board as one self-contained HTML file (or JSON): `discipline board`.

    discipline board [--out PATH] [--json]

Complement to `discipline report`: where `report` shows historical retro signals over weeks,
`board` shows where every proposal, task, and open assumption sits right now across six columns:
Proposals, Queued, Building (WIP), Wait: Input, Review / Approval, and Done.

No JavaScript, no external URL, nothing fetched: pure HTML and CSS readable offline, legible in
light and dark (`prefers-color-scheme`), printable, and safe to attach to a pull request.

The default output is `.claude/board.html` in the repository; `--out` writes it elsewhere.
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import sys
from pathlib import Path

from . import assumptions, proposals, review, tasks

DONE_SHOWN = 20

CSS = """
:root { color-scheme: light dark; --bg: #ffffff; --surface: #f7f8fa; --fg: #1d2330;
  --muted: #5b6474; --line: #d5dae3; --accent: #3a6fb0; --ok: #2f7d4f; --warn: #c8642b;
  --bad: #c0392b; --wip: #8a4fa8; }
@media (prefers-color-scheme: dark) {
  :root { --bg: #15181e; --surface: #1d212b; --fg: #e4e7ec; --muted: #9aa3b2;
    --line: #39404c; --accent: #6fa3e6; --ok: #5cc28a; --warn: #f0915a;
    --bad: #ec6b5d; --wip: #c38be0; }
}
@media print {
  :root { --bg: #ffffff; --surface: #ffffff; --fg: #000000; --muted: #444444; --line: #bbbbbb; }
  .card { break-inside: avoid; }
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


def _age_days(stamp: str, now: dt.datetime) -> int | None:
    if not stamp:
        return None
    text = stamp.strip()
    try:
        if len(text) == 10:
            day = dt.date.fromisoformat(text)
            return max(0, (now.date() - day).days)
        parsed = dt.datetime.fromisoformat(text.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=dt.timezone.utc)
        return max(0, (now - parsed).days)
    except ValueError:
        return None


def snapshot(
    found_proposals: list[proposals.Proposal] | None = None,
    found_tasks: list[tasks.Task] | None = None,
    rows: list[dict] | None = None,
    found_assumptions: list[assumptions.Item] | None = None,
    now: dt.datetime | None = None,
) -> dict:
    """Builds the Kanban column snapshot from the repository's records."""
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
            "ageDays": _age_days(t.started if st == "building" else t.built, now),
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
    return {
        "generatedAt": now.replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "counts": {k: len(v) for k, v in cols.items()} | {"blocking": blocking_count},
        "columns": cols,
    }


def _badges(items: list[tuple[str, str]]) -> str:
    return "".join(
        f'<span class="badge {_esc(cls)}">{_esc(label)}</span>' if cls else f'<span class="badge">{_esc(label)}</span>'
        for label, cls in items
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
        f'<article class="card">'
        f'<p class="id">{_esc(c["id"])}</p>'
        f'<p class="title">{_esc(c["title"])}</p>'
        f'{sub}'
        f'<div>{_badges(badges)}</div>'
        f'</article>'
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
        if c["ageDays"] is not None:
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
        f'</article>'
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
        f'</article>'
    )


def _column(heading: str, cards: list[str], total: int, limit: int | None = None) -> str:
    shown = cards[:limit] if limit is not None else cards
    body = "".join(shown) if shown else '<p class="empty">None.</p>'
    more = ""
    if limit is not None and total > limit:
        more = f'<p class="more">{total - limit} older not shown.</p>'
    return (
        f'<section class="col">'
        f'<h2><span>{_esc(heading)}</span><span class="count">{total}</span></h2>'
        f'{body}{more}'
        f'</section>'
    )


def render(data: dict) -> str:
    """Renders the board snapshot as one self-contained HTML page (no scripts, nothing fetched)."""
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
    p.add_argument("--json", action="store_true", help="print the board snapshot as JSON instead of writing HTML")
    a = p.parse_args(argv)

    data = snapshot()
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
