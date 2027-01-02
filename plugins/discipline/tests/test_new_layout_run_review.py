"""tests/test_run_review.py's suites on the 0.9 layout (.discipline/review/, .discipline/build/, the configs at the top
of .discipline/, AGENTS.md): the same tests, with their repositories made there (tests/test_team.py
`NewLayout`), so both layouts keep working through 0.9.x (docs/proposals/agents-md-and-discipline-home.md §3.5,
§5)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_run_review  # noqa: E402
from test_team import on_new_layout  # noqa: E402

globals().update(on_new_layout(test_run_review))

if __name__ == "__main__":
    unittest.main()
