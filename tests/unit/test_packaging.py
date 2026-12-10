"""A plain `pip install` (what Team 4 does) must bring every tool the Tester runs.

On 2026-12-10 a fresh install from GitHub ran 0 tests: pytest and pytest-cov were only in the
`dev` extra, which our own machines and CI always install, so nothing here noticed.
"""

import re
import tomllib

from tests.conftest import ROOT

# Runtime tools: pytest runs the tests, pytest-cov measures changed-line coverage, Bandit is
# the static analysis check (S4.2).
RUNTIME_TOOLS = {"pytest", "pytest-cov", "bandit"}


def _names(requirements):
    return {re.split(r"[<>=!~\[; ]", r, maxsplit=1)[0].strip().lower() for r in requirements}


def test_every_runtime_tool_is_a_runtime_dependency():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert RUNTIME_TOOLS <= _names(project["dependencies"])


def test_the_runner_uses_these_tools():
    runner = (ROOT / "src" / "tester_agent" / "execution" / "runner.py").read_text(encoding="utf-8")
    assert '"-m", "pytest"' in runner and 'find_spec("pytest_cov")' in runner
