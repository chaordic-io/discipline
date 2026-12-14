"""Project overlays: a project's own text on top of a built-in lens checklist, the builder's brief or a
skill, without forking the plugin. `discipline overlays [--json]` lists them.

    .agents/overlays/<name>.md    <name> is a lens (built-in or the profile's own), `builder`, or a
                                  skill of the plugin (`working`, `answers`, ...)

Where each one is read:
- a lens: `discipline review checklist <lens>` prints the checklist, then the overlay under
  "## This project" (with `--unit`, as the checks of that unit's change have it: from before the change);
- `builder`: `discipline build plan` (the brief the workflow hands the builder) and `discipline build
  prepare` add it to the task file under the same heading;
- a skill: the skill's last line tells the agent to read it and apply it on top.

Overlays only add: they never remove or replace the plugin's text, and the fixed rules (the gate, tests
for everything, the bar for blocking questions) win over them. `discipline check` fails on an overlay
whose name is no lens, `builder` or skill, or that is not UTF-8 text, and warns on one longer than MAX_LINES.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from . import frontmatter, lenses, review

ROOT = review.ROOT
DIR = ROOT / ".agents" / "overlays"
BUILDER = "builder"
MAX_LINES = 60
HEADING = "## This project"
# The last line of every skill (tests/test_overlays.py holds each SKILL.md to it).
SKILL_LINE = ("Project overlay: if `.agents/overlays/{skill}.md` exists, read it and apply it on top of this "
              "guide; it only adds, and where it contradicts the fixed rules (the gate, tests for everything, "
              "the bar for blocking questions), the fixed rules win.")


def skills() -> list[str]:
    """The plugin's skills: the folders of skills/ with a SKILL.md."""
    return sorted(lenses.plugin_skills())


def targets(profile: dict | None = None) -> dict[str, str]:
    """Every name an overlay may have, with what it adds to: lens, builder or skill."""
    profile = lenses.project_profile() if profile is None else profile
    out = {name: "lens" for name in [*lenses.CATALOGUE, *lenses.custom(profile)]}
    out[BUILDER] = "builder"
    for s in skills():
        out.setdefault(s, "skill")
    return out


def files(folder: Path | None = None) -> list[Path]:
    folder = DIR if folder is None else folder
    return sorted(p for p in folder.glob("*.md") if p.is_file()) if folder.is_dir() else []


def text(name: str, folder: Path | None = None, tree: str = "") -> str:
    """The overlay's text without front matter, stripped; "" when there is none. With `tree` (a git
    tree), the overlay as that tree has it: the checks from before a change (`review.read_at`)."""
    if tree:
        found = review.read_at(tree, f"{review.OVERLAYS_REL}/{name}.md")
        return frontmatter.strip(found).strip() if found is not None else ""
    path = (DIR if folder is None else folder) / f"{name}.md"
    if not path.is_file():
        return ""
    return frontmatter.strip(path.read_text(encoding="utf-8")).strip()


def section(name: str, what: str, folder: Path | None = None, tree: str = "") -> str:
    """The overlay as a section to append to `what` (e.g. "the checklist above"), or "" without one."""
    body = text(name, folder, tree)
    if not body:
        return ""
    return (f"{HEADING}\n\nAdded by this project (`.agents/overlays/{name}.md`) to {what}. It only adds: "
            "where it contradicts the fixed rules (the gate, tests for everything, the bar for blocking "
            f"questions), the fixed rules win.\n\n{body}\n")


def apply(base: str, name: str, what: str, folder: Path | None = None, tree: str = "") -> str:
    """`base` with the overlay `name` appended under "## This project" (unchanged without one); with
    `tree`, the overlay as that git tree has it."""
    extra = section(name, what, folder, tree)
    return f"{base.rstrip()}\n\n{extra}" if extra else base


def listing(folder: Path | None = None, profile: dict | None = None) -> list[dict]:
    known = targets(profile)
    out = []
    for p in files(folder):
        entry = {"name": p.stem, "file": str(p.relative_to(ROOT)) if p.is_relative_to(ROOT) else str(p),
                 "adds-to": known.get(p.stem, "unknown"), "lines": 0}
        try:
            entry["lines"] = len(p.read_text(encoding="utf-8").splitlines())
        except UnicodeDecodeError:
            entry["error"] = "not UTF-8 text (save it as UTF-8)"
        except OSError as e:
            entry["error"] = f"unreadable: {e.strerror or e}"
        out.append(entry)
    return out


def problems(folder: Path | None = None, profile: dict | None = None) -> tuple[list[str], list[str]]:
    """(problems, warnings) for the gate: unknown names fail, long overlays warn."""
    errs, warns = [], []
    for o in listing(folder, profile):
        if "error" in o:
            errs.append(f"{o['file']}: {o['error']}")
        if o["adds-to"] == "unknown":
            errs.append(f"{o['file']} names no lens, `{BUILDER}` or skill (one of: "
                        f"{', '.join(sorted(targets(profile)))})")
        if o["lines"] > MAX_LINES:
            warns.append(f"{o['file']} has {o['lines']} lines (over {MAX_LINES}): an overlay adds a few "
                         "project-specific points; move the rest into the spec or .agents/")
    return errs, warns


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="discipline overlays", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--json", action="store_true", help="print the overlays as JSON")
    a = p.parse_args(argv)
    found = listing()
    if a.json:
        print(json.dumps(found, indent=1))
        return 0
    if not found:
        print("no overlays (.agents/overlays/<lens|builder|skill>.md adds a project's own text)")
        return 0
    for o in found:
        size = o["error"] if "error" in o else f"{o['lines']:>4} lines"
        print(f"{o['name']:<16} {o['adds-to']:<8} {size}  {o['file']}")
    return 0
