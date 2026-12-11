"""Issue #58 regressions against the real sandboxed pytest runner."""

from types import SimpleNamespace

import pytest

from tester_agent import pipeline
from tester_agent.execution import runner
from tester_agent.generation.generator import GeneratedFile, GenerationResult
from tester_agent.pipeline import _run_in_sandbox
from tester_agent.reporting import collect_defects

GENERATED = "tests/test_generated.py"


def test_test_side_raises_message_mismatch_is_inconclusive(run_generated):
    run = run_generated("import pytest\ndef test_generated():\n"
                        "    with pytest.raises(ValueError, match='expected'):\n"
                        "        int('bad fixture')\n")
    case, = run.cases
    assert case.attribution == "unattributed"
    assert not collect_defects(run, {}, None, None, None).defects


def test_root_level_fixture_helper_crash_is_not_a_defect(run_generated, tmp_path):
    (tmp_path / "qa_helpers.py").write_text("def fixture_value():\n    return int('bad fixture')\n", encoding="utf-8")
    run = run_generated("from qa_helpers import fixture_value\n"
                        "def test_generated():\n    assert fixture_value() == 3\n")
    assert not collect_defects(run, {}, None, None, None).defects


def test_product_exception_from_stdlib_preserves_product_origin(run_generated, tmp_path):
    (tmp_path / "app.py").write_text("import json\ndef broken():\n    return json.loads('bad internal JSON')\n",
                                     encoding="utf-8")
    case, = run_generated("from app import broken\ndef test_generated():\n    assert broken() == {}\n").cases
    assert case.attribution == "product_exception"


def test_skipped_generated_test_cannot_cover_its_criterion(run_generated):
    source = ("import pytest\n# AC1\n@pytest.mark.skip(reason='fixture unavailable')\n"
              "def test_generated():\n    assert False\n")
    run = run_generated(source)
    assert run.cases[0].outcome == "skipped"
    assert f"{GENERATED}::test_generated" not in pipeline._criteria_map([GeneratedFile(GENERATED, source, ["AC1"])], run)


def test_missing_pass_hook_evidence_does_not_clear_generated_case(run_generated, monkeypatch):
    read_json = runner._read_json
    monkeypatch.setattr(runner, "_read_json", lambda path: (
        None if path.name == "failure-attribution.json" else read_json(path)
    ))
    run = run_generated("def test_generated():\n    assert True\n")
    assert runner.pytest_checks(run, isolated=True)[-1].status == "error"


def test_hook_only_generated_failure_is_reported_as_incomplete(run_generated, monkeypatch):
    read_junit = runner._read_junit

    def omit_case(path):
        cases, captured = read_junit(path)
        return [case for case in cases if not case.nodeid.endswith("::test_generated")], captured

    monkeypatch.setattr(runner, "_read_junit", omit_case)
    run = run_generated("def test_generated():\n    assert False\n\ndef test_other():\n    assert True\n")
    assert any(case.nodeid.endswith("::test_generated") and case.test_error for case in run.cases)
    assert not collect_defects(run, {}, None, None, None).defects


@pytest.fixture
def run_generated(tmp_path):
    (tmp_path / "app.py").write_text(
        "def call():\n    return 200, {'id': 1}\n\n"
        "def broken():\n    (200, {}).get('id')\n",
        encoding="utf-8",
    )

    def run(source, reruns=0):
        config = SimpleNamespace(sandbox=SimpleNamespace(allow_unisolated=True),
                                 checks=SimpleNamespace(flaky_reruns=reruns))
        result = _run_in_sandbox(
            tmp_path, [GeneratedFile(GENERATED, source, ["AC1"])], ["tests/"], config,
        )[0]
        assert result.cases, (result.result.stdout, result.result.stderr)
        return result

    return run


def test_generated_test_own_crash_is_not_a_product_defect(run_generated):
    run = run_generated(
        "from app import call\n\ndef test_generated():\n    call().get('id')\n",
    )

    case, = run.cases
    assert run.result.returncode == 1 and case.outcome == "failed"
    assert "AttributeError" in case.message
    assert case.attribution == "test_code"
    found = collect_defects(run, {GENERATED: ["AC1"]}, None, None, None)
    assert found.defects == []
    assert found.errored == [f"{GENERATED}::test_generated"]


@pytest.mark.parametrize(("source", "attribution"), [
    ("from app import call\n\ndef test_generated():\n    assert call()[0] == 422\n", "behavior_assertion"),
    ("from app import broken\n\ndef test_generated():\n    broken()\n", "product_exception"),
    (("from unittest import TestCase\n\nclass Example(TestCase):\n"
      "    def test_generated(self):\n        self.assertEqual(200, 422)\n"), "behavior_assertion"),
    ("import pytest\n\ndef test_generated():\n    with pytest.raises(ValueError):\n        pass\n",
     "behavior_assertion"),
])
def test_real_product_failures_still_produce_defects(run_generated, source, attribution):
    run = run_generated(source)

    case, = run.cases
    assert case.attribution == attribution
    found = collect_defects(run, {GENERATED: ["AC1"]}, None, None, None)
    defect, = found.defects
    assert (defect.category, defect.severity, defect.criterion) == ("functional", "high", "AC1")
    assert found.errored == []


@pytest.mark.parametrize(("app", "source", "attribution"), [
    # The product wraps one error in another: still the product's own exception.
    (("def wrapped():\n    try:\n        {}['k']\n    except KeyError:\n"
      "        raise ValueError('wrapped')\n"),
     "from app import wrapped\n\ndef test_generated():\n    wrapped()\n", "product_exception"),
    (("def wrapped():\n    try:\n        {}['k']\n    except KeyError as error:\n"
      "        raise ValueError('wrapped') from error\n"),
     "from app import wrapped\n\ndef test_generated():\n    wrapped()\n", "product_exception"),
    # pytest.raises checks the message itself: a wrong message is a failed check on the product.
    ("def wrong():\n    raise ValueError('wrong message')\n",
     ("import pytest\nfrom app import wrong\n\ndef test_generated():\n"
      "    with pytest.raises(ValueError, match='expected'):\n        wrong()\n"), "behavior_assertion"),
])
def test_review_product_failures_still_produce_defects(run_generated, tmp_path, app, source, attribution):
    """Ryan's review of #78: these were unattributed, so a real product failure was inconclusive."""
    (tmp_path / "app.py").write_text(app, encoding="utf-8")
    run = run_generated(source)

    case, = run.cases
    assert case.attribution == attribution
    defect, = collect_defects(run, {GENERATED: ["AC1"]}, None, None, None).defects
    assert defect.category == "functional"


@pytest.mark.parametrize("source", [
    # The test's own crash, caught and replaced by a test-code error: still not the product's.
    ("def test_generated():\n    try:\n        ().get('id')\n"
     "    except AttributeError:\n        {}['missing']\n"),
    # An assertion raised while handling an exception stays unattributed (it may hide a crash).
    ("from app import call\n\ndef test_generated():\n    try:\n        call().get('id')\n"
     "    except AttributeError:\n        assert call()[0] == 422\n"),
])
def test_review_chained_failures_in_test_code_stay_unattributed(run_generated, source):
    case, = run_generated(source).cases
    assert case.attribution == "unattributed"


def test_review_chained_crash_in_a_test_helper_stays_unattributed(run_generated, tmp_path):
    (tmp_path / "tests").mkdir(exist_ok=True)
    (tmp_path / "tests" / "helpers.py").write_text(
        "def check(value):\n    try:\n        value.get('id')\n    except AttributeError:\n"
        "        {}['missing']\n", encoding="utf-8")
    run = run_generated("import sys\nsys.path.insert(0, 'tests')\nfrom helpers import check\n\n"
                        "def test_generated():\n    check(())\n")
    case, = run.cases
    assert case.attribution == "unattributed"


@pytest.mark.parametrize(("extra", "attribution"), [
    ({"chained": False}, "behavior_assertion"),  # a complete record is trusted
    ({}, "unattributed"),                         # the chained field missing
    ({"chained": 0}, "unattributed"),             # not a bool
])
def test_review_evidence_must_say_whether_it_was_chained(run_generated, monkeypatch, extra, attribution):
    record = {"test_file": GENERATED, "outcome": "failed", "file": GENERATED, "line": 2, "column": 4,
              "assertion": True, "helper_assertion": False, **extra}
    read_json = runner._read_json
    monkeypatch.setattr(runner, "_read_json", lambda path: (
        {f"{GENERATED}::test_generated": record} if path.name == "failure-attribution.json" else read_json(path)
    ))
    case, = run_generated("def test_generated():\n    assert False\n").cases
    assert case.attribution == attribution


@pytest.mark.parametrize("evidence", [None, {"tests/test_generated.py::test_generated": {"file": "../app.py"}}])
def test_missing_or_malformed_evidence_is_inconclusive(run_generated, monkeypatch, evidence):
    read_json = runner._read_json
    monkeypatch.setattr(runner, "_read_json", lambda path: (
        evidence if path.name == "failure-attribution.json" else read_json(path)
    ))
    run = run_generated("def test_generated():\n    assert False\n")

    case, = run.cases
    assert case.attribution == "unattributed"
    found = collect_defects(run, {}, None, None, None)
    assert found.defects == [] and found.errored == [case.nodeid]


def test_generated_setup_error_is_never_a_product_defect(run_generated):
    run = run_generated(
        "import pytest\n\n@pytest.fixture\ndef broken():\n    raise RuntimeError('setup')\n"
        "\ndef test_generated(broken):\n    assert broken\n",
    )
    case, = run.cases
    found = collect_defects(run, {}, None, None, None)
    assert case.outcome == "error" and found.errored == [case.nodeid] and not found.defects


@pytest.mark.parametrize("source", [
    "def test_generated():\n    assert True; raise AssertionError('own code')\n",
    ("def test_generated():\n    try:\n        ().get('id')\n"
     "    except AttributeError:\n        assert False, 'replacement'\n"),
    ("def test_generated():\n    try:\n        ().get('id')\n"
     "    except AttributeError:\n        raise AssertionError('replacement') from None\n"),
])
def test_assertion_error_alone_does_not_establish_behavior_failure(run_generated, source):
    run = run_generated(source)
    case, = run.cases
    found = collect_defects(run, {}, None, None, None)
    assert found.defects == [] and found.errored == [case.nodeid]


def test_missing_generated_rerun_case_cannot_confirm_product_failure(run_generated):
    run = run_generated(
        "from pathlib import Path\n\nmarker = Path('already-ran')\n"
        "if not marker.exists():\n"
        "    def test_generated():\n        marker.touch()\n        assert False\n",
        reruns=1,
    )
    case, = run.cases
    assert case.attribution == "unattributed"
    found = collect_defects(run, {}, None, None, None)
    assert found.defects == [] and found.errored == [case.nodeid]


def test_two_failed_reruns_with_different_attribution_are_flaky(run_generated):
    run = run_generated(
        "from pathlib import Path\n\ndef test_generated():\n"
        "    marker = Path('already-ran')\n"
        "    if not marker.exists():\n        marker.touch()\n        ().get('id')\n"
        "    assert 200 == 422\n",
        reruns=2,
    )
    case, = run.cases
    assert case.outcome == "flaky"
    assert case.reruns == ["failed"] and case.rerun_attributions == ["behavior_assertion"]
    found = collect_defects(run, {}, None, None, None)
    assert not found.defects and found.flaky == [case.nodeid]


@pytest.mark.parametrize("separate_defect", [False, True])
def test_real_pipeline_reports_only_independent_product_defects(make_env, monkeypatch, separate_defect):
    env = make_env("correct", commit_builder_change=False)
    env.cfg.sandbox.allow_unisolated = True
    env.cfg.checks.flaky_reruns = 0
    # The synthetic suite may use loopback. Simulate isolation evidence to exercise verdict
    # precedence even on Windows; the pytest subprocess and attribution are real.
    monkeypatch.setattr(pipeline.Sandbox, "network_isolated", property(lambda self: True))
    source = "# AC1\ndef test_generated():\n    (200, {}).get('id')\n"
    if separate_defect:
        source += "\n# AC2\ndef test_behavior():\n    assert 200 == 422\n"
    monkeypatch.setattr(pipeline, "generate_tests", lambda *args, **kwargs: GenerationResult(
        files=[GeneratedFile(GENERATED, source, ["AC1", "AC2"])], attempts=1,
    ))
    result = pipeline.TesterAgent(env.cfg).run(env.task)

    assert not any(item.type == "generated_tests" for item in result.artifacts)
    if separate_defect:
        assert (result.status, result.errors[0].code) == ("failed", "defects_found")
        defect, = result.outputs.defects
        assert "test_behavior" in defect.description and "test_generated.py::test_generated" not in defect.description
    else:
        assert (result.status, result.errors[0].code) == ("needs_clarification", "inconclusive")
        assert result.outputs.defects == []
        assert "test_errors is error" in result.errors[0].message
