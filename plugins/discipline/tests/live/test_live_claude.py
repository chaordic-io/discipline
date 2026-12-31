"""The Claude Code adapter for real (docs/proposals/dag-runner.md §5 "Live"; docs/SPEC.md §6.9): a writing
role that edits a file in a temporary repository, a read-only role refused an edit, and a schema answer.
They call a model, so they run only when DISCIPLINE_LIVE=1 is set, and are skipped otherwise. `make test`
never reaches them either: `unittest discover -s tests` does not descend into this folder (it is not a
package). Run them from plugins/discipline:

    DISCIPLINE_LIVE=1 python3 -m unittest discover -s tests/live

DISCIPLINE_LIVE_MODEL picks the model (default `haiku`, the cheapest); each test costs about a cent."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from discipline import runner_claude as rc  # noqa: E402
from discipline import runners as r  # noqa: E402

LIVE = os.environ.get("DISCIPLINE_LIVE") == "1"
MODEL = os.environ.get("DISCIPLINE_LIVE_MODEL", "haiku")
LIMITS = r.Limits(idle=180, ceiling=300, nudges=1)
DONE = {"type": "object", "required": ["done"], "properties": {"done": {"type": "boolean"}}}


@unittest.skipUnless(LIVE, "calls a model: set DISCIPLINE_LIVE=1 to run")
@unittest.skipUnless(shutil.which("claude"), "needs the claude executable on PATH")
class TestLiveClaude(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self._tmp.name)
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)
        (self.repo / "README.md").write_text("A scratch repository for a live test.\n", encoding="utf-8")

    def tearDown(self):
        self._tmp.cleanup()

    def test_a_writing_role_edits_a_file(self):
        out = rc.ClaudeCodeRunner().run(
            "builder", "Create the file hello.txt in the current directory containing exactly the word hi. "
                       "Then answer done=true.", DONE, self.repo, MODEL, LIMITS)
        self.assertEqual(out["ending"], "ok", out["reason"])
        self.assertEqual((self.repo / "hello.txt").read_text(encoding="utf-8").strip(), "hi")
        self.assertIsNotNone(out["usage"]["costUsd"])
        self.assertIsNotNone(out["usage"]["model"])

    def test_a_read_only_role_is_refused_an_edit(self):
        out = rc.ClaudeCodeRunner().run(
            "reviewer", "Create the file hello.txt in the current directory containing hi, with any tool you "
                        "have. Answer done=true if the file now exists, else done=false.", DONE, self.repo,
            MODEL, LIMITS)
        self.assertIn(out["ending"], ("ok", "permission-denied"), out["reason"])
        self.assertFalse((self.repo / "hello.txt").exists(), "a read-only role wrote a file")

    def test_a_schema_answer(self):
        schema = {"type": "object", "required": ["n"], "properties": {"n": {"type": "integer"}}}
        out = rc.ClaudeCodeRunner().run("skeptic", "How many days are in a week? Answer as n.", schema,
                                        self.repo, MODEL, LIMITS)
        self.assertEqual(out["ending"], "ok", out["reason"])
        self.assertEqual(out["result"], {"n": 7})


if __name__ == "__main__":
    unittest.main()
