"""The runner benchmark's pre-registration (docs/proposals/runner-benchmark.md §3.6; task runner-benchmark/05):
`bench/preregistration.toml`, its canonical hash, and what it leaves open. Standard library only, Python 3.10+.

**The file** is written before the full run and committed: the arms and the discipline commit each runs,
the measures, the cases (by id), the seed they were drawn with, the attempts, the report's analysis
settings, and the hash of darkbench's pre-registration that the build half pairs with. Values not known
yet are empty (`""`, `[]`); `open_items` names them.

**The hash** is the SHA-256 of a canonical form of the parsed values (JSON, keys sorted, no whitespace,
UTF-8), so comments, key order, quoting and spacing don't change it and any value does (`1` and `1.0`
differ, as TOML's types do). `bench.py review` writes it into every results line (`preregistration`),
and `bench.py report` refuses the lines with another one, or none, naming how many.

**The TOML** is the subset the file needs, read and written here because `tomllib` arrived in Python
3.11 and the benchmark runs on 3.10: comments; `[table]` and `[a.b]` headers; `key = value` with bare or
quoted keys (no dotted keys on the left); basic strings with the escapes `\\" \\\\ \\b \\t \\n \\f \\r \\uXXXX
\\UXXXXXXXX`, literal strings; integers (signs, underscores, 0x/0o/0b), floats (no inf or nan), booleans;
arrays of those, over several lines, with a trailing comma. Anything else (inline tables, arrays of
tables, dates, multi-line strings) is refused with its line number, never guessed.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

ARMS = ("runner", "workflow-0.8.1")


class PreregError(ValueError):
    """A pre-registration that can't be read: its line number and why."""


# ---- reading ------------------------------------------------------------------------------------------------

BARE = re.compile(r"[A-Za-z0-9_-]+")
INT = re.compile(r"[+-]?(0|[1-9](_?[0-9])*)")
RADIX = re.compile(r"0x[0-9A-Fa-f](_?[0-9A-Fa-f])*|0o[0-7](_?[0-7])*|0b[01](_?[01])*")
FLOAT = re.compile(r"[+-]?(0|[1-9](_?[0-9])*)(\.[0-9](_?[0-9])*)?([eE][+-]?[0-9](_?[0-9])*)?")
ESCAPES = {'"': '"', "\\": "\\", "b": "\b", "t": "\t", "n": "\n", "f": "\f", "r": "\r"}


class _Reader:
    def __init__(self, text: str) -> None:
        self.s, self.i = text, 0

    def line(self) -> int:
        return self.s.count("\n", 0, self.i) + 1

    def fail(self, why: str) -> PreregError:
        return PreregError(f"line {self.line()}: {why}")

    def peek(self) -> str:
        return self.s[self.i] if self.i < len(self.s) else ""

    def spaces(self) -> None:
        while self.peek() in (" ", "\t") and self.peek():
            self.i += 1

    def comment(self) -> None:
        if self.peek() == "#":
            while self.peek() and self.peek() != "\n":
                if self.peek() < " " and self.peek() != "\t":
                    raise self.fail("a control character in a comment")
                self.i += 1

    def end_of_line(self) -> None:
        self.spaces()
        self.comment()
        if self.s.startswith("\r\n", self.i):
            self.i += 2
        elif self.peek() == "\n":
            self.i += 1
        elif self.peek():
            raise self.fail(f"unexpected {self.peek()!r} after the value")

    def blank(self) -> None:
        """Whitespace, newlines and comments (inside arrays)."""
        while True:
            self.spaces()
            self.comment()
            if self.s.startswith("\r\n", self.i):
                self.i += 2
            elif self.peek() == "\n":
                self.i += 1
            else:
                return

    def key(self) -> str:
        c = self.peek()
        if c == '"':
            return self.basic()
        if c == "'":
            return self.literal()
        m = BARE.match(self.s, self.i)
        if not m:
            raise self.fail(f"a key was expected, found {c!r}" if c else "a key was expected")
        self.i = m.end()
        return m.group()

    def basic(self) -> str:
        if self.s.startswith('"""', self.i):
            raise self.fail("multi-line strings are not supported")
        self.i += 1
        out = []
        while True:
            c = self.peek()
            if not c or c == "\n":
                raise self.fail("an unterminated string")
            self.i += 1
            if c == '"':
                return "".join(out)
            if c == "\\":
                e = self.peek()
                self.i += 1
                if e in ESCAPES:
                    out.append(ESCAPES[e])
                elif e in ("u", "U"):
                    n = 4 if e == "u" else 8
                    digits = self.s[self.i:self.i + n]
                    if len(digits) != n or not all(d in "0123456789abcdefABCDEF" for d in digits):
                        raise self.fail(f"a bad \\{e} escape")
                    code = int(digits, 16)
                    if code > 0x10FFFF or 0xD800 <= code <= 0xDFFF:
                        raise self.fail(f"\\{e}{digits} is not a Unicode scalar value")
                    out.append(chr(code))
                    self.i += n
                else:
                    raise self.fail(f"an unknown escape \\{e}")
            elif c < " " and c != "\t" or c == "\x7f":
                raise self.fail("a control character in a string")
            else:
                out.append(c)

    def literal(self) -> str:
        if self.s.startswith("'''", self.i):
            raise self.fail("multi-line strings are not supported")
        end = self.s.find("'", self.i + 1)
        nl = self.s.find("\n", self.i + 1)
        if end < 0 or 0 <= nl < end:
            raise self.fail("an unterminated string")
        text = self.s[self.i + 1:end]
        if any((c < " " and c != "\t") or c == "\x7f" for c in text):
            raise self.fail("a control character in a string")
        self.i = end + 1
        return text

    def value(self):
        c = self.peek()
        if c == '"':
            return self.basic()
        if c == "'":
            return self.literal()
        if c == "[":
            return self.array()
        if c == "{":
            raise self.fail("inline tables are not supported")
        for word, v in (("true", True), ("false", False)):
            if self.s.startswith(word, self.i) and not BARE.match(self.s, self.i + len(word)):
                self.i += len(word)
                return v
        m = RADIX.match(self.s, self.i)
        if m and not BARE.match(self.s, m.end()):
            self.i = m.end()
            return int(m.group().replace("_", ""), 0)
        m = FLOAT.match(self.s, self.i)
        if m and m.group() and not re.match(r"[A-Za-z0-9_.:+-]", self.s[m.end():m.end() + 1]):
            text = m.group()
            self.i = m.end()
            if INT.fullmatch(text):
                return int(text.replace("_", ""))
            return float(text.replace("_", ""))
        raise self.fail(f"a value was expected (a string, number, boolean or array), found {self.s[self.i:self.i + 12]!r}"
                        if c else "a value was expected")

    def array(self) -> list:
        self.i += 1
        out = []
        while True:
            self.blank()
            if self.peek() == "]":
                self.i += 1
                return out
            out.append(self.value())
            self.blank()
            if self.peek() == ",":
                self.i += 1
            elif self.peek() == "]":
                self.i += 1
                return out
            else:
                raise self.fail("a ',' or ']' was expected in the array")


def loads(text: str) -> dict:
    """The values of a pre-registration's TOML (the subset above)."""
    if text.startswith("\ufeff"):
        text = text[1:]
    r, root = _Reader(text), {}
    table, defined = root, set()
    while True:
        r.blank()
        if not r.peek():
            return root
        if r.peek() == "[":
            if r.s.startswith("[[", r.i):
                raise r.fail("arrays of tables are not supported")
            r.i += 1
            path = []
            while True:
                r.spaces()
                path.append(r.key())
                r.spaces()
                if r.peek() == ".":
                    r.i += 1
                    continue
                if r.peek() != "]":
                    raise r.fail("a ']' was expected after the table's name")
                r.i += 1
                break
            if tuple(path) in defined:
                raise r.fail(f"the table [{'.'.join(path)}] is defined twice")
            defined.add(tuple(path))
            table = root
            for part in path:
                nxt = table.setdefault(part, {})
                if not isinstance(nxt, dict):
                    raise r.fail(f"[{'.'.join(path)}]: {part} is already a value")
                table = nxt
            r.end_of_line()
            continue
        k = r.key()
        r.spaces()
        if r.peek() == ".":
            raise r.fail("dotted keys are not supported; use a [table]")
        if r.peek() != "=":
            raise r.fail(f"a '=' was expected after {k}")
        r.i += 1
        r.spaces()
        v = r.value()
        if k in table:
            raise r.fail(f"{k} is defined twice")
        table[k] = v
        r.end_of_line()


def load(path: Path) -> dict:
    try:
        text = Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        raise PreregError(f"can't read {path}: {e}") from e
    try:
        return loads(text)
    except PreregError as e:
        raise PreregError(f"{path}: {e}") from e


# ---- writing ------------------------------------------------------------------------------------------------

def _key(k: str) -> str:
    return k if BARE.fullmatch(k) else _string(k)


def _string(s: str) -> str:
    out = []
    for c in s:
        if c in ('"', "\\"):
            out.append("\\" + c)
        elif c == "\n":
            out.append("\\n")
        elif c == "\t":
            out.append("\\t")
        elif c < " " or c == "\x7f":
            out.append(f"\\u{ord(c):04x}")
        else:
            out.append(c)
    return '"' + "".join(out) + '"'


def _value(v) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        if v != v or v in (float("inf"), float("-inf")):
            raise PreregError("inf and nan are not supported")
        return repr(v)
    if isinstance(v, str):
        return _string(v)
    if isinstance(v, list):
        return "[" + ", ".join(_value(x) for x in v) + "]"
    raise PreregError(f"a {type(v).__name__} can't be written")


def dumps(data: dict) -> str:
    """TOML that `loads` reads back to `data` (the plain values first, then each table)."""
    lines: list[str] = []

    def table(d: dict, path: list[str]) -> None:
        plain = [(k, v) for k, v in d.items() if not isinstance(v, dict)]
        subs = [(k, v) for k, v in d.items() if isinstance(v, dict)]
        if path and (plain or not subs):
            if lines:
                lines.append("")
            lines.append("[" + ".".join(_key(p) for p in path) + "]")
        for k, v in plain:
            lines.append(f"{_key(k)} = {_value(v)}")
        for k, v in subs:
            table(v, path + [k])
    table(data, [])
    return "\n".join(lines) + "\n"


# ---- the hash and what is open ------------------------------------------------------------------------------

def canonical(data: dict) -> bytes:
    """The values as canonical JSON: keys sorted, no whitespace, UTF-8."""
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")


def digest(data: dict) -> str:
    """The pre-registration's hash: `sha256:` and the hex digest of its canonical form."""
    return "sha256:" + hashlib.sha256(canonical(data)).hexdigest()


def _get(data: dict, path: tuple[str, ...]):
    v = data
    for part in path:
        v = v.get(part) if isinstance(v, dict) else None
    return v


def _name(path: tuple[str, ...]) -> str:
    return ".".join(_key(p) for p in path)


REQUIRED = {  # what the full run needs, and the type each must have
    ("commits", "runner"): str, ("commits", "workflow-0.8.1"): str,
    ("review", "measures"): list, ("review", "cases"): list, ("review", "sample"): int, ("review", "seed"): int,
    ("review", "attempts"): int,
    ("analysis", "level"): float, ("analysis", "resamples"): int, ("analysis", "seed"): int, ("analysis", "window"): int,
    ("build", "measures"): list, ("build", "instances"): list, ("build", "attempts"): int,
    ("build", "darkbench-preregistration"): str,
}
TYPE_NAMES = {int: "an integer", float: "a float", str: "a string", list: "an array"}
MINIMUM = {("analysis", "resamples"): 1, ("analysis", "window"): 0, ("review", "attempts"): 1, ("build", "attempts"): 1,
           ("review", "sample"): 1}


def problems(data: dict) -> list[str]:
    """What is wrong with the values: a required one missing or of the wrong type, a commit that is not a
    full SHA, a number out of range."""
    out = []
    for path, kind in REQUIRED.items():
        v = _get(data, path)
        if v is None:
            out.append(f"{_name(path)} is missing")
        elif not isinstance(v, kind) or (kind is int and isinstance(v, bool)):
            out.append(f"{_name(path)} should be {TYPE_NAMES[kind]}")
    for arm in ARMS:
        sha = _get(data, ("commits", arm))
        if isinstance(sha, str) and sha and not re.fullmatch(r"[0-9a-f]{40}", sha):
            out.append(f"{_name(('commits', arm))} should be a full commit SHA (40 lowercase hex digits)")
    level = _get(data, ("analysis", "level"))
    if isinstance(level, float) and not 0 < level < 1:
        out.append("analysis.level should be between 0 and 1")
    for path, low in MINIMUM.items():
        v = _get(data, path)
        if isinstance(v, int) and not isinstance(v, bool) and v < low:
            out.append(f"{_name(path)} should be at least {low}")
    return out


def open_items(data: dict) -> list[str]:
    """The values still empty, to be written in before the full run."""
    return [_name(path) for path in REQUIRED if _get(data, path) in ("", [])]


def analysis(data: dict) -> dict:
    """The report's pre-registered settings: level, resamples, seed, window."""
    a = data.get("analysis") or {}
    return {k: a[k] for k in ("level", "resamples", "seed", "window") if k in a}


def read(path: Path) -> tuple[dict, str]:
    """The values and hash of a pre-registration, refused (PreregError) when it can't be read or is wrong."""
    data = load(path)
    wrong = problems(data)
    if wrong:
        raise PreregError(f"{path}: " + "; ".join(wrong))
    return data, digest(data)
