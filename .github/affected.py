#!/usr/bin/env python3
"""This repository's affected gate (`affectedGate` in .claude/review/project.yaml): the checks the
changed files affect, for the build loop's tasks inside a batch. The batch's commit still passes the
full gate (`make check`); this only catches a breakage early and cheaply.

Usage: python3 .github/affected.py <file>...   (paths relative to the repository root, as
`discipline gate --affected` gives them). It always runs `make lint` and `discipline check` (under a
second), then the unit tests chosen by `select`:

- a module of the CLI: the tests that import it, or any module that imports it (transitively), and
  `tests/test_<module>.py`; the CLI's entry points (`cli`, `__main__`, `__init__`, `bin/`) are run by
  nearly every test through the command line, so they get every test;
- a test module: itself;
- any other file (hooks, workflows, skills, templates, README, CHANGELOG, manifests): the tests whose
  source names it (its file name, or the skill's folder for a skill), else `test_plugin` (the claims);
- the gate's own definition (Makefile, this script, `run_tests.py`, CI, pyproject): the full gate;
- a file under `bench/` (the runner benchmark's tools, not the plugin), or a CLI module `bench/` imports
  (transitively, as above): `bench/`'s own tests too (`bench_affected`).

The chosen tests run through `.github/run_tests.py` (one process per module, in parallel, as `make
test`), in one run with bench/'s when both are chosen (`command`).

Exit status: that of the first check that fails, else 0; 2 on usage.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

PLUGIN = "plugins/discipline"
SRC = f"{PLUGIN}/src/discipline/"
TESTS = f"{PLUGIN}/tests/"
BENCH = "bench/"
ENTRY = {"cli", "__main__", "__init__"}
FULL = ("Makefile", ".github/affected.py", ".github/run_tests.py", ".github/workflows/", f"{PLUGIN}/pyproject.toml")
# The names list is either parenthesised (and may span lines) or runs to the end of the line; comments are
# stripped first (`COMMENT`), so a `)` inside one doesn't end a parenthesised list.
COMMENT = re.compile(r"#[^\n]*")
IMPORT = re.compile(r"^\s*from (?:discipline|\.) import (\([^)]*\)|[^\n]+)|^\s*from (?:discipline)?\.(\w+) import", re.M)
NAME = re.compile(r"\s*(\w+)(?:\s+as\s+\w+)?\s*$")


def imports(text: str) -> set[str]:
    """The discipline modules a source file imports (`from discipline import a, b`, `from . import a`,
    `from .a import x`, `from discipline.a import x`), a names list in parentheses over several lines and
    a name imported under an alias (`a as b`) included. A regex, not `ast`: it reads text that need not
    parse (a file with a syntax error, which `make lint` then reports, or a fragment in a test)."""
    found: set[str] = set()
    for names, module in IMPORT.findall(COMMENT.sub("", text)):
        if not names:
            found.add(module)
            continue
        listed = names.strip("()").replace("\\", " ").replace("\n", " ")
        found.update(m.group(1) for m in map(NAME.match, listed.split(",")) if m)
    return found


def importers(module: str, root: Path) -> set[str]:
    """`module` and every CLI module that imports it, directly or through others."""
    graph = {p.stem: imports(p.read_text()) for p in (root / SRC).glob("*.py")}
    reached, todo = {module}, [module]
    while todo:
        m = todo.pop()
        for other, deps in graph.items():
            if m in deps and other not in reached:
                reached.add(other)
                todo.append(other)
    return reached


def select(files: list[str], root: Path) -> list[str] | None:
    """The test modules (`tests.test_x`) for the changed files, or None for the full gate."""
    tests = {p.stem: p.read_text() for p in (root / TESTS).glob("test_*.py")}
    chosen: set[str] = set()
    for f in files:
        if f.startswith(BENCH):
            continue  # bench/ has its own tests (`bench_affected`), not the plugin's claims
        if f.startswith(FULL) or f.startswith(f"{PLUGIN}/bin/"):
            return None
        if f.startswith(SRC) and f.endswith(".py"):
            module = Path(f).stem
            if module in ENTRY:
                return None
            mods = importers(module, root)
            chosen |= {t for t, text in tests.items() if imports(text) & mods or t[5:] in mods}
        elif f.startswith(TESTS) and Path(f).stem in tests:
            chosen.add(Path(f).stem)
        else:
            parts = Path(f).parts
            names = {Path(f).name}
            if "skills" in parts and parts.index("skills") + 1 < len(parts) - 1:
                names.add(f"skills/{parts[parts.index('skills') + 1]}")
            named = {t for t, text in tests.items() if any(n in text for n in names)}
            chosen |= named or {"test_plugin"}
    return sorted(f"tests.{t}" for t in chosen)


def bench_affected(files: list[str], root: Path) -> bool:
    """Whether the changed files call for `bench/`'s tests: a file under `bench/`, or a CLI module that
    `bench/` imports, directly or through the modules it imports."""
    if any(f.startswith(BENCH) for f in files):
        return True
    used: set[str] = set()
    for p in (root / BENCH).rglob("*.py"):
        used |= imports(p.read_text())
    changed = {Path(f).stem for f in files if f.startswith(SRC) and f.endswith(".py")}
    return any(importers(m, root) & used for m in changed)


def command(chosen: list[str], bench: bool) -> list[str]:
    """The `run_tests.py` command for the chosen plugin test modules (`tests.test_x`, as `select` gives
    them) and, when `bench`, bench/'s test folder: paths relative to the repository root, the plugin's
    modules in the order given, then bench/'s folder."""
    paths = [f"{TESTS}{m.split('.', 1)[1]}.py" for m in chosen]
    if bench:
        paths.append(f"{BENCH}tests")
    return [sys.executable, ".github/run_tests.py", *paths]


def main(argv: list[str]) -> int:
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 2
    root = Path(__file__).resolve().parent.parent
    chosen = select(argv, root)
    if chosen is None:
        print("affected: the gate's own definition or the CLI's entry point changed: the full gate", flush=True)
        return subprocess.run(["make", "check"], cwd=root).returncode
    steps = [["make", "lint"], [f"{PLUGIN}/bin/discipline", "check"]]
    for step in steps:
        if (rc := subprocess.run(step, cwd=root).returncode) != 0:
            return rc
    bench = bench_affected(argv, root)
    if not chosen and not bench:
        print("affected: no tests for these files")
        return 0
    print("affected:", " ".join(chosen + (["bench/ tests"] if bench else [])), flush=True)
    return subprocess.run(command(chosen, bench), cwd=root).returncode


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
