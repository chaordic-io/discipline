"""yamlconf: the YAML subset of the config files (docs/SPEC.md §5, docs/proposals/configs-in-yaml.md
§3.2, §3.4). Golden cases from the yaml-test-suite and the YAML spec's examples, one test per refused
construct, the core-schema typing table, the lines of values, text blocks and a seeded round trip."""
from __future__ import annotations

import json
import math
import random
import sys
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


if __name__ == "__main__":
    unittest.main()
