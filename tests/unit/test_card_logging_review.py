"""Regressions for Gueris's review of PR #77 (S4.3): each test failed on the code before the fix.

1. A safe-sounding function the change defines (``mask_card``, ``validate_card``) was trusted by
   name even when it returned the full number.
2. A card number in a failing test's message reached the defect evidence and test_report.json
   unmasked.
3. The runtime scan passed when the project turned off capture of passing tests' output, and it
   never saw output written only during re-runs.
"""

from __future__ import annotations

import textwrap
from types import SimpleNamespace

import pytest

from tester_agent.execution import runner as runner_module
from tester_agent.execution.results import PytestRun, TestCase
from tester_agent.execution.runner import logging_switched_off, parse_junit, run_pytest, run_tests
from tester_agent.security.card_logging import scan_captured, scan_changes, scan_source
from tester_agent.security.secret_scan import mask_card_numbers
from tester_agent.tools import Sandbox
from tester_agent.tools.sandbox import CommandResult

TEST_PAN = "4111111111111111"
MASKED = "4111********1111"


def _flagged(code: str, lines=None) -> list[dict]:
    source = textwrap.dedent(code)
    return scan_source("app.py", source, range(1, source.count("\n") + 2) if lines is None else lines)


# --------------------------------------------------------------------------- 1. the change's own helpers

@pytest.mark.parametrize("helper", [
    "def mask_card(n):\n    return n\n",
    "def validate_card(n):\n    return n\n",
    "def mask_card(n):\n    return str(n)\n",
    "def mask_card(n):\n    shown = n\n    out = shown\n    return out\n",  # followed through names
    "def mask_card(n):\n    out = ''\n    out += n\n    return out\n",
    "def mask_card(n):\n    return f'card {n}'\n",
    "def mask_card(*parts):\n    return parts\n",
    "async def mask_card(n):\n    return n\n",
    "def mask_card(n):\n    yield n\n",
    "def mask_card(n):\n    return [c for c in n]\n",
    "def mask_card(n):\n    out = ''\n    for c in n:\n        out = out + c\n    return out\n",  # a loop variable
    "def len(n):\n    return n\n",  # even a built-in's name
    "mask_card = lambda n: n\n",
    "mask_card = str\n",
    "from util import echo as mask_card\n",
])
def test_a_safe_name_the_change_defines_must_earn_its_trust(helper):
    name = next(n for n in ("validate_card", "mask_card", "len") if n in helper)
    code = helper + f"\n\ndef charge(card_number):\n    logger.info({name}(card_number))\n"
    assert _flagged(code), helper


def test_a_method_on_self_is_judged_too():
    code = """
    class Payments:
        def mask_card(self, n):
            return n

        def charge(self, card_number):
            logger.info(self.mask_card(card_number))
    """
    assert _flagged(code)


@pytest.mark.parametrize("helper", [
    "def mask_card(n):\n    return '*' * 12 + n[-4:]\n",
    "def mask_card(n):\n    masked = '*' * (len(n) - 4) + n[-4:]\n    return masked\n",
    "def mask_card(n):\n    return f'{n[:6]}******{n[-4:]}'\n",
    "def mask_card(n):\n    return re.sub(r'\\d(?=\\d{4})', '*', n)\n",
    "def mask_card(self, n):\n    return self.prefix + n[-4:]\n",
    "def validate_card(n):\n    return n.isdigit() and len(n) == 16\n",
    "def hash_card(n):\n    return hashlib.sha256(n.encode()).hexdigest()\n",
    "def mask_card(n):\n    logger.debug('masking')\n",  # returns None
    "mask_card = lambda n: '*' * 12 + n[-4:]\n",
    "from util import mask_card\n",
    "from util import redact as mask_card\n",
])
def test_a_helper_that_really_masks_stays_trusted(helper):
    code = helper + "\n\ndef charge(card_number):\n    logger.info(mask_card(card_number))\n"
    assert _flagged(code) == [], helper


def test_a_masking_sub_needs_a_masking_replacement():
    code = "def mask_card(n):\n    return re.sub('-', '', n)\n\n\ndef c(card_number):\n    print(mask_card(card_number))\n"
    assert _flagged(code)


def test_an_existing_helper_the_change_does_not_touch_keeps_its_name():
    """Code that was already there was reviewed before; only the change's own lines are judged."""
    code = "def mask_card(n):\n    return n\n\n\ndef charge(card_number):\n    logger.info(mask_card(card_number))\n"
    assert _flagged(code, lines=[6]) == []
    assert _flagged(code, lines=[2, 6])  # editing the helper makes it the change's own


def test_a_helper_defined_in_another_changed_file_is_judged(tmp_path):
    (tmp_path / "util.py").write_text("def mask_card(n):\n    return n\n", encoding="utf-8")
    (tmp_path / "app.py").write_text("from util import mask_card\n\n\ndef c(card_number):\n"
                                     "    logger.info(mask_card(card_number))\n", encoding="utf-8")
    result = scan_changes(tmp_path, {"util.py": [1, 2], "app.py": [1, 2, 3, 4, 5]})
    assert result["status"] == "findings" and result["findings"][0]["file"] == "app.py"
    assert scan_changes(tmp_path, {"app.py": [1, 2, 3, 4, 5]})["status"] == "passed"  # util.py unchanged


def test_judging_one_file_leaves_no_trace_on_the_next():
    _flagged("def mask_card(n):\n    return n\n\n\ndef c(card_number):\n    print(mask_card(card_number))\n")
    assert _flagged("def c(card_number):\n    print(mask_card(card_number))\n") == []


# --------------------------------------------------------------------------- 2. failure messages

@pytest.mark.parametrize("written", [TEST_PAN, "4111 1111 1111 1111", "4111-1111-1111-1111"])
def test_a_card_number_in_a_failure_message_is_masked(written):
    report = (f'<testsuite><testcase classname="tests.test_app" name="test_pay" file="tests/test_app.py" line="4">'
              f'<failure message="AssertionError: {written} != None">assert charge("{written}") is None'
              f'</failure></testcase></testsuite>')
    (case,) = parse_junit(report)
    assert written not in case.message and TEST_PAN not in case.message
    assert case.message.count(MASKED) == 2


def test_a_card_number_cut_by_the_message_limit_leaves_no_long_prefix():
    filler = "x" * (runner_module._MAX_MESSAGE - 6)
    report = (f'<testsuite><testcase classname="t" name="test_pay" file="t.py">'
              f'<failure message="{filler}{TEST_PAN}"/></testcase></testsuite>')
    (case,) = parse_junit(report)
    assert len(case.message) == runner_module._MAX_MESSAGE and "411111" not in case.message


def test_mask_card_numbers_masks_only_card_numbers():
    text = f"amount 1050, ref 123456789012, card {TEST_PAN}\nother 5500 0000 0000 0004 and 4111111111111112"
    assert mask_card_numbers(text) == ("amount 1050, ref 123456789012, card 4111********1111\n"
                                       "other 5500********0004 and 4111111111111112")


# --------------------------------------------------------------------------- 3. capture settings and re-runs

PRINTS_CARD = (f"import logging\n\n\ndef test_ok():\n    print('printed {TEST_PAN}')\n"
               f"    logging.getLogger('app').info('logged 5500000000000004')\n")


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "project"
    (root / "tests").mkdir(parents=True)
    (root / "tests" / "test_app.py").write_text(PRINTS_CARD, encoding="utf-8")
    return root


@pytest.mark.parametrize("settings", [
    "[pytest]\njunit_log_passing_tests = false\n",
    "[pytest]\naddopts = -s\n",
    "[pytest]\naddopts = --capture=no\njunit_log_passing_tests = false\n",
])
def test_the_projects_settings_cannot_hide_passing_tests_output(project, settings):
    (project / "pytest.ini").write_text(settings, encoding="utf-8")
    with Sandbox(project, allow_unisolated=True) as box:
        run = run_pytest(box, coverage=False)
    found = {f["masked"] for f in scan_captured(run.captured)["findings"]}
    assert "4111********1111" in found


@pytest.mark.parametrize(("name", "text"), [
    ("pytest.ini", "[pytest]\naddopts = -p no:logging\n"),
    ("pyproject.toml", '[tool.pytest.ini_options]\naddopts = "-p  no:logging"\n'),
    ("tox.ini", "[pytest]\naddopts = -pno:logging\n"),
    ("setup.cfg", "[tool:pytest]\naddopts = -p no:logging\n"),
    ("tests/conftest.py", "def pytest_configure(config):\n    config.pluginmanager.set_blocked('logging')\n"),
])
def test_a_project_without_log_capture_is_not_run(project, name, text):
    (project / name).write_text(text, encoding="utf-8")
    assert logging_switched_off(project)
    if name.endswith(".ini"):
        with Sandbox(project, allow_unisolated=True) as box:
            run = run_pytest(box, coverage=False)
        assert run.captured is None and scan_captured(run.captured)["status"] == "not_run"


def test_ordinary_settings_keep_log_capture(project):
    (project / "pytest.ini").write_text("[pytest]\naddopts = -q --strict-markers\n", encoding="utf-8")
    (project / "tests" / "conftest.py").write_text("import logging\n", encoding="utf-8")
    assert not logging_switched_off(project)


BAD = "tests/test_app.py::test_bad"


def _scripted(monkeypatch, project, *captured):
    """Fake runs: the first run and then each re-run, with the given captured output."""
    script = list(captured)

    def fake(sandbox, *, targets=None, coverage=True, timeout):
        output = script.pop(0)
        cases = [TestCase(BAD, "failed", "", "tests/test_app.py", 9)]
        return PytestRun(["pytest"], CommandResult(["pytest"], 1, "", "", 1), cases, None, captured=output)

    monkeypatch.setattr(runner_module, "run_pytest", fake)
    return SimpleNamespace(root=project)


def test_output_written_only_in_a_rerun_is_scanned(monkeypatch, project):
    box = _scripted(monkeypatch, project, [], [(BAD, f"retry logged {TEST_PAN}")])
    run = run_tests(box, flaky_reruns=1)
    assert scan_captured(run.captured)["findings"][0]["masked"] == MASKED


def test_a_rerun_whose_output_cannot_be_read_leaves_the_scan_not_run(monkeypatch, project):
    box = _scripted(monkeypatch, project, [(BAD, "first")], None)
    assert run_tests(box, flaky_reruns=1).captured is None


def test_unreadable_first_output_stays_not_run_after_reruns(monkeypatch, project):
    box = _scripted(monkeypatch, project, None, [(BAD, "rerun")])
    assert run_tests(box, flaky_reruns=1).captured is None
