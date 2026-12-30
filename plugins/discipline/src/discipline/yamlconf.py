"""The YAML subset of discipline's config files: a strict reader and a canonical writer.

Standard library only (E6). It reads the part of YAML 1.2.2 (https://yaml.org/spec/1.2.2/) the
configs need, and refuses the rest with the line it is on, so that every document it accepts means
what it means under a full YAML 1.2 parser:

    # a comment on its own line
    gate: make check              # a plain scalar; a comment after " #"
    batch: 3                      # an int
    push: no                      # a string: YAML 1.2 has no yes/no/on/off booleans
    lenses: [correctness, 'a b']  # a flow list of scalars, on one line
    overrides: {}                 # the empty flow mapping
    units:                        # a block list of mappings
      - id: core
        globs:
          - src/**
    note: |                       # a literal text block (`>` folds), default (clip) chomping
      kept as written

What it reads:
- block mappings, keys being plain identifiers (letters, digits, `_`, `-`, `.`, `/`, not starting with
  a digit, `-`, `.` or `/`) or quoted strings, nested by indentation of spaces;
- block lists, including lists of mappings, and a list at its key's own indentation;
- flow lists of scalars on one line (`[a, b]`, `[]`), and `{}`;
- plain, `'single'` (`''` is a quote) and `"double"` quoted scalars (the YAML 1.2 escapes, §5.7), each
  on one line; `|` literal and `>` folded text blocks with the default (clip) chomping;
- comments on their own line and after whitespace (`a#b` is the string `a#b`);
- an optional `---` on the first line.

Typing is the core schema, YAML 1.2.2 §10.3.2 "Tag Resolution", checked against the spec text: `null`,
`Null`, `NULL`, `~` and an empty value are None; `true`, `True`, `TRUE`, `false`, `False`, `FALSE` are
bools; `[-+]?[0-9]+`, `0o[0-7]+` and `0x[0-9a-fA-F]+` are ints; `[-+]?(.[0-9]+|[0-9]+(.[0-9]*)?)([eE]
[-+]?[0-9]+)?`, `[-+]?.inf` (any of `.inf`, `.Inf`, `.INF`) and `.nan` (`.NaN`, `.NAN`) are floats;
every other plain scalar is a string (`yes`, `no`, `on`, `off`, `NO`, `y` included). Floats are read as
YAML 1.2 says, and it is for the schemas of the files to refuse one where a string is wanted.

What it refuses, each a `YamlError` saying "<source>:<line>: <what> is not supported in discipline's
YAML": tabs used for indentation, anchors and aliases, tags, merge keys, directives, a `---` after the
first line and `...`, complex keys, flow mappings other than `{}`, nested flow collections, quoted
strings or plain scalars spread over several lines, the block scalar indicators (`|-`, `|+`, `|2`), and
a key twice in one mapping. Anything else it doesn't understand (bad indentation, an unclosed quote) is a
`YamlError` with its line too, never a silently wrong value.

The writer (`dumps`) puts out one canonical form, and `loads(dumps(v)) == v` for every value made of
dicts with string keys, lists, strings, ints, bools and None.
"""
from __future__ import annotations

import builtins
import math
import re

Path = tuple

# A flow list is written on one line while the whole line fits in this many columns.
WIDTH = 80

_IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_.\-/]*\Z")
_NULL = {"null", "Null", "NULL", "~"}
_BOOL = {"true": True, "True": True, "TRUE": True, "false": False, "False": False, "FALSE": False}
_INT10 = re.compile(r"[-+]?[0-9]+\Z")
_INT8 = re.compile(r"0o[0-7]+\Z")
_INT16 = re.compile(r"0x[0-9a-fA-F]+\Z")
_FLOAT = re.compile(r"[-+]?(\.[0-9]+|[0-9]+(\.[0-9]*)?)([eE][-+]?[0-9]+)?\Z")
_INF = re.compile(r"[-+]?\.(inf|Inf|INF)\Z")
_NAN = re.compile(r"\.(nan|NaN|NAN)\Z")
_MARKER = re.compile(r"(---|\.\.\.)([ \t]|\Z)")
# YAML 1.2.2 §5.1 c-printable, plus the line break (the text is split on it).
_NONPRINTABLE = re.compile("[^\t\n\x20-\x7e\x85\xa0-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]")
# The characters the writer escapes in a double-quoted string, beyond the non-printable ones: the YAML
# line breaks other than \n (some readers break lines on them), and the byte order mark.
_UNSAFE = re.compile("[\r\x85\u2028\u2029\ufeff]")
_ESCAPES = {"0": "\0", "a": "\a", "b": "\b", "t": "\t", "\t": "\t", "n": "\n", "v": "\v", "f": "\f",
            "r": "\r", "e": "\x1b", " ": " ", '"': '"', "/": "/", "\\": "\\", "N": "\x85",
            "_": "\xa0", "L": "\u2028", "P": "\u2029"}
_HEX = {"x": 2, "u": 4, "U": 8}
_WRITE_ESCAPES = {"\\": "\\\\", '"': '\\"', "\n": "\\n", "\t": "\\t", "\r": "\\r", "\0": "\\0",
                  "\a": "\\a", "\b": "\\b", "\v": "\\v", "\f": "\\f", "\x1b": "\\e", "\x85": "\\N",
                  "\u2028": "\\L", "\u2029": "\\P"}
_INDICATORS = set("-?:,[]{}#&*!|>'\"%@`")


class YamlError(ValueError):
    """A document outside the subset, or one that isn't valid YAML; `line` is 1-based."""

    def __init__(self, source: str, line: int, message: str):
        self.source, self.line = source, line
        super().__init__(f"{source}:{line}: {message}")


def resolve(plain: str):
    """The value of a plain scalar under the YAML 1.2.2 core schema (§10.3.2)."""
    if plain in _NULL or plain == "":
        return None
    if plain in _BOOL:
        return _BOOL[plain]
    if _INT10.match(plain):
        return int(plain)
    if _INT8.match(plain):
        return int(plain[2:], 8)
    if _INT16.match(plain):
        return int(plain[2:], 16)
    if _FLOAT.match(plain):
        return float(plain)
    if _INF.match(plain):
        return -math.inf if plain[0] == "-" else math.inf
    if _NAN.match(plain):
        return math.nan
    return plain


def _comment_at(text: str) -> int:
    """Where a comment starts in `text` (a `#` at the start or after whitespace), else len(text)."""
    for k, ch in enumerate(text):
        if ch == "#" and (k == 0 or text[k - 1] in " \t"):
            return k
    return len(text)


def _ws(ch: str) -> bool:
    return ch in (" ", "\t")


class _Parser:
    def __init__(self, text: str, source: str):
        self.src = source
        text = text.removeprefix("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
        self.raw = text.split("\n")
        if text.endswith("\n"):
            self.raw.pop()
        self.lines: dict[Path, int] = {}
        # For `set`: where each key (or list item's `-`) is, (line index, its column, the column after its
        # `:` or `-`); the last content line of each value; the lines holding a comment (line index: the
        # column of its `#`); the text-block lines whose text starts with `#`.
        self.keys: dict[Path, tuple[int, int, int]] = {}
        self.ends: dict[Path, int] = {}
        self.comments: dict[int, int] = {}
        self.hashes: set[int] = builtins.set()  # `set` is this module's edit, below
        self.last = 0
        self.over: tuple[int, int] | None = None  # (line index, column): a node after `- `
        for n, line in enumerate(self.raw):
            if m := _NONPRINTABLE.search(line):
                self.fail(n, f"a non-printable character (U+{ord(m.group()):04X})")
        if self.raw and (m := _MARKER.match(self.raw[0])) and m.group(1) == "---":
            rest = self.raw[0][3:]
            if rest[:_comment_at(rest)].strip():
                self.refuse(0, "content on the `---` line")
            self.raw[0] = ""

    # --- errors -----------------------------------------------------------------------------------
    def fail(self, i: int, message: str):
        raise YamlError(self.src, i + 1, message)

    def refuse(self, i: int, what: str):
        self.fail(i, f"{what} is not supported in discipline's YAML")

    def note(self, i: int, text: str, k: int):
        """A comment on line i at text[k], `text` being a suffix of the line."""
        self.comments.setdefault(i, len(self.raw[i]) - len(text) + k)

    # --- lines ------------------------------------------------------------------------------------
    def at(self, i: int) -> tuple[int, str]:
        """(column, text from it) of line i: its indentation, or where the node after `- ` starts."""
        line = self.raw[i]
        if self.over and self.over[0] == i:
            col = self.over[1]
        else:
            col = len(line) - len(line.lstrip(" "))
        return col, line[col:]

    def next(self, i: int) -> int | None:
        """The first line from i that holds content (not blank, not a comment), else None."""
        while i < len(self.raw):
            line = self.raw[i]
            stripped = line.lstrip(" \t")
            if _MARKER.match(line):
                self.refuse(i, "a second document (`---`)" if line.startswith("---")
                            else "the document end marker `...`")
            if self.over and self.over[0] == i:
                return i
            if "\t" in line[:len(line) - len(stripped)]:
                self.refuse(i, "a tab used for indentation" + ("" if stripped[:1] not in ("", "#") else
                            " (on a blank line)" if not stripped else " (before a comment)"))
            if stripped.startswith("#"):
                self.comments.setdefault(i, len(line) - len(stripped))
            if stripped and not stripped.startswith("#"):
                if line.startswith("%"):
                    self.refuse(i, "a directive (`%`)")
                return i
            i += 1
        return None

    # --- structure --------------------------------------------------------------------------------
    def document(self):
        i = self.next(0)
        if i is None:
            self.lines[()] = 1
            return None
        col, _ = self.at(i)
        value, j = self.node(i, col, (), -1)
        self.ends[()] = self.last
        j = self.next(j)
        if j is not None:
            self.fail(j, "unexpected content after the document's top-level value (bad indentation?)")
        return value

    def node(self, i: int, col: int, path: Path, parent: int):
        """The node starting on line i at column col, inside a block indented at `parent`."""
        _, text = self.at(i)
        if text[:1] == "-" and (len(text) == 1 or _ws(text[1])):
            return self.seq(i, col, path)
        self.not_complex(i, text)
        if text[:1] not in ("[", "{") and self.key(i, text) is not None:
            return self.map(i, col, path)
        self.lines[path] = i + 1
        return self.inline(i, col, text, parent, path)

    def not_complex(self, i: int, text: str):
        if text[:1] in ("?", ":") and (len(text) == 1 or _ws(text[1])):
            self.refuse(i, "a complex key (`?` or `:` at the start)")

    def map(self, i: int, indent: int, path: Path):
        self.lines[path] = i + 1
        result: dict = {}
        while i is not None:
            col, text = self.at(i)
            if col < indent:
                break
            if col > indent:
                self.fail(i, "bad indentation (or a value continued on the next line, which is not "
                             "supported: quote it on one line or use a `|` block)")
            if text[:1] == "-" and (len(text) == 1 or _ws(text[1])):
                self.fail(i, "a list item where a key was expected")
            self.not_complex(i, text)
            found = self.key(i, text)
            if found is None:
                self.fail(i, "expected `key: value` here")
            key, after = found
            if key in result:
                self.refuse(i, f"a duplicate key (`{key}` appears twice in this mapping)")
            self.keys[path + (key,)], self.last = (i, col, col + after), i
            result[key], i = self.value(i, col + after, indent, path + (key,))
            self.ends[path + (key,)] = self.last
            i = self.next(i)
        self.ends[path] = self.last
        return result, i if i is not None else len(self.raw)

    def seq(self, i: int, indent: int, path: Path):
        self.lines[path] = i + 1
        result: list = []
        while i is not None:
            col, text = self.at(i)
            if col < indent or not (text[:1] == "-" and (len(text) == 1 or _ws(text[1]))):
                if col > indent:
                    self.fail(i, "bad indentation (or a value continued on the next line, which is "
                                 "not supported)")
                break
            if col > indent:
                self.fail(i, "bad indentation of a list item")
            rest = text[1:]
            skip = len(rest) - len(rest.lstrip(" "))
            rest = rest[skip:]
            if rest[:1] == "\t":
                self.refuse(i, "a tab after `-`")
            item = path + (len(result),)
            self.keys[item], self.last = (i, col, col + 1), i
            if not rest or rest.startswith("#"):
                if rest:
                    self.note(i, rest, 0)
                value, i = self.below(i, indent, item, False)
            else:
                self.over = (i, col + 1 + skip)
                value, i = self.node(i, col + 1 + skip, item, indent)
            self.ends[item] = self.last
            result.append(value)
            i = self.next(i)
        self.ends[path] = self.last
        return result, i if i is not None else len(self.raw)

    def below(self, i: int, indent: int, path: Path, same_level_list: bool):
        """The value on the lines after line i (whose own value is empty): a block indented more than
        `indent`, a list at `indent` itself when `same_level_list`, else None."""
        j = self.next(i + 1)
        if j is not None:
            col, text = self.at(j)
            dash = text[:1] == "-" and (len(text) == 1 or _ws(text[1]))
            if col > indent or (same_level_list and col == indent and dash):
                return self.node(j, col, path, indent)
        self.lines[path] = i + 1
        return None, i + 1

    def key(self, i: int, text: str) -> tuple[str, int] | None:
        """(the key, the offset of what follows its `:`) when `text` starts `key:`, else None."""
        if text[:1] in ("'", '"'):
            key, end = self.quoted(i, text, 0)
            k = end
            while k < len(text) and _ws(text[k]):
                k += 1
            if text[k:k + 1] == ":" and (k + 1 == len(text) or _ws(text[k + 1])):
                return key, k + 1
            return None
        cut = _comment_at(text)
        for k in range(cut):
            if text[k] == ":" and (k + 1 == len(text) or _ws(text[k + 1])):
                return self.plain_key(i, text[:k].rstrip(" \t")), k + 1
        return None

    def plain_key(self, i: int, key: str) -> str:
        if key == "<<":
            self.refuse(i, "a merge key (`<<`)")
        self.no_indicator(i, key)
        if key[:1] in ("[", "{"):
            self.refuse(i, "a flow collection as a key")
        if not _IDENT.match(key) or not isinstance(resolve(key), str):
            self.refuse(i, f"the plain key `{key}` (plain keys are identifiers: quote this one)")
        return key

    def no_indicator(self, i: int, text: str):
        if text[:1] == "&":
            self.refuse(i, "an anchor (`&`)")
        if text[:1] == "*":
            self.refuse(i, "an alias (`*`)")
        if text[:1] == "!":
            self.refuse(i, "a tag (`!`)")

    def value(self, i: int, col: int, indent: int, path: Path):
        """The value after a key's `:` on line i, from column col, in a mapping at `indent`."""
        line = self.raw[i]
        while col < len(line) and _ws(line[col]):
            col += 1
        text = line[col:]
        if not text or text.startswith("#"):
            if text:
                self.note(i, text, 0)
            return self.below(i, indent, path, True)
        self.lines[path] = i + 1
        return self.inline(i, col, text, indent, path)

    def inline(self, i: int, col: int, text: str, parent: int, path: Path):
        """The scalar, flow list, `{}` or text block that `text` (line i from col) starts."""
        self.last = max(self.last, i)
        self.no_indicator(i, text)
        first = text[0]
        if first == "-" and (len(text) == 1 or _ws(text[1])):
            self.fail(i, "a list item on the same line as its key")
        if first in "?:" and (len(text) == 1 or _ws(text[1])):
            self.refuse(i, "a complex key (`?` or `:` at the start)")
        if first == "{":
            close = text.find("}")
            if close > 0 and not text[1:close].strip(" \t"):
                self.end(i, text, close + 1)
                return {}, i + 1
            self.refuse(i, "a flow mapping (other than `{}`)")
        if first == "[":
            return self.flow(i, text, path), i + 1
        if first in "|>":
            return self.block(i, text, parent)
        if first in "'\"":
            value, end = self.quoted(i, text, 0)
            self.end(i, text, end)
            return value, i + 1
        if first in "%@`":
            self.fail(i, f"a plain value can't start with `{first}` (it is reserved): quote it")
        if first in "]},":
            self.fail(i, f"unexpected `{first}`")
        cut = _comment_at(text)
        if cut < len(text):
            self.note(i, text, cut)
        plain = text[:cut].rstrip(" \t")
        for k, ch in enumerate(plain):
            if ch == ":" and (k + 1 == len(plain) or _ws(plain[k + 1])):
                self.fail(i, "a `: ` inside a plain value (a mapping on one line is not valid YAML): "
                             "quote the value")
        return resolve(plain), i + 1

    def end(self, i: int, text: str, k: int):
        """After a value that ends at text[k]: only whitespace, then an optional comment."""
        rest = text[k:]
        stripped = rest.lstrip(" \t")
        if stripped and not (stripped.startswith("#") and len(stripped) < len(rest)):
            self.fail(i, f"unexpected text after the value: `{stripped}`")
        if stripped:
            self.note(i, text, len(text) - len(stripped))

    def quoted(self, i: int, text: str, k: int) -> tuple[str, int]:
        """The quoted string starting at text[k], and the index after its closing quote."""
        q, out, k = text[k], [], k + 1
        while k < len(text):
            ch = text[k]
            if q == "'" and ch == "'":
                if text[k + 1:k + 2] == "'":
                    out.append("'")
                    k += 2
                    continue
                return "".join(out), k + 1
            if q == '"' and ch == '"':
                return "".join(out), k + 1
            if q == '"' and ch == "\\":
                if k + 1 == len(text):
                    break
                e = text[k + 1]
                if e in _ESCAPES:
                    out.append(_ESCAPES[e])
                    k += 2
                    continue
                if e in _HEX:
                    digits = text[k + 2:k + 2 + _HEX[e]]
                    if len(digits) != _HEX[e] or not re.fullmatch(r"[0-9a-fA-F]+", digits):
                        self.fail(i, f"a bad escape `\\{e}{digits}` in a double-quoted string")
                    code = int(digits, 16)
                    if code > 0x10FFFF or 0xD800 <= code <= 0xDFFF:
                        self.fail(i, f"a bad escape `\\{e}{digits}` (not a character)")
                    out.append(chr(code))
                    k += 2 + _HEX[e]
                    continue
                self.fail(i, f"an unknown escape `\\{e}` in a double-quoted string")
            out.append(ch)
            k += 1
        self.refuse(i, "a quoted string not closed on its line (an unclosed quote, or a multi-line "
                       "quoted string)")
        raise AssertionError  # unreachable: refuse raises

    def flow(self, i: int, text: str, path: Path) -> list:
        items: list = []
        k, n = 1, len(text)
        while True:
            while k < n and _ws(text[k]):
                k += 1
            if k >= n:
                self.refuse(i, "a flow list not closed on its line (an unclosed `[`, or a multi-line "
                               "flow list)")
            ch = text[k]
            if ch == "]":
                k += 1
                break
            if ch in "[{":
                self.refuse(i, "a nested flow collection")
            if ch in ",}":
                self.fail(i, f"unexpected `{ch}` in a flow list")
            if ch == "#":
                self.refuse(i, "a comment inside a flow list (flow lists are on one line)")
            self.no_indicator(i, text[k:])
            if ch in "'\"":
                value, k = self.quoted(i, text, k)
            else:
                if ch in "|>%@`" or (ch in "-?:" and (k + 1 == n or text[k + 1] in " \t,[]{}")):
                    self.fail(i, f"a flow list item can't start with `{ch}`: quote it")
                start = k
                while k < n and text[k] not in ",[]{}" and not (text[k] == "#" and _ws(text[k - 1])):
                    if text[k] == ":" and (k + 1 == n or text[k + 1] in " \t,[]{}"):
                        self.refuse(i, "a mapping inside a flow list")
                    k += 1
                if k < n and text[k] in "[{}":
                    self.refuse(i, "a nested flow collection")
                value = resolve(text[start:k].rstrip(" \t"))
            self.lines[path + (len(items),)] = i + 1
            items.append(value)
            while k < n and _ws(text[k]):
                k += 1
            if k < n and text[k] == ",":
                k += 1
                continue
            if k < n and text[k] == "]":
                k += 1
                break
            if k < n and text[k] == "#":
                self.refuse(i, "a comment inside a flow list (flow lists are on one line)")
            if k >= n:
                self.refuse(i, "a flow list not closed on its line (an unclosed `[`, or a multi-line "
                               "flow list)")
            self.fail(i, f"unexpected `{text[k]}` in a flow list")
        self.end(i, text, k)
        return items

    def block(self, i: int, text: str, parent: int):
        """A `|` or `>` text block whose header is `text` on line i, inside a block at `parent`."""
        folded = text[0] == ">"
        header = text[1:]
        if header[:1] and header[0] not in " \t":
            if header[0] in "+-0123456789":
                self.refuse(i, f"a block scalar indicator (`{text[0]}{header[0]}`: only a bare "
                               "`|` or `>`)")
            self.fail(i, "unexpected text after a block scalar's `|` or `>`")
        self.end(i, text, 1)
        j, indent, leading, leading_at = i + 1, None, 0, i + 1
        content: list[tuple[int, str | None]] = []  # (line index, text after the indent | None: empty)
        while j < len(self.raw):
            line = self.raw[j]
            if _MARKER.match(line):
                break
            spaces = len(line) - len(line.lstrip(" "))
            if spaces == len(line):  # all spaces: empty, or text when longer than the indent
                if indent is None:
                    if spaces > leading:
                        leading, leading_at = spaces, j
                    content.append((j, None))
                elif spaces > indent:
                    content.append((j, line[indent:]))
                else:
                    content.append((j, None))
                j += 1
                continue
            if not line.strip(" \t"):  # spaces then a tab, where the text's indentation is
                if indent is None and spaces <= parent or indent is not None and spaces < indent:
                    self.refuse(j, "a tab used for indentation")
            if indent is None:
                if spaces <= parent:
                    break
                if leading > spaces:
                    self.fail(leading_at, "a blank line in a text block with more spaces than its text")
                indent = spaces
            if spaces < indent:
                break
            content.append((j, line[indent:]))
            j += 1
        while content and content[-1][1] is None:  # trailing empty lines: clipped
            content.pop()
        self.last = content[-1][0] if content else i
        self.hashes.update(n for n, t in content if t is not None and t.lstrip(" ").startswith("#"))
        parts: list[str] = []
        breaks = 0
        last = None
        for _, t in content:
            if t is None:
                breaks += 1
                continue
            if last is not None:
                if folded and breaks == 0 and last[:1] not in (" ", "\t") and t[:1] not in (" ", "\t"):
                    parts.append(" ")
                elif folded and last[:1] not in (" ", "\t") and t[:1] not in (" ", "\t"):
                    parts.append("\n" * breaks)
                else:
                    parts.append("\n" * (breaks + 1))
            else:
                parts.append("\n" * breaks)
            parts.append(t)
            breaks = 0
            last = t
        if last is not None:  # clip: the last line break is kept; the end of the file counts as one
            parts.append("\n")
        return "".join(parts), j


def loads_with_lines(text: str, source: str = "<string>") -> tuple[object, dict[Path, int]]:
    """(the value, the 1-based line each value starts on, by key path). A path is a tuple of keys and
    list indexes (`("units", 2, "lenses")`, `()` for the whole document). A value starts on the line
    of its first character: the key's own line for a scalar, a flow list or a text block's `|`, the
    first line of a nested block mapping or list, and the key's line when it is empty."""
    parser = _Parser(text, source)
    value = parser.document()
    return value, parser.lines


def loads(text: str, source: str = "<string>"):
    """The value of a YAML document in the subset; YamlError, with `source` and the line, when it is
    outside it."""
    return loads_with_lines(text, source)[0]


# --- writing -----------------------------------------------------------------------------------------

def _plain_ok(s: str, flow: bool = False) -> bool:
    """Whether `s` can be written as a plain scalar and read back as the same string."""
    if not s or not isinstance(resolve(s), str):
        return False
    if s[0] in _INDICATORS or s[0] in " \t" or s[-1] in " \t" or _MARKER.match(s):
        return False
    if any(x in s for x in (" #", "\t#", ": ", ":\t", "\n", "\t")) or s.endswith(":"):
        return False
    if _NONPRINTABLE.search(s) or _UNSAFE.search(s):
        return False
    return not (flow and any(c in s for c in ",[]{}"))


def _quote(s: str) -> str:
    if "\n" not in s and not _NONPRINTABLE.search(s) and not _UNSAFE.search(s):
        return "'" + s.replace("'", "''") + "'"
    out = []
    for ch in s:
        if ch in _WRITE_ESCAPES:
            out.append(_WRITE_ESCAPES[ch])
        elif _NONPRINTABLE.match(ch) or ch == "\ufeff":
            code = ord(ch)
            out.append(f"\\x{code:02x}" if code < 0x100 else f"\\u{code:04x}" if code < 0x10000
                       else f"\\U{code:08x}")
        else:
            out.append(ch)
    return '"' + "".join(out) + '"'


def _literal_ok(s: str) -> bool:
    """Whether `s` reads back the same from a `|` block with the default (clip) chomping."""
    if "\n" not in s or not s.endswith("\n") or s.endswith("\n\n") or _NONPRINTABLE.search(s):
        return False
    if _UNSAFE.search(s):
        return False
    first = next((line for line in s.split("\n") if line), "")  # it sets the block's indentation
    return bool(first) and first[:1] not in (" ", "\t")


def _key(k) -> str:
    if not isinstance(k, str):
        raise TypeError(f"a mapping key must be a string, not {type(k).__name__}: {k!r}")
    return k if _IDENT.match(k) and isinstance(resolve(k), str) else _quote(k)


def _scalar(v, flow: bool = False) -> str:
    if v is None:
        return "null"
    if v is True:
        return "true"
    if v is False:
        return "false"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        if math.isnan(v):
            return ".nan"
        if math.isinf(v):
            return ".inf" if v > 0 else "-.inf"
        return repr(v)
    if isinstance(v, str):
        return v if _plain_ok(v, flow) else _quote(v)
    raise TypeError(f"discipline's YAML can't write a {type(v).__name__}: {v!r}")


def _flow_list(v: list, used: int) -> str | None:
    """`v` as a one-line flow list when it holds only scalars and fits in WIDTH after `used` columns."""
    if any(isinstance(x, (dict, list)) or (isinstance(x, str) and "\n" in x) for x in v):
        return None
    text = "[" + ", ".join(_scalar(x, True) for x in v) + "]"
    return text if not v or used + len(text) <= WIDTH else None


def _flow(v: list, used: int, path: Path, comments: dict) -> str | None:
    """`v` as a flow list (`_flow_list`), unless one of its items has a comment, which only a block list
    can carry."""
    return None if any(path + (n,) in comments for n in range(len(v))) else _flow_list(v, used)


def _comment(out: list[str], text: str | None, indent: int):
    if text is None:
        return
    for line in text.split("\n"):
        out.append(" " * indent + ("# " + line if line else "#").rstrip())


def _entry(out: list[str], prefix: str, v, indent: int, path: Path, comments: dict):
    """The lines of a value after `prefix` (`key:` or `-`, already indented), whose block is at indent."""
    if isinstance(v, dict) and v:
        out.append(prefix)
        _map(out, v, indent + 2, path, comments)
    elif isinstance(v, list) and v and _flow(v, len(prefix) + 1, path, comments) is None:
        out.append(prefix)
        _seq(out, v, indent + 2, path, comments)
    elif isinstance(v, list):
        out.append(f"{prefix} {_flow_list(v, 0)}")
    elif isinstance(v, dict):
        out.append(f"{prefix} {{}}")
    elif isinstance(v, str) and "\n" in v and _literal_ok(v):
        out.append(f"{prefix} |")
        pad = " " * (indent + 2)
        out.extend(pad + line if line else "" for line in v[:-1].split("\n"))
    else:
        out.append(f"{prefix} {_scalar(v)}")


def _map(out: list[str], m: dict, indent: int, path: Path, comments: dict):
    pad = " " * indent
    for k, v in m.items():
        _comment(out, comments.get(path + (k,)), indent)
        _entry(out, f"{pad}{_key(k)}:", v, indent, path + (k,), comments)


def _seq(out: list[str], s: list, indent: int, path: Path, comments: dict):
    pad = " " * indent
    for n, v in enumerate(s):
        _comment(out, comments.get(path + (n,)), indent)
        if isinstance(v, dict) and v:  # `- key: value`, the rest of the mapping under the first key
            inner: list[str] = []
            _map(inner, v, indent + 2, path + (n,), comments)
            first = next(k for k, line in enumerate(inner) if not line.lstrip().startswith("#"))
            out.extend(pad + line.lstrip() for line in inner[:first])
            out.append(pad + "- " + inner[first][indent + 2:])
            out.extend(inner[first + 1:])
        else:
            _entry(out, f"{pad}-", v, indent, path + (n,), comments)


def dumps(value, comments: dict[Path, str] | None = None) -> str:
    """`value` in the canonical form: two-space indentation, block mappings and lists, a list of
    scalars as a one-line flow list when it fits in WIDTH columns, a string quoted whenever it would
    read back as something else, a multi-line string as a `|` block when that reads back the same.
    `comments` maps a key path (keys and list indexes) to a comment, written on the line(s) before
    that key or item; `()` is a comment at the top of the file. Mapping order is kept."""
    comments = comments or {}
    out: list[str] = []
    _comment(out, comments.get(()), 0)
    if isinstance(value, dict) and value:
        _map(out, value, 0, (), comments)
    elif isinstance(value, list) and value:  # decided here: `_entry` would count a column for its prefix
        flow = _flow(value, 0, (), comments)
        if flow is None:
            _seq(out, value, 0, (), comments)
        else:
            out.append(flow)
    else:
        lines: list[str] = []
        _entry(lines, "", value, 0, (), comments)  # a scalar, `[]`, `{}`, a flow list or a `|` block
        out.append(lines[0][1:])  # the space after the empty prefix
        out.extend(lines[1:])
    return "\n".join(out) + "\n"


# --- editing in place --------------------------------------------------------------------------------

def _same(a, b) -> bool:
    """Whether two loaded values are the same: types too (`true` is not `1`), mapping order too, and a NaN
    is the same as a NaN."""
    if type(a) is not type(b):
        return False
    if isinstance(a, dict):
        return list(a) == list(b) and all(_same(a[k], b[k]) for k in a)
    if isinstance(a, list):
        return len(a) == len(b) and all(_same(x, y) for x, y in zip(a, b))
    if isinstance(a, float) and math.isnan(a):
        return math.isnan(b)
    return a == b


def _copy(v):
    if isinstance(v, dict):
        return {k: _copy(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_copy(x) for x in v]
    return v


def _put(root, path: Path, value):
    """`root` (a copy) with the value at `path` replaced by `value`; `path` () is the whole document."""
    if not path:
        return value
    node = root
    for k in path[:-1]:
        node = node[k]
    node[path[-1]] = value
    return root


def _nested(keys: Path, value):
    """`value` under the mapping keys `keys`: (a, b), v -> {a: {b: v}}."""
    for k in reversed(keys):
        value = {k: value}
    return value


def _shown_path(path: Path) -> str:
    out = ""
    for k in path:
        out += f"[{k}]" if isinstance(k, int) else (f".{k}" if out else str(k))
    return out or "the document"


def _render(prefix: str, value, indent: int, item: bool, block_list: bool) -> list[str]:
    """The lines of `value` after `prefix` (a key's text up to its `:`, or a list item's text up to its
    `-`), its block at `indent`, in the canonical form; a list of scalars in block style when
    `block_list`."""
    out: list[str] = []
    if item and isinstance(value, dict) and value:
        _seq(out, [value], indent, (), {})
        out[0] = prefix + out[0][indent + 1:]
    elif block_list and isinstance(value, list) and value:
        out.append(prefix)
        _seq(out, value, indent + 2, (), {})
    else:
        _entry(out, prefix, value, indent, (), {})
    return out


def set(text: str, path, value, source: str = "<string>") -> str:  # noqa: A001  (the name the proposal gives it, §3.4)
    """`text` (a document in the subset) with the value at `path` replaced by `value`, every other byte
    kept: comments (the one on the key's own line too), blank lines, key order, the other values as they
    are written, the line endings and the final newline or its absence. `path` is a key path, as
    `loads_with_lines` gives them; `value` anything `dumps` writes, written in its canonical form at the
    value's indentation (a list of scalars in block style when the old value was a block list).
    - A key missing from an existing mapping is added at the end of that mapping, at its indentation; a
      missing parent mapping (or one that is empty, `{}` or no value) is created the same way; a document
      that is `{}` gets the key in place of its `{}`.
    - The same value as there already gives back `text` unchanged.
    - YamlError, naming the line and what to change by hand, where the old value is in a form `set`
      doesn't rewrite: a comment or a text-block line starting with `#` inside the value, a list index
      that isn't there, a parent that isn't a mapping. And where the result would not read back as the old
      value with only `path` changed, which a bug would be: `set` never writes a file that means
      something else. It never rewrites the whole file."""
    path = tuple(path)
    if not path:
        raise YamlError(source, 1, "`set` edits a value inside the document, not the whole document")
    bom = "\ufeff" if text.startswith("\ufeff") else ""
    body = text[len(bom):]
    nl = "\r\n" if "\r\n" in body else "\n"
    if "\r" in body.replace("\r\n", "") or (nl == "\r\n" and "\n" in body.replace("\r\n", "")):
        raise YamlError(source, 1, "mixed line endings, which `set` doesn't edit: use one kind of line "
                                   "ending throughout the file")
    parser = _Parser(body, source)
    old = parser.document()
    lines = body.split(nl)
    final = body.endswith(nl)
    if final or not body:
        lines.pop()

    # The deepest part of `path` the document has, and what the edit is.
    node, depth = old, 0
    while depth < len(path):
        k = path[depth]
        if isinstance(node, dict) and isinstance(k, str) and k in node:
            node = node[k]
        elif isinstance(node, list) and isinstance(k, int) and not isinstance(k, bool) and 0 <= k < len(node):
            node = node[k]
        else:
            break
        depth += 1
    where = parser.lines.get(path[:depth], 1)
    if depth == len(path):
        if _same(node, value):
            return text
        target, new = path, value
    elif isinstance(node, list):
        raise YamlError(source, where, f"`{_shown_path(path[:depth + 1])}`: the list `{_shown_path(path[:depth])}` "
                                       f"has no item {path[depth]!r}; `set` replaces items, it doesn't add them "
                                       "(set the whole list)")
    elif not isinstance(path[depth], str):
        raise YamlError(source, where, f"`{_shown_path(path[:depth])}` is a mapping: its keys are strings, not "
                                       f"{path[depth]!r}")
    elif isinstance(node, dict) and node:
        target, new = path[:depth + 1], _nested(path[depth + 1:], value)
    elif depth and (node is None or node == {}):  # an empty mapping, or no value: it becomes the mapping
        target, new = path[:depth], _nested(path[depth:], value)
    elif not depth and old is None and parser.next(0) is None:  # no content yet: the first key
        target, new = path[:1], _nested(path[1:], value)
    elif not depth and old == {}:  # the document is `{}`: it becomes the mapping's first key
        target, new = path[:1], _nested(path[1:], value)
    else:
        raise YamlError(source, where, f"`{_shown_path(path[:depth])}` is {_kind_words(node)}, not a mapping, so "
                                       f"`{_shown_path(path)}` can't be set in it: change it by hand")
    expected = _put({} if old is None else _copy(old), target, _copy(new))

    if target in parser.keys:  # replace the lines of the value
        li, col, after = parser.keys[target]
        end = parser.ends[target]
        line = lines[li]
        inside = [n for n in range(li + 1, end + 1) if n in parser.comments]
        if inside:
            raise YamlError(source, inside[0] + 1, f"a comment inside the value of `{_shown_path(target)}` "
                                                   f"(lines {li + 1}-{end + 1}), which `set` would drop: move the "
                                                   "comment above the key, or make the change by hand")
        hashes = [n for n in range(li + 1, end + 1) if n in parser.hashes]
        if hashes:
            raise YamlError(source, hashes[0] + 1, f"a text-block line starting with `#` in the value of "
                                                   f"`{_shown_path(target)}` (it is text, not a comment): make "
                                                   "the change by hand")
        trailing = ""
        if li in parser.comments:
            c = parser.comments[li]
            if c >= after:
                trailing = line[len(line[:c].rstrip(" \t")):]
        old_value = old
        for k in target:
            old_value = old_value[k]
        block_list = (isinstance(old_value, list) and bool(old_value)
                      and parser.lines.get(target) != li + 1)
        out = _render(line[:after], new, col, isinstance(target[-1], int), block_list)
        out[0] += trailing
        result = lines[:li] + out + lines[end + 1:]
        at = li + 1
    elif old == {}:  # the document's `{}` line (a flow `{}` is one line) replaced by the first key, its comment kept
        li = parser.lines[()] - 1
        line, trailing = lines[li], ""
        if li in parser.comments:
            c = parser.comments[li]
            trailing = line[len(line[:c].rstrip(" \t")):]
        out = _render(_key(target[0]) + ":", new, 0, False, False)
        out[0] += trailing
        result = lines[:li] + out + lines[li + 1:]
        at = li + 1
    else:  # add the key at the end of its mapping
        parent, key = target[:-1], target[-1]
        if old is None:
            col, insert = 0, len(lines)
        else:
            first = next(k for k in parser.keys if k[:-1] == parent and len(k) == len(target))
            col, insert = parser.keys[first][1], parser.ends[parent] + 1
        out = _render(" " * col + _key(key) + ":", new, col, False, False)
        result = lines[:insert] + out + lines[insert:]
        at = insert + 1
    written = bom + nl.join(result) + (nl if final or (not body and result) else "")
    try:
        back = loads(written, source)
    except YamlError as e:
        raise YamlError(source, at, f"setting `{_shown_path(path)}` here would not read back ({e}): make the "
                                    "change by hand") from e
    if not _same(back, expected):
        raise YamlError(source, at, f"setting `{_shown_path(path)}` here would change more than that value: make "
                                    "the change by hand")
    return written


def read_file(file) -> str:
    """The text of the config file `file` (a path) with its line endings as they are (`newline=""`: no
    universal newlines turning CRLF into LF), for `set`, so a CRLF file stays byte for byte."""
    with builtins.open(file, encoding="utf-8", newline="") as fh:
        return fh.read()


def write_file(file, text: str) -> None:
    """Write `text` (from `set` on `read_file`'s text) to `file` as it is, its line endings untranslated."""
    with builtins.open(file, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)


def set_in_file(file, path, value, source: str = "<string>") -> bool:
    """`set` on the file `file` in place, its line endings kept; True when it changed (and was written),
    False when the value was already there (nothing written). YamlError as `set`, nothing written."""
    text = read_file(file)
    new = set(text, path, value, source)
    if new == text:
        return False
    write_file(file, new)
    return True


def _kind_words(v) -> str:
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "a boolean"
    if isinstance(v, (int, float)):
        return "a number"
    if isinstance(v, str):
        return "a string"
    if isinstance(v, list):
        return "a list"
    return "a mapping"
