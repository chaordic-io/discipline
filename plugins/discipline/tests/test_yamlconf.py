"""yamlconf: the YAML subset of the config files (docs/SPEC.md §5, docs/proposals/configs-in-yaml.md
§3.2, §3.4). Golden cases from the yaml-test-suite and the YAML spec's examples, one test per refused
construct, the core-schema typing table, the lines of values, text blocks, a seeded round trip, and the
edits in place (`set`, §3.4 "A file a person has edited"): exactly the value's lines change."""
from __future__ import annotations

import difflib
import json
import math
import random
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from discipline import yamlconf  # noqa: E402  (after the path set-up above)
from discipline.yamlconf import YamlError, dumps, loads, loads_with_lines  # noqa: E402

CASES = Path(__file__).resolve().parent / "yaml_cases"


def _json_docs(text: str) -> list:
    """The JSON values in an in.json file, which holds one per document (none for an empty stream)."""
    dec, out, k, text = json.JSONDecoder(), [], 0, text.strip()
    while k < len(text):
        value, k = dec.raw_decode(text, k)
        out.append(value)
        while k < len(text) and text[k].isspace():
            k += 1
    return out


class GoldenCases(unittest.TestCase):
    """yaml-test-suite (tag data-2022-01-17), including the YAML 1.2 spec's examples it carries."""

    @classmethod
    def setUpClass(cls):
        cls.manifest = json.loads((CASES / "cases.json").read_text(encoding="utf-8"))

    def test_every_accepted_case_loads_to_its_expected_value(self):
        accepted = self.manifest["accepted"]
        files = sorted(p.stem for p in (CASES / "accepted").glob("*.yaml"))
        self.assertEqual(files, sorted(accepted), "each case file is listed in cases.json, and back")
        self.assertGreaterEqual(len(files), 60)
        for case in files:
            with self.subTest(case=case, name=accepted[case]):
                text = (CASES / "accepted" / f"{case}.yaml").read_bytes().decode("utf-8")
                docs = _json_docs((CASES / "accepted" / f"{case}.json").read_text(encoding="utf-8"))
                self.assertLessEqual(len(docs), 1)
                expected = docs[0] if docs else None
                value = loads(text, case)
                self.assertEqual(value, expected)
                self.assertEqual(json.dumps(value, sort_keys=True), json.dumps(expected, sort_keys=True),
                                 "same types too (1 is not True, 1 is not 1.0)")

    def test_the_spec_examples_inside_the_subset_are_among_them(self):
        names = set(self.manifest["accepted"].values())
        for example in ("2.1", "2.2", "2.3", "2.4", "2.5", "2.9", "2.12", "2.15", "2.16"):
            self.assertTrue(any(n.startswith(f"Spec Example {example}.") for n in names), example)

    def test_every_case_outside_the_subset_is_refused(self):
        refused = self.manifest["refused"]
        self.assertGreater(sum(c["valid"] for c in refused), 200)
        self.assertGreater(sum(not c["valid"] for c in refused), 80)
        for case in refused:
            with self.subTest(case=case["id"], name=case["name"]):
                with self.assertRaises(YamlError) as caught:
                    loads(case["yaml"], case["id"])
                self.assertEqual(caught.exception.line, case["line"])
                self.assertTrue(str(caught.exception).startswith(f"{case['id']}:{case['line']}: "))

    def test_the_refused_valid_cases_cover_each_refused_construct(self):
        reasons = " ".join(str(self._error(c)) for c in self.manifest["refused"] if c["valid"])
        # (An alias always follows its anchor there, so the anchor is what refuses it; Refusals has one.)
        for what in ("an anchor", "a tag", "a directive", "a second document",
                     "a complex key", "a flow mapping", "a nested flow collection",
                     "a block scalar indicator", "a tab used for indentation",
                     "a quoted string not closed on its line", "the document end marker"):
            self.assertIn(what, reasons)

    @staticmethod
    def _error(case):
        try:
            loads(case["yaml"], case["id"])
        except YamlError as e:
            return e
        raise AssertionError(case["id"])


class Fuzz(unittest.TestCase):
    def test_mutated_documents_load_or_raise_yaml_error(self):
        """Every input either loads or is a YamlError with a line (never another exception), and what
        loads writes back to the same value."""
        rng = random.Random(7)
        docs = [p.read_text(encoding="utf-8") for p in sorted((CASES / "accepted").glob("*.yaml"))]
        docs += [dumps(_value(random.Random(seed), 0)) for seed in range(50)]
        pieces = list(" \t\n-:#'\"[]{},|>&*!?%@`\\x.~") + ["  ", "\n  ", "- ", ": ", " #"]
        accepted = 0
        for n in range(4000):
            doc = rng.choice(docs)
            for _ in range(rng.randint(1, 3)):
                k, op = rng.randint(0, len(doc)), rng.random()
                piece = rng.choice(pieces)
                doc = (doc[:k] + piece + doc[k:] if op < 0.4 else doc[:k] + doc[k + 1:] if op < 0.8
                       else doc[:k] + piece + doc[k + 1:])
            try:
                value = loads(doc, "fuzz")
            except YamlError as e:
                self.assertGreaterEqual(e.line, 1, doc)
                continue
            accepted += 1
            if "NaN" not in json.dumps(value):  # .nan is never equal to itself
                self.assertEqual(loads(dumps(value)), value, doc)
        self.assertGreater(accepted, 500)


class Refusals(unittest.TestCase):
    def refused(self, text: str, line: int, what: str):
        with self.assertRaises(YamlError) as caught:
            loads(text, "conf.yaml")
        message = str(caught.exception)
        self.assertEqual(caught.exception.line, line, message)
        self.assertTrue(message.startswith(f"conf.yaml:{line}: "), message)
        self.assertIn(what, message)
        self.assertIn("is not supported in discipline's YAML", message)
        self.assertIsInstance(caught.exception, ValueError)

    def test_tabs_for_indentation(self):
        self.refused("a:\n\tb: 1\n", 2, "a tab used for indentation")
        self.refused("a:\n  \tb: 1\n", 2, "a tab used for indentation")
        self.refused("a: |\n\t\nb: 1\n", 2, "a tab used for indentation")
        self.refused("-\t- a\n", 1, "a tab after `-`")
        self.refused("a:\n\t\nb: 1\n", 2, "a tab used for indentation (on a blank line)")
        self.refused("a: |\n  x\n \t# c\nb: 1\n", 3, "a tab used for indentation (before a comment)")

    def test_anchors_and_aliases(self):
        self.refused("a: &x 1\nb: 2\n", 1, "an anchor (`&`)")
        self.refused("a: 1\nb: *x\n", 2, "an alias (`*`)")
        self.refused("- &x\n  a: 1\n", 1, "an anchor")
        self.refused("a: [1, *x]\n", 1, "an alias")
        self.refused("&x a: 1\n", 1, "an anchor")

    def test_tags(self):
        self.refused("a: !!str 1\n", 1, "a tag (`!`)")
        self.refused("- !local x\n", 1, "a tag")
        self.refused("a: [!!int 1]\n", 1, "a tag")

    def test_merge_keys(self):
        self.refused("a: 1\n<<: {}\n", 2, "a merge key (`<<`)")

    def test_document_markers(self):
        self.assertEqual(loads("---\na: 1\n"), {"a": 1})
        self.assertEqual(loads("--- # the first line\na: 1\n"), {"a": 1})
        self.refused("a: 1\n---\nb: 2\n", 2, "a second document (`---`)")
        self.refused("a: 1\n...\n", 2, "the document end marker `...`")
        self.refused("--- a\n", 1, "content on the `---` line")
        self.refused("# a comment first\n---\na: 1\n", 2, "a second document")
        self.refused("%YAML 1.2\n---\na: 1\n", 1, "a directive (`%`)")

    def test_complex_keys(self):
        self.refused("? a\n: 1\n", 1, "a complex key")
        self.refused("x: 1\n? a\n", 2, "a complex key")
        self.refused("- ? a\n", 1, "a complex key")

    def test_flow_collections(self):
        self.refused("a: [b, [c]]\n", 1, "a nested flow collection")
        self.refused("a: [b, {c: 1}]\n", 1, "a nested flow collection")
        self.refused("a: {b: 1}\n", 1, "a flow mapping (other than `{}`)")
        self.refused("{a: 1}\n", 1, "a flow mapping")
        self.refused("a: [b: 1]\n", 1, "a mapping inside a flow list")
        self.refused("a: [b,\n  c]\n", 1, "a flow list not closed on its line")
        self.refused("a: [b # c\n  ]\n", 1, "a comment inside a flow list")

    def test_duplicate_keys(self):
        self.refused("a: 1\nb: 2\na: 3\n", 3, "a duplicate key (`a`")
        self.refused("a: 1\n'a': 2\n", 2, "a duplicate key")
        self.refused("x:\n  - k: 1\n    k: 2\n", 3, "a duplicate key (`k`")

    def test_block_scalar_indicators(self):
        self.refused("a: |-\n  x\n", 1, "a block scalar indicator (`|-`")
        self.refused("a: >+\n  x\n", 1, "a block scalar indicator (`>+`")
        self.refused("a: |2\n   x\n", 1, "a block scalar indicator (`|2`")

    def test_multi_line_scalars(self):
        self.refused("a: 'one\n  two'\n", 1, "a quoted string not closed on its line")
        self.refused('a: "one\\\n  two"\n', 1, "a quoted string not closed on its line")

    def test_plain_keys_that_are_not_identifiers(self):
        self.refused("a b: 1\n", 1, "the plain key `a b`")
        self.refused("true: 1\n", 1, "the plain key `true`")
        self.refused("12: 1\n", 1, "the plain key `12`")
        self.assertEqual(loads("'a b': 1\n'true': 2\n\"12\": 3\n"), {"a b": 1, "true": 2, "12": 3})

    def errs(self, text: str, line: int, what: str):
        with self.assertRaises(YamlError) as caught:
            loads(text, "conf.yaml")
        self.assertEqual(caught.exception.line, line, str(caught.exception))
        self.assertIn(what, str(caught.exception))

    def test_unclosed_quotes(self):
        self.refused("a: 'open\n", 1, "an unclosed quote")
        self.refused('a:\n  - "open\n', 2, "an unclosed quote")
        self.refused("'open: 1\n", 1, "an unclosed quote")

    def test_bad_indentation(self):
        self.errs("a:\n    b: 1\n  c: 2\n", 3, "bad indentation")
        self.errs("a: 1\n  b: 2\n", 2, "bad indentation")
        self.errs("- a\n - b\n", 2, "bad indentation")
        self.errs("a:\n  - x\n - y\n", 3, "bad indentation")
        self.errs("  a: 1\nb: 2\n", 2, "unexpected content")
        self.errs("a: plain\n  continued\n", 2, "a value continued on the next line")

    def test_other_errors_name_their_line(self):
        self.errs("a: b: c\n", 1, "a `: ` inside a plain value")
        self.errs("a: - b\n", 1, "a list item on the same line as its key")
        self.errs("a: 'x' y\n", 1, "unexpected text after the value")
        self.errs("a: 'x'# c\n", 1, "unexpected text after the value")
        self.errs("a: [x, , y]\n", 1, "unexpected `,`")
        self.errs("a: [x] y\n", 1, "unexpected text after the value")
        self.errs('a: "\\q"\n', 1, "an unknown escape `\\q`")
        self.errs('a: "\\x4"\n', 1, "a bad escape")
        self.errs('a: "\\ud800"\n', 1, "not a character")
        self.errs("a: @x\n", 1, "reserved")
        self.errs("a: 1\nplain\n", 2, "expected `key: value`")
        self.errs("a: 1\n- b\n", 2, "a list item where a key was expected")
        self.errs("a: x\x07\n", 1, "a non-printable character (U+0007)")
        self.errs("a: |\n     \n  x\n", 2, "a blank line in a text block with more spaces")
        self.errs("a: |\n\n     \n\n  x\n", 3, "a blank line in a text block with more spaces")

    def test_errors_carry_the_source(self):
        with self.assertRaises(YamlError) as caught:
            loads("a: &x 1\n", ".agents/profile.yaml")
        self.assertEqual(caught.exception.source, ".agents/profile.yaml")
        self.assertEqual(str(caught.exception),
                         ".agents/profile.yaml:1: an anchor (`&`) is not supported in discipline's YAML")


class Typing(unittest.TestCase):
    """The YAML 1.2.2 core schema (§10.3.2): the Norway problem can't happen."""

    def value(self, text: str):
        return loads(f"v: {text}\n")["v"]

    def test_the_table(self):
        table = {
            "no": "no", "on": "on", "NO": "NO", "yes": "yes", "off": "off", "y": "y", "Yes": "Yes",
            "true": True, "True": True, "TRUE": True, "false": False, "False": False, "FALSE": False,
            "tRue": "tRue", "~": None, "null": None, "Null": None, "NULL": None, "nULL": "nULL",
            "12": 12, "-19": -19, "+7": 7, "007": 7, "0o17": 15, "0x3A": 58, "0o8": "0o8", "0X3A": "0X3A",
            "'true'": "true", '"12"': "12", "'~'": "~", '"null"': "null", "a#b": "a#b", "a #b": "a",
            "a\t#b": "a", "1_000": "1_000", "0.9.0": "0.9.0", "v1": "v1", "http://x:80/a": "http://x:80/a",
            "-a": "-a", ":a": ":a", "?a": "?a", "it's": "it's", "a 'b' c": "a 'b' c",
        }
        for text, expected in table.items():
            with self.subTest(text=text):
                value = self.value(text)
                self.assertEqual(value, expected)
                self.assertIs(type(value), type(expected))

    def test_empty_is_null(self):
        self.assertEqual(loads("v:\n"), {"v": None})
        self.assertEqual(loads("v: # nothing\nw: 1\n"), {"v": None, "w": 1})
        self.assertEqual(loads("- \n-\n"), [None, None])
        self.assertIsNone(loads(""))
        self.assertIsNone(loads("# only a comment\n\n"))

    def test_floats_are_what_yaml_1_2_says(self):
        for text, expected in {"0.10": 0.1, "1e3": 1000.0, ".5": 0.5, "0.": 0.0, "+12e03": 12000.0,
                               "-2E+05": -200000.0}.items():
            with self.subTest(text=text):
                self.assertEqual(self.value(text), expected)
                self.assertIs(type(self.value(text)), float)
        self.assertEqual(self.value(".inf"), math.inf)
        self.assertEqual(self.value("-.Inf"), -math.inf)
        self.assertTrue(math.isnan(self.value(".NaN")))
        self.assertEqual(self.value("1e"), "1e")
        self.assertEqual(self.value("-.nan"), "-.nan", "the core schema's .nan has no sign")

    def test_flow_list_items_are_typed_too(self):
        self.assertEqual(loads("v: [no, true, 3, ~, 'x y', \"a,b\", ]\n")["v"],
                         ["no", True, 3, None, "x y", "a,b"])
        self.assertEqual(loads("v: []\nw: {}\nx: [ ]\ny: { }\n"), {"v": [], "w": {}, "x": [], "y": {}})

    def test_quoted_escapes(self):
        self.assertEqual(self.value("'it''s'"), "it's")
        self.assertEqual(self.value(r'"a\"b\\c\n\t\u00e9\x41\U0001F600\/\ \_\N\L\P\0\e"'),
                         'a"b\\c\n\t\u00e9A\U0001F600/ \xa0\x85\u2028\u2029\0\x1b')
        self.assertEqual(self.value("'a\\nb'"), "a\\nb", "no escapes in single quotes")
        self.assertEqual(self.value("'a # b' # c"), "a # b")


class Lines(unittest.TestCase):
    def test_nested_keys_list_items_and_text_blocks(self):
        text = (
            "# settings\n"           # 1
            "gate: make check\n"     # 2
            "build:\n"               # 3
            "  batch: 3\n"           # 4
            "  note: |\n"            # 5
            "    two\n"              # 6
            "    lines\n"            # 7
            "units:\n"               # 8
            "  - id: core\n"         # 9
            "    lenses: [a, b]\n"   # 10
            "  - id: docs\n"         # 11
            "\n"                     # 12
            "    lenses:\n"          # 13
            "      - c\n"            # 14
            "empty:\n"               # 15
            "tail: x\n"              # 16
        )
        value, lines = loads_with_lines(text, "units.yaml")
        self.assertEqual(value["build"]["note"], "two\nlines\n")
        expected = {
            (): 2, ("gate",): 2, ("build",): 4, ("build", "batch"): 4, ("build", "note"): 5,
            ("units",): 9, ("units", 0): 9, ("units", 0, "id"): 9, ("units", 0, "lenses"): 10,
            ("units", 0, "lenses", 0): 10, ("units", 0, "lenses", 1): 10, ("units", 1): 11,
            ("units", 1, "id"): 11, ("units", 1, "lenses"): 14, ("units", 1, "lenses", 0): 14,
            ("empty",): 15, ("tail",): 16,
        }
        self.assertEqual(lines, expected)

    def test_a_list_at_its_keys_indentation(self):
        value, lines = loads_with_lines("a:\n- x\n- y\nb: 1\n")
        self.assertEqual(value, {"a": ["x", "y"], "b": 1})
        self.assertEqual(lines[("a", 1)], 3)
        self.assertEqual(lines[("b",)], 4)

    def test_a_value_on_the_next_line(self):
        value, lines = loads_with_lines("a:\n  # why\n  'x'\n")
        self.assertEqual(value, {"a": "x"})
        self.assertEqual(lines[("a",)], 3)


class TextBlocks(unittest.TestCase):
    def test_literal_keeps_lines_and_indentation(self):
        text = "a: |\n  one\n    indented\n\n  three\nb: 1\n"
        self.assertEqual(loads(text), {"a": "one\n  indented\n\nthree\n", "b": 1})

    def test_clip_keeps_one_final_line_break(self):
        self.assertEqual(loads("a: |\n  x\n\n\n\nb: 1\n"), {"a": "x\n", "b": 1})
        self.assertEqual(loads("a: |\n  x\n"), {"a": "x\n"})
        self.assertEqual(loads("a: |\n  x"), {"a": "x\n"}, "the end of the file is a line break (L24T)")
        self.assertEqual(loads("a: |\nb: 1\n"), {"a": "", "b": 1})
        self.assertEqual(loads("a: >\n\n\nb: 1\n"), {"a": "", "b": 1})

    def test_leading_blank_lines_and_lines_of_spaces(self):
        self.assertEqual(loads("a: |\n\n  x\n"), {"a": "\nx\n"})
        self.assertEqual(loads("a: |\n  x\n     \n  y\n"), {"a": "x\n   \ny\n"})
        self.assertEqual(loads("a: |\n    x\n  \n   \n"), {"a": "x\n"}, "blank lines, fewer spaces")
        self.assertEqual(loads("a: |\n  x\n  # not a comment\n"), {"a": "x\n# not a comment\n"})
        self.assertEqual(loads("a: |\n  x\n# a comment\nb: 1\n"), {"a": "x\n", "b": 1})

    def test_folded(self):
        text = "a: >\n  one\n  two\n\n  three\n    kept\n  four\n\n\nb: 1\n"
        self.assertEqual(loads(text), {"a": "one two\nthree\n  kept\nfour\n", "b": 1})

    def test_in_lists_and_at_the_top(self):
        self.assertEqual(loads("- |\n  x\n- >\n  y\n  z\n"), ["x\n", "y z\n"])
        self.assertEqual(loads("|\n  top\n"), "top\n")
        self.assertEqual(loads("- a: |\n    x\n  b: 1\n"), [{"a": "x\n", "b": 1}])

    def test_a_tab_inside_the_text(self):
        self.assertEqual(loads("a: |\n  \tx\n"), {"a": "\tx\n"})


# Strings that need quoting: the generator draws from these, and mixes them.
TRICKY = [
    "", " ", "  lead", "trail ", "a #b", "a# b", "a: b", "a:", ":a", "a:b", "#a", "- a", "-a", "-", "--",
    "---", "--- a", "...", "? a", "?", "'", '"', "''", "it's", 'say "hi"', "\\", "back\\slash", "a,b",
    "[a]", "{a}", "]", "}", ",", "&a", "*a", "!a", "|", ">", "%a", "@a", "`a", "<<", "~", "", "0", "12",
    "-1", "+1", "007", "0o17", "0x1F", "0.10", "1e3", ".5", ".inf", "-.Inf", ".NaN", "1_0", "0.9.0",
    "\t", "a\tb", "tab\t", "é", "日本語", "😀", "\x85", "\u2028", "\ufeff", "\x07", "\x00", "a\rb",
    "line\n", "two\nlines", "two\nlines\n", "\n", "\n\nx\n", "x\n\n", " indented\nx\n", "x\n  y\n",
    "# not a comment\n", "a\n\n\nb\n", "trail  \nx\n",
]
WORDS = ["true", "false", "null", "yes", "no", "on", "off", "y", "n", "nan", "inf"]


def _word(rng: random.Random) -> str:
    word = rng.choice(WORDS)
    return rng.choice([word, word.upper(), word.title(), word.swapcase()])


def _string(rng: random.Random) -> str:
    pick = rng.random()
    if pick < 0.35:
        return rng.choice(TRICKY)
    if pick < 0.5:
        return _word(rng)
    if pick < 0.7:
        return rng.choice(TRICKY) + rng.choice(["", " ", "x", ":", "#", "\n"]) + rng.choice(TRICKY)
    alphabet = "abc XYZ-_.:#'\"\\,[]{}&*!|>%@`?~\t\n0123456789é😀"
    return "".join(rng.choice(alphabet) for _ in range(rng.randint(0, 12)))


def _key(rng: random.Random) -> str:
    return rng.choice(["id", "lenses", "a.b", "x-y", "_c", "path/to"]) if rng.random() < 0.5 else _string(rng)


def _value(rng: random.Random, depth: int):
    pick = rng.random()
    if depth < 4 and pick < 0.25:
        return {_key(rng): _value(rng, depth + 1) for _ in range(rng.randint(0, 4))}
    if depth < 4 and pick < 0.45:
        return [_value(rng, depth + 1) for _ in range(rng.randint(0, 5))]
    if pick < 0.55:
        return rng.choice([None, True, False])
    if pick < 0.65:
        return rng.choice([0, 1, -1, 12, 10 ** 20, -(10 ** 15)])
    return _string(rng)


class RoundTrip(unittest.TestCase):
    def test_generated_values_read_back_the_same(self):
        rng = random.Random(20261230)
        for n in range(600):
            value = _value(rng, 0)
            text = dumps(value)
            with self.subTest(n=n, text=text):
                back = loads(text)
                self.assertEqual(back, value)
                self.assertEqual(json.dumps(back), json.dumps(value), "same types too")

    def test_every_tricky_string_as_a_value_a_key_and_a_flow_item(self):
        for s in TRICKY + WORDS + [w.upper() for w in WORDS] + [w.title() for w in WORDS]:
            with self.subTest(s=s):
                for value in (s, {"k": s}, {s: 1}, [s, "x"], {"k": [s]}, [{"k": s, s: s}]):
                    self.assertEqual(loads(dumps(value)), value, dumps(value))

    def test_canonical_text(self):
        value = {
            "gate": "make check",
            "batch": 3,
            "push": "no",
            "plugin": "0.10",
            "enabled": True,
            "tracker": None,
            "lenses": ["correctness", "security", "a b"],
            "overrides": {},
            "skip": [],
            "units": [
                {"id": "core", "globs": ["src/**"], "context": []},
                {"id": "docs", "note": "two\nlines\n", "deep": {"a": [1, [2, 3]]}},
            ],
            "long": ["a-fairly-long-glob/**/*.py", "another-fairly-long-glob/**/*.md", "and-one-more/**"],
            "matrix": [[1, 2], []],
            "odd key": "it's # here",
            "true": "yes",
        }
        expected = (
            "# The project's settings.\n"
            "gate: make check\n"
            "batch: 3\n"
            "push: no\n"
            "plugin: '0.10'\n"
            "enabled: true\n"
            "tracker: null\n"
            "lenses: [correctness, security, a b]\n"
            "overrides: {}\n"
            "skip: []\n"
            "# The review units.\n"
            "# One per area.\n"
            "units:\n"
            "  - id: core\n"
            "    globs: [src/**]\n"
            "    context: []\n"
            "  #\n"
            "  # docs\n"
            "  - id: docs\n"
            "    note: |\n"
            "      two\n"
            "      lines\n"
            "    deep:\n"
            "      a:\n"
            "        - 1\n"
            "        - [2, 3]\n"
            "long:\n"
            "  - a-fairly-long-glob/**/*.py\n"
            "  - another-fairly-long-glob/**/*.md\n"
            "  - and-one-more/**\n"
            "matrix:\n"
            "  - [1, 2]\n"
            "  - []\n"
            "'odd key': 'it''s # here'\n"
            "'true': yes\n"
        )
        comments = {(): "The project's settings.", ("units",): "The review units.\nOne per area.",
                    ("units", 1): "\ndocs"}
        text = dumps(value, comments)
        self.assertEqual(text, expected)
        self.assertEqual(loads(text), value, "the comments are ignored on load")

    def test_comments_before_nested_keys_and_the_first_key_of_a_list_item(self):
        value = {"a": {"b": 1}, "l": [{"k": 1, "j": 2}]}
        text = dumps(value, {("a", "b"): "about b", ("l", 0, "k"): "about k", ("l", 0, "j"): "about j"})
        self.assertEqual(text, "a:\n  # about b\n  b: 1\nl:\n  # about k\n  - k: 1\n    # about j\n"
                               "    j: 2\n")
        self.assertEqual(loads(text), value)

    def test_top_level_scalars_and_empty_collections(self):
        for value in (None, True, 0, "x", "two\nlines\n", "no", [], {}, [1, "a"], ["x\n"]):
            with self.subTest(value=value):
                self.assertEqual(loads(dumps(value)), value)
        self.assertEqual(dumps({}), "{}\n")
        self.assertEqual(dumps([]), "[]\n")
        self.assertEqual(dumps("x"), "x\n")
        self.assertEqual(dumps("two\nlines\n"), "|\n  two\n  lines\n")

    def test_flow_lists_stop_at_the_width(self):
        short = {"k": ["x" * 10] * 3}
        self.assertEqual(dumps(short), "k: [xxxxxxxxxx, xxxxxxxxxx, xxxxxxxxxx]\n")
        long = {"k": ["x" * 30] * 3}
        self.assertTrue(dumps(long).startswith("k:\n  - "))
        exact = {"k": ["x" * (yamlconf.WIDTH - 5)]}  # `k: [` + item + `]` is WIDTH columns
        self.assertEqual(len(dumps(exact).rstrip("\n")), yamlconf.WIDTH)
        self.assertNotIn("\n  -", dumps(exact))

    def test_a_top_level_list_at_the_width(self):
        # Regression (records#1): a top-level flow list of exactly WIDTH columns was written as a block
        # list after a blank line, indented by two.
        exact = ["a" * 38, "b" * 38]  # `[` + 38 + `, ` + 38 + `]` is WIDTH columns
        text = dumps(exact)
        self.assertEqual(text, "[" + "a" * 38 + ", " + "b" * 38 + "]\n")
        self.assertEqual(len(text.rstrip("\n")), yamlconf.WIDTH)
        wider = ["a" * 38, "b" * 39]
        self.assertEqual(dumps(wider), "- " + "a" * 38 + "\n- " + "b" * 39 + "\n")
        for value in (exact, wider):
            self.assertEqual(loads(dumps(value)), value)

    def test_a_comment_on_an_item_of_a_short_list_is_kept(self):
        # Regression (records#2): the list was written as a flow list and the item's comment was lost.
        value = {"lenses": ["a", "b"]}
        text = dumps(value, {("lenses", 1): "why b"})
        self.assertEqual(text, "lenses:\n  - a\n  # why b\n  - b\n")
        self.assertEqual(loads(text), value)
        self.assertEqual(dumps(["a", "b"], {(0,): "first"}), "# first\n- a\n- b\n")
        # A comment on the list itself still allows the flow form.
        self.assertEqual(dumps(value, {("lenses",): "the lenses"}), "# the lenses\nlenses: [a, b]\n")

    def test_floats_are_written_so_they_read_back(self):
        for value in (0.1, 1e16, -0.0, 3.0, math.inf, -math.inf):
            self.assertEqual(loads(dumps({"f": value})), {"f": value})
        self.assertTrue(math.isnan(loads(dumps({"f": math.nan}))["f"]))

    def test_what_it_cannot_write(self):
        with self.assertRaises(TypeError):
            dumps({1: "a"})
        with self.assertRaises(TypeError):
            dumps({"a": (1, 2)})
        with self.assertRaises(TypeError):
            dumps({"a": {1, 2}})


# --- edits in place (`set`) ------------------------------------------------------------------------------

DOC = """\
# The project's settings.
gate: make check   # the full gate
quoted: 'it''s'
flow: [a, 'b c']  # on one line

block:
  - x  # first
  - y
nested:
  inner: 1
  # about deep
  deep:
    k: v
units:
  - id: core  # the core
    lenses: [security, tests]
    include: [src/**]
  - id: docs
    lenses:
      - behaviour
note: |
  kept as
  written
empty:
last: end"""  # no final newline


def changed(old: str, new: str) -> list[tuple[int, int, list[str]]]:
    """The edits from `old` to `new` by line, as a line diff gives them: (first old line, 1-based, the
    number of old lines replaced, the new lines), for every part that differs."""
    a, b = old.split("\n"), new.split("\n")
    return [(i1 + 1, i2 - i1, b[j1:j2]) for tag, i1, i2, j1, j2 in
            difflib.SequenceMatcher(a=a, b=b, autojunk=False).get_opcodes() if tag != "equal"]


def spliced(old: str, at: int, replaced: int, lines: list[str]) -> str:
    """`old` with its `replaced` lines from line `at` (1-based) replaced by `lines`, every other byte kept."""
    a = old.split("\n")
    return "\n".join(a[:at - 1] + lines + a[at - 1 + replaced:])


class SetEdits(unittest.TestCase):
    """Each value form, by a line diff: only the value's own lines change, every other byte stays."""

    def edit(self, path, value, at: int, replaced: int, lines: list[str], text: str = DOC):
        new = yamlconf.set(text, path, value)
        self.assertEqual(new, spliced(text, at, replaced, lines), "exactly these lines change")
        for i1, count, _ in changed(text, new):  # and the line diff agrees: nothing outside them
            self.assertTrue(at <= i1 and i1 + count <= at + max(replaced, 1), changed(text, new))
        expected = loads(text)
        node = expected
        for k in path[:-1]:
            if isinstance(node, dict) and node.get(k) is None:  # missing, or no value: it becomes a mapping
                node[k] = {}
            node = node[k]
        node[path[-1]] = value
        self.assertEqual(loads(new), expected)
        return new

    def test_a_plain_scalar_keeps_the_comment_on_its_line(self):
        self.edit(("gate",), "make test", 2, 1, ["gate: make test   # the full gate"])

    def test_a_quoted_scalar(self):
        self.edit(("quoted",), "plain", 3, 1, ["quoted: plain"])
        self.edit(("quoted",), "yes: no", 3, 1, ["quoted: 'yes: no'"])

    def test_a_flow_list_stays_a_flow_list(self):
        self.edit(("flow",), ["a", "true"], 4, 1, ["flow: [a, 'true']  # on one line"])
        self.edit(("flow",), [], 4, 1, ["flow: []  # on one line"])

    def test_a_block_list_stays_a_block_list(self):
        # The comment on an item is inside the value: set refuses it (SetRefusals); without it, block style.
        text = DOC.replace("  - x  # first", "  - x")
        self.edit(("block",), ["x", "z", "w"], 6, 3, ["block:", "  - x", "  - z", "  - w"], text)
        self.edit(("units", 1, "lenses"), ["behaviour", "tests"], 19, 2,
                  ["    lenses:", "      - behaviour", "      - tests"])
        self.edit(("block",), [], 6, 3, ["block: []"], text)

    def test_a_block_mapping(self):
        self.edit(("nested", "deep"), {"k": "w", "j": [1]}, 12, 2, ["  deep:", "    k: w", "    j: [1]"])
        self.edit(("nested", "deep", "k"), None, 13, 1, ["    k: null"])

    def test_a_nested_mapping_in_a_list_item(self):
        self.edit(("units", 0, "lenses"), ["security"], 16, 1, ["    lenses: [security]"])
        self.edit(("units", 0, "id"), "main", 15, 1, ["  - id: main  # the core"])
        self.edit(("units", 1), {"id": "d", "lenses": []}, 18, 3, ["  - id: d", "    lenses: []"])

    def test_a_text_block(self):
        self.edit(("note",), "one line", 21, 3, ["note: one line"])
        self.edit(("note",), "new\n  text\n", 21, 3, ["note: |", "  new", "    text"])
        self.edit(("gate",), "two\nlines\n", 2, 1, ["gate: |   # the full gate", "  two", "  lines"])

    def test_an_empty_value(self):
        self.edit(("empty",), "now", 24, 1, ["empty: now"])
        self.edit(("empty",), {"a": 1}, 24, 1, ["empty:", "  a: 1"])

    def test_a_missing_key_goes_at_the_end_of_its_mapping(self):
        self.edit(("added",), [1, 2], 26, 0, ["added: [1, 2]"])
        self.edit(("nested", "added"), "x", 14, 0, ["  added: x"])
        self.edit(("units", 0, "context"), {"tests": ["docs/**"]}, 18, 0,
                  ["    context:", "      tests: [docs/**]"])
        self.edit(("units", 1, "human"), True, 21, 0, ["    human: true"])
        self.edit(("weird key",), "v", 26, 0, ["'weird key': v"])

    def test_a_missing_parent_is_created(self):
        self.edit(("custom", "gdpr", "why"), "EU data", 26, 0, ["custom:", "  gdpr:", "    why: EU data"])
        self.edit(("nested", "more", "x"), 1, 14, 0, ["  more:", "    x: 1"])
        self.edit(("empty", "x"), 1, 24, 1, ["empty:", "  x: 1"])
        text = "a: {}  # none yet\nb: 1\n"
        self.assertEqual(yamlconf.set(text, ("a", "k"), "v"), "a:  # none yet\n  k: v\nb: 1\n")

    def test_a_document_that_is_an_empty_mapping_gets_its_first_key(self):
        # Regression (review records#1): a root `{}`, what dumps({}) writes, was refused as "a mapping, not
        # a mapping".
        self.assertEqual(yamlconf.dumps({}), "{}\n")
        lens = {"why": "EU data"}
        self.assertEqual(yamlconf.set("{}\n", ("customLenses",), {"gdpr": lens}),
                         "customLenses:\n  gdpr:\n    why: EU data\n")
        self.assertEqual(yamlconf.set("# c\n{}  # none\n", ("customLenses", "gdpr"), lens),
                         "# c\ncustomLenses:  # none\n  gdpr:\n    why: EU data\n")
        self.assertEqual(yamlconf.set("{}\r\n# end\r\n", ("a",), 1), "a: 1\r\n# end\r\n")
        self.assertEqual(yamlconf.set("{}", ("a",), 1), "a: 1")
        self.assertEqual(yamlconf.set("{}\n", ("a",), {}), "a: {}\n")
        self.assertEqual(yamlconf.loads(yamlconf.set("{}\n", ("a", "b"), [1, 2])), {"a": {"b": [1, 2]}})

    def test_the_final_newline_or_its_absence_is_kept(self):
        self.assertFalse(yamlconf.set(DOC, ("last",), "x").endswith("\n"))
        self.assertFalse(yamlconf.set(DOC, ("added",), "x").endswith("\n"))
        self.assertEqual(yamlconf.set("a: 1\n", ("a",), 2), "a: 2\n")
        self.assertEqual(yamlconf.set("a: 1\n", ("b",), 2), "a: 1\nb: 2\n")

    def test_line_endings_a_byte_order_mark_and_a_document_marker_are_kept(self):
        self.assertEqual(yamlconf.set("a: 1\r\n# c\r\nb: 2\r\n", ("a",), 3), "a: 3\r\n# c\r\nb: 2\r\n")
        self.assertEqual(yamlconf.set("\ufeffa: 1\n", ("a",), 3), "\ufeffa: 3\n")
        self.assertEqual(yamlconf.set("--- # doc\na: 1\n", ("a",), 3), "--- # doc\na: 3\n")

    def test_an_empty_document_gets_its_first_key(self):
        self.assertEqual(yamlconf.set("", ("a",), 1), "a: 1\n")
        self.assertEqual(yamlconf.set("# only a comment\n", ("a", "b"), 1), "# only a comment\na:\n  b: 1\n")

    def test_the_same_value_changes_nothing(self):
        text = "a: 'x'  # quoted\nl:\n  # a comment inside\n  - 1\n"
        self.assertIs(yamlconf.set(text, ("a",), "x"), text)
        self.assertIs(yamlconf.set(text, ("l",), [1]), text, "not refused: nothing to write")

    def test_other_values_keep_their_quoting(self):
        text = "a: 'x'\nb: \"y\"\nc: z\n"
        self.assertEqual(yamlconf.set(text, ("c",), "w"), "a: 'x'\nb: \"y\"\nc: w\n")


class SetRefusals(unittest.TestCase):
    """The forms `set` doesn't rewrite: YamlError naming the line and what to do by hand."""

    def refused(self, text: str, path, value, line: int, what: str):
        with self.assertRaises(YamlError) as e:
            yamlconf.set(text, path, value, "units.yaml")
        self.assertEqual(e.exception.line, line, str(e.exception))
        self.assertIn(f"units.yaml:{line}: ", str(e.exception))
        self.assertIn(what, str(e.exception))

    def test_a_comment_inside_the_value(self):
        self.refused(DOC, ("block",), ["z"], 7, "a comment inside the value of `block` (lines 6-8)")
        self.refused(DOC, ("nested",), {}, 11, "move the comment above the key, or make the change by hand")
        self.refused(DOC, ("units",), [], 15, "a comment inside the value of `units`")

    def test_a_text_block_with_a_comment_inside(self):
        text = "note: |\n  text\n  # not a comment\nnext: 1\n"
        self.refused(text, ("note",), "x", 3, "a text-block line starting with `#`")

    def test_a_flow_list_over_several_lines(self):
        self.refused("lenses: [a,\n  b]\n", ("lenses",), ["c"], 1, "a flow list not closed on its line")

    def test_paths_that_are_not_there(self):
        self.refused(DOC, ("block", 5), "z", 7, "has no item 5; `set` replaces items, it doesn't add them")
        self.refused(DOC, ("gate", "x"), 1, 2, "`gate` is a string, not a mapping")
        self.refused(DOC, ("units", "x"), 1, 15, "the list `units` has no item 'x'")
        self.refused(DOC, ("nested", 0), 1, 10, "`nested` is a mapping: its keys are strings")  # line 10: its first key
        self.refused("- a\n", ("k",), 1, 1, "the list `the document` has no item 'k'")
        self.refused("a: 1\n", (), {}, 1, "not the whole document")

    def test_mixed_line_endings(self):
        self.refused("a: 1\r\nb: 2\n", ("a",), 3, 1, "mixed line endings")

    def test_an_edit_that_would_mean_something_else_is_refused(self):
        # A bug in the rendering must never reach the file: the result is read back and compared.
        real = yamlconf._render
        try:
            yamlconf._render = lambda *a: [*real(*a), "extra: 1"]
            self.refused("a: 1\nb: 2\n", ("a",), 3, 1, "would change more than that value")
            yamlconf._render = lambda *a: [*real(*a), "  - bad"]
            self.refused("a: 1\nb: 2\n", ("a",), 3, 1, "would not read back")
        finally:
            yamlconf._render = real


def _commented(rng: random.Random, value) -> str:
    """`value` written with comments: before random keys and items, after random key lines, and blank lines
    before random keys."""
    paths: list = []

    def walk(v, p):
        if isinstance(v, dict):
            for k, x in v.items():
                paths.append(p + (k,))
                walk(x, p + (k,))
        elif isinstance(v, list):
            for n, x in enumerate(v):
                paths.append(p + (n,))
                walk(x, p + (n,))
    walk(value, ())
    comments = {p: f"about {n}" for n, p in enumerate(paths) if rng.random() < 0.3}
    text = dumps(value, comments)
    parser = yamlconf._Parser(text, "<doc>")
    parser.document()
    keyed = {li for li, _, _ in parser.keys.values()}
    out = []
    for n, line in enumerate(text.rstrip("\n").split("\n")):
        if n in keyed and rng.random() < 0.15:
            out.append("")
        out.append(line + ("  # trailing" if n in keyed and n not in parser.comments and rng.random() < 0.3 else ""))
    return "\n".join(out) + ("\n" if rng.random() < 0.8 else "")


class SetProperty(unittest.TestCase):
    def test_generated_documents_change_only_at_the_path(self):
        rng = random.Random(20261230)
        done = refused = 0
        for n in range(500):
            value = {_key(rng): _value(rng, 1) for _ in range(rng.randint(1, 5))}
            text = _commented(rng, value)
            if not _same_json(loads(text), value):
                continue  # a trailing comment or a blank line that changed a text block: not this test's case
            parser = yamlconf._Parser(text, "<doc>")
            parser.document()
            paths = [p for p in parser.keys]
            path = rng.choice(paths)
            if rng.random() < 0.3:  # a key the mapping doesn't have yet
                parent = path[:-1]
                node = value
                for k in parent:
                    node = node[k]
                if isinstance(node, dict):
                    path = parent + ("new-key",)
            new_value = _value(rng, 2)
            with self.subTest(n=n, text=text, path=path, value=new_value):
                try:
                    new = yamlconf.set(text, path, new_value)
                except YamlError as e:
                    self.assertRegex(str(e), "a comment inside the value|a text-block line starting with `#`")
                    refused += 1
                    continue
                expected = json.loads(json.dumps(value))
                node = expected
                for k in path[:-1]:
                    node = node[k]
                node[path[-1]] = new_value
                self.assertTrue(_same_json(loads(new), expected))
                old, now = text.split("\n"), new.split("\n")
                if path in parser.keys:  # the value's lines, from its key's line to its last line
                    first, after = parser.keys[path][0], parser.ends[path] + 1
                else:  # an insertion after the mapping's last line
                    first = after = parser.ends[path[:-1]] + 1
                self.assertEqual(now[:first], old[:first], "the lines before the value are untouched")
                self.assertEqual(now[len(now) - (len(old) - after):], old[after:],
                                 "the lines after the value are untouched")
                self.assertEqual(new.endswith("\n"), text.endswith("\n"))
                done += 1
        self.assertGreater(done, 300, (done, refused))
        self.assertGreater(refused, 10, "the refusals are exercised too")


def _same_json(a, b) -> bool:
    return json.dumps(a) == json.dumps(b)


class SetInFile(unittest.TestCase):
    """`set_in_file` and its read/write pair: the one place a config file's line endings are kept (review
    review-loop#2), for lenses.py and init.py alike."""

    def test_a_crlf_file_is_edited_byte_for_byte(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "profile.yaml"
            f.write_bytes(b"# keep\r\ndiscipline: 0.1\r\nname: x  # mine\r\n")
            self.assertTrue(yamlconf.set_in_file(f, ("discipline",), "0.2", "profile.yaml"))
            self.assertEqual(f.read_bytes(), b"# keep\r\ndiscipline: '0.2'\r\nname: x  # mine\r\n")
            self.assertEqual(yamlconf.read_file(f), "# keep\r\ndiscipline: '0.2'\r\nname: x  # mine\r\n")

    def test_the_same_value_writes_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "a.yaml"
            f.write_bytes(b"a: 1\n")
            before = f.stat().st_mtime_ns
            self.assertFalse(yamlconf.set_in_file(f, ("a",), 1))
            self.assertEqual((f.read_bytes(), f.stat().st_mtime_ns), (b"a: 1\n", before))

    def test_a_refusal_writes_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "a.yaml"
            f.write_bytes(b"a: 1\n")
            with self.assertRaises(YamlError):
                yamlconf.set_in_file(f, ("a", "b"), 2)
            self.assertEqual(f.read_bytes(), b"a: 1\n")

    def test_write_file_keeps_the_text_as_it_is(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "a.yaml"
            yamlconf.write_file(f, "a: 1\r\nb: 2\n")
            self.assertEqual(f.read_bytes(), b"a: 1\r\nb: 2\n")


if __name__ == "__main__":
    unittest.main()
