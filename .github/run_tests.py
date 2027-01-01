#!/usr/bin/env python3
"""This repository's unit tests in parallel processes (docs/proposals/parallel-tests.md §3.1): one
`python -m unittest` per test module, at most `-j N` at once, the slowest first.

Usage: python3 .github/run_tests.py [-j N] [--durations FILE] [path...]

- **Finds** the modules: `test_*.py` in each folder given (default `plugins/discipline/tests/` and
  `bench/tests/`), or the test files given. Each module runs from its folder's parent as
  `python -m unittest discover -s <folder> -p <module>.py`, so its working directory, `sys.path` and
  module name are those of the `unittest discover -s <folder>` `make test-serial` runs.
- **Order:** the slowest first, from the last run's durations (`.github/.test-durations.json`,
  git-ignored, rewritten after each run); modules without a recorded duration first of all.
- **Every module runs**, even after one fails, so one run reports every failing module.
- **Output:** each failing module's full output (stdout and stderr) after all finish, then a summary
  line; passing modules print nothing.
- **Counted:** a separate process per folder loads the suites without running them; the run fails when
  fewer tests ran than that collects (a module that exits early, or whose output has no `Ran N tests`).

Exit status: 0 when every module passed and ran every test it collects; 1 otherwise; 2 on usage.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FOLDERS = ("plugins/discipline/tests", "bench/tests")
DURATIONS = Path(__file__).resolve().parent / ".test-durations.json"
RAN = re.compile(r"^Ran (\d+) tests? in ", re.M)
# Loads each module's tests without running them and writes {module: count} to the file in argv[2].
# A module that fails to import loads as one failing test, as under `unittest discover`.
COUNT = """
import json, sys, unittest
folder, out, names = sys.argv[1], sys.argv[2], sys.argv[3:]
counts = {n: unittest.TestLoader().discover(folder, pattern=n + ".py").countTestCases() for n in names}
with open(out, "w") as f:
    json.dump(counts, f)
"""


@dataclass
class Module:
    path: Path                      # the test file

    @property
    def name(self) -> str:
        return self.path.stem

    @property
    def folder(self) -> Path:
        return self.path.parent

    @property
    def key(self) -> str:
        """Its name in the durations file: the path from the repository root, else the absolute path."""
        try:
            return self.path.relative_to(ROOT).as_posix()
        except ValueError:
            return self.path.as_posix()


@dataclass
class Result:
    module: Module
    code: int
    output: str
    seconds: float

    @property
    def ran(self) -> int:
        """The tests the module ran, from unittest's last `Ran N tests` line; 0 without one."""
        found = RAN.findall(self.output)
        return int(found[-1]) if found else 0


def default_jobs() -> int:
    return max(1, min(os.cpu_count() or 1, 8))


def find(paths: list[Path]) -> list[Module]:
    """The test modules in the folders and files given, each once."""
    modules: dict[Path, Module] = {}
    for p in paths:
        p = p.resolve()
        files = sorted(p.glob("test_*.py")) if p.is_dir() else [p]
        for f in files:
            modules.setdefault(f, Module(f))
    return list(modules.values())


def load_durations(path: Path) -> dict[str, float]:
    """The last run's seconds per module; empty when the file is missing or unreadable."""
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {k: float(v) for k, v in data.items() if isinstance(v, (int, float)) and not isinstance(v, bool)}


def save_durations(path: Path, known: dict[str, float], results: list[Result]) -> None:
    """This run's durations over the earlier ones (a partial run keeps the others), without modules whose
    file is gone; written whole, then moved into place."""
    merged = {k: v for k, v in known.items() if (ROOT / k).exists() or Path(k).exists()}
    merged.update({r.module.key: round(r.seconds, 2) for r in results})
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(json.dumps(dict(sorted(merged.items())), indent=1) + "\n")
        tmp.replace(path)
    except OSError as e:
        print(f"run_tests: could not write {path}: {e}", file=sys.stderr)


def order(modules: list[Module], durations: dict[str, float]) -> list[Module]:
    """Unknown modules first, then the slowest first; ties by path, so the order is stable."""
    return sorted(modules, key=lambda m: (m.key in durations, -durations.get(m.key, 0.0), m.key))


def run(module: Module) -> Result:
    start = time.monotonic()
    proc = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", module.folder.name,
                           "-p", module.path.name], cwd=module.folder.parent, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, text=True, errors="replace")
    return Result(module, proc.returncode, proc.stdout, time.monotonic() - start)


def count(modules: list[Module]) -> tuple[dict[Path, int], list[str]]:
    """The tests each module collects, loaded without running them (one process per folder, started
    together), and the errors of any counting process that failed."""
    folders: dict[Path, list[Module]] = {}
    for m in modules:
        folders.setdefault(m.folder, []).append(m)
    counts: dict[Path, int] = {}
    errors: list[str] = []
    with tempfile.TemporaryDirectory() as tmp:
        started = []
        for i, (folder, ms) in enumerate(folders.items()):
            out = Path(tmp) / f"{i}.json"
            proc = subprocess.Popen([sys.executable, "-c", COUNT, folder.name, str(out), *(m.name for m in ms)],
                                    cwd=folder.parent, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                    text=True, errors="replace")
            started.append((folder, ms, out, proc))
        for folder, ms, out, proc in started:
            output, _ = proc.communicate()
            try:
                found = json.loads(out.read_text())
                counts.update({m.path: int(found[m.name]) for m in ms})
            except (OSError, ValueError, KeyError) as e:
                errors.append(f"counting the tests in {folder} failed ({e}):\n{output}")
    return counts, errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0],
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("paths", nargs="*", type=Path,
                        help="test folders or test files (default: " + ", ".join(FOLDERS) + ")")
    parser.add_argument("-j", "--jobs", type=int, default=default_jobs(),
                        help="modules run at once (default: the cores, at most 8)")
    parser.add_argument("--durations", type=Path, default=DURATIONS,
                        help="the last run's durations, read for the order and rewritten after the run")
    args = parser.parse_args(argv)
    if args.jobs < 1:
        parser.error("-j must be at least 1")
    paths = args.paths or [ROOT / f for f in FOLDERS if (ROOT / f).is_dir()]
    missing = [str(p) for p in paths if not p.exists()]
    if missing:
        parser.error("no such test folder or file: " + ", ".join(missing))
    modules = find(paths)
    if not modules:
        parser.error("no test modules (test_*.py) found")

    start = time.monotonic()
    known = load_durations(args.durations)
    queue = order(modules, known)
    with ThreadPoolExecutor(max_workers=args.jobs + 1) as pool:
        counting = pool.submit(count, modules)
        with ThreadPoolExecutor(max_workers=args.jobs) as runners:
            results = list(runners.map(run, queue))
        collected, errors = counting.result()
    wall = time.monotonic() - start
    save_durations(args.durations, known, results)

    # Python 3.12+ exits 5 from a module with no tests ("NO TESTS RAN"), which a whole-folder discover
    # doesn't; a module that collects none and runs none passes, as it does there.
    empty = {r.module.path for r in results if r.code == 5 and r.ran == 0 and not collected.get(r.module.path)}
    failed = [r for r in results if r.code != 0 and r.module.path not in empty]
    short = [r for r in results if r not in failed and r.ran < collected.get(r.module.path, 0)]
    for r in failed:
        print(f"FAIL {r.module.key} (exit {r.code}, {r.seconds:.1f} s)\n{r.output.rstrip()}\n")
    for r in short:
        print(f"FAIL {r.module.key}: ran {r.ran} tests, loading it collects {collected[r.module.path]}\n"
              f"{r.output.rstrip()}\n")
    for e in errors:
        print(f"FAIL {e.rstrip()}\n")
    ran, expected = sum(r.ran for r in results), sum(collected.values())
    summary = f"{ran} tests in {len(results)} modules, {args.jobs} processes, {wall:.0f} s"
    problems = []
    if failed:
        problems.append(f"{len(failed)} failed: " + ", ".join(r.module.key for r in failed))
    if short or (not errors and ran < expected):
        problems.append(f"{ran} tests ran, loading the suites collects {expected}")
    if errors:
        problems.append("the tests could not be counted")
    print(summary + ("; " + "; ".join(problems) if problems else ""))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
