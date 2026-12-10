"""S2.3 T2.3.2 and T2.3.3: the flaky rule, the defect list and the report artifacts."""

import json
import shlex
import subprocess
import sys

import pytest

from tester_agent.contract.models import Artifact, Defect
from tester_agent.execution import PytestRun, TestCase, settle_outcome
from tester_agent.reporting import (
    Finding,
    collect_defects,
    criterion_for,
    reproduction_command,
    to_contract_defect,
    write_reports,
)
from tester_agent.tools import CommandResult


def _run(*cases):
    return PytestRun(["pytest"], CommandResult(["pytest"], 1, "", "", 0.1), list(cases), None)


def _case(nodeid="tests/t.py::test_a", outcome="failed", message="boom", file="tests/t.py", line=3, reruns=()):
    return TestCase(nodeid, outcome, message, file, line, list(reruns))


# --------------------------------------------------------------------------- flaky rule

@pytest.mark.parametrize(("first", "reruns", "expected"), [
    ("failed", [], "failed"),
    ("failed", ["failed", "failed"], "failed"),
    ("failed", ["passed"], "flaky"),
    ("failed", ["failed", "passed"], "flaky"),
    ("error", ["error"], "error"),
    ("error", ["passed"], "flaky"),
    ("failed", ["error"], "flaky"),
    ("passed", [], "passed"),
    ("skipped", [], "skipped"),
])
def test_flaky_only_when_reruns_differ(first, reruns, expected):
    assert settle_outcome(first, reruns) == expected


@pytest.mark.parametrize(("first", "reruns"), [
    ("passed", ["passed"]),     # only a failing test is re-run
    ("flaky", []),              # flaky is a conclusion, never a pytest outcome
    ("failed", ["flaky"]),
    ("Failed", []),
    ("failed", ["xpassed"]),
])
def test_settle_outcome_refuses_what_pytest_cannot_report(first, reruns):
    with pytest.raises(ValueError):
        settle_outcome(first, reruns)


@pytest.mark.parametrize(("outcome", "reruns"), [("pass", []), ("failed", ["Passed"])])
def test_unknown_test_outcome_is_a_tester_bug(outcome, reruns):
    with pytest.raises(ValueError, match="unknown test outcome"):
        _case(outcome=outcome, reruns=reruns)


def test_test_case_is_not_collected_by_pytest():
    assert TestCase.__test__ is False


# --------------------------------------------------------------------------- criteria

def test_criterion_comes_from_the_test_before_its_file_or_message():
    mapping = {"tests/g.py": ["AC1"], "tests/g.py::test_a": ["AC2"]}
    assert criterion_for("tests/g.py::test_a", mapping, "AC3 violated") == "AC2"
    assert criterion_for("tests/g.py::test_b", mapping, "AC3 violated") == "AC1"
    assert criterion_for("tests/h.py::test_c", mapping, "boom") is None
    assert criterion_for("tests/h.py::test_c", mapping, "") is None
    assert criterion_for("tests/h.py::test_c", mapping, None) is None


def test_an_empty_entry_falls_back_to_the_message():
    assert criterion_for("tests/g.py::test_a", {"tests/g.py::test_a": []}, "see AC4 and AC5") == "AC4"


# --------------------------------------------------------------------------- defect list

def test_failing_test_becomes_a_high_functional_defect_traced_to_its_criterion():
    found = collect_defects(_run(_case(nodeid="tests/g.py::test_exact[0.30]", message="AssertionError: 0.30",
                                       file="tests/g.py", line=12)),
                            {"tests/g.py::test_exact": ["AC2"]}, None, None, None)
    (d,) = found.defects
    assert (d.id, d.severity, d.category, d.criterion, d.location) == ("D1", "high", "functional", "AC2", "tests/g.py:12")
    assert d.title == "Test fails: tests/g.py::test_exact[0.30]" and d.evidence == "AssertionError: 0.30"


def test_flaky_errored_passed_and_skipped_tests_are_not_defects():
    found = collect_defects(_run(_case("tests/t.py::test_f", "flaky", reruns=["passed"]),
                                 _case("tests/t.py::test_e", "error"),
                                 _case("tests/t.py::test_p", "passed"),
                                 _case("tests/t.py::test_s", "skipped")), {}, None, None, None)
    assert found.defects == []
    assert found.flaky == ["tests/t.py::test_f"] and found.errored == ["tests/t.py::test_e"]


def test_no_run_means_no_test_defects():
    found = collect_defects(None, {}, None, None, None)
    assert (found.defects, found.flaky, found.errored) == ([], [], [])


def test_defect_ids_run_across_tests_bandit_and_secrets():
    static = {"findings": [{"rule": "B602", "severity": "high", "confidence": "high", "file": "app.py", "line": 4}]}
    secrets = {"findings": [{"rule": "aws_access_key", "severity": "critical", "file": "app.py", "line": 9,
                             "masked": "AKIA************MPLE"}]}
    found = collect_defects(_run(_case()), {}, static, secrets, None)
    assert [(d.id, d.category) for d in found.defects] == [("D1", "functional"), ("D2", "security"), ("D3", "secret")]


def test_classified_bandit_findings_count_only_when_blocking():
    static = {"findings": [
        {"rule": "B105", "severity": "medium", "confidence": "high", "file": "app.py", "line": 2, "blocking": True},
        {"rule": "B105", "severity": "medium", "confidence": "high", "file": "app.py", "line": 30, "blocking": False},
        {"rule": "B101", "severity": "low", "confidence": "high", "file": "app.py", "line": 5, "blocking": False},
    ]}
    found = collect_defects(None, {}, static, None, None)
    assert [d.location for d in found.defects] == ["app.py:2"]
    assert found.defects[0].title == "Bandit B105: B105" and "high confidence" in found.defects[0].evidence


def test_a_finding_in_a_sensitive_file_has_no_location():
    static = {"findings": [{"rule": "B602", "severity": "high", "confidence": "high", "file": None, "line": 4}]}
    assert collect_defects(None, {}, static, None, None).defects[0].location is None


def test_secret_defects_carry_only_the_masked_value():
    secrets = {"findings": [{"rule": "payment_card_number", "severity": "critical", "file": "app.py", "line": 9,
                             "masked": "4111********1111"}]}
    (d,) = collect_defects(None, {}, None, secrets, None).defects
    assert "4111********1111" in d.evidence and "4111111111111111" not in to_contract_defect(d)["description"]


def test_long_failure_messages_are_cut():
    (d,) = collect_defects(_run(_case(message="x" * 5000)), {}, None, None, None).defects
    assert len(d.evidence) == 500


def test_mutation_results_are_refused_until_s3_1():
    with pytest.raises(ValueError, match="S3.1"):
        collect_defects(None, {}, None, None, {"findings": []})


# --------------------------------------------------------------------------- contract defects

def test_contract_defects_pass_our_strict_contract_model():
    static = {"findings": [{"rule": "B602", "severity": "high", "confidence": "high", "file": None, "line": 4}]}
    found = collect_defects(_run(_case(message="")), {"tests/t.py::test_a": ["AC1"]}, static, None, None)
    for finding in found.defects:
        Defect.model_validate(to_contract_defect(finding))
    assert to_contract_defect(found.defects[0])["description"].startswith("[functional][AC1] Test fails")
    assert to_contract_defect(found.defects[1])["description"].startswith("[security] Bandit B602")


@pytest.mark.parametrize(("location", "file", "line"), [
    ("app.py", "app.py", None),
    ("src/app.py:0", "src/app.py:0", None),
    ("src/app.py:x", "src/app.py:x", None),
    ("src/app.py:7", "src/app.py", 7),
])
def test_location_without_a_valid_line_keeps_only_the_file(location, file, line):
    defect = to_contract_defect(Finding("D1", "high", "functional", "t", None, location, "e"))
    assert defect["file"] == file and defect.get("line") == line
    Defect.model_validate(defect)


# --------------------------------------------------------------------------- artifacts (T2.3.3)

def _write(tmp_path, run, found, coverage=None, run_id="run-1", task_id="t-1"):
    return write_reports(tmp_path, run_id, task_id, run=run, found=found, verdict="fail",
                         reasons=["1 blocking defect: D1 (high)"], coverage=coverage)


def test_failing_test_has_reproduction_command(tmp_path):
    run = _run(_case("tests/t.py::test_bad", "failed"), _case("tests/t.py::test_f", "flaky", reruns=["passed"]),
               _case("tests/t.py::test_ok", "passed", message=""))
    _write(tmp_path, run, collect_defects(run, {}, None, None, None))
    tests = {t["nodeid"]: t for t in json.loads((tmp_path / "run-1/t-1/test_report.json").read_text())["tests"]}
    assert tests["tests/t.py::test_bad"]["reproduce"] == "python -m pytest tests/t.py::test_bad"
    assert "reproduce" in tests["tests/t.py::test_f"]
    assert "reproduce" not in tests["tests/t.py::test_ok"] and "message" not in tests["tests/t.py::test_ok"]


def test_reproduction_command_runs_exactly_that_test(tmp_path):
    (tmp_path / "test_param.py").write_text(
        "import pytest\n\n@pytest.mark.parametrize('x', ['a b', 'c'])\ndef test_p(x):\n    assert x\n")
    argv = shlex.split(reproduction_command("test_param.py::test_p[a b]"))
    assert argv[:3] == ["python", "-m", "pytest"]
    done = subprocess.run([sys.executable, *argv[1:], "-q", "-p", "no:cacheprovider"], cwd=tmp_path,
                          capture_output=True, text=True, timeout=60, check=False)
    assert done.returncode == 0 and "1 passed" in done.stdout


def test_report_files_and_uris(tmp_path):
    run = _run(_case())
    found = collect_defects(run, {}, None, None, None)
    artifacts = _write(tmp_path, run, found, coverage={"changed_line_coverage": 0.75, "gaps": {"app.py": [9]}})
    assert artifacts == [{"type": "test_report", "uri": "run-1/t-1/test_report.json"},
                         {"type": "defect_list", "uri": "run-1/t-1/defects.json"},
                         {"type": "coverage_report", "uri": "run-1/t-1/coverage.json"}]
    for artifact in artifacts:
        Artifact.model_validate(artifact)
    report = json.loads((tmp_path / "run-1/t-1/test_report.json").read_text())
    assert (report["verdict"], report["tests_run"], report["counts"]) == ("fail", 1, {"failed": 1})
    defects = json.loads((tmp_path / "run-1/t-1/defects.json").read_text())
    assert defects["defects"] == [to_contract_defect(f) for f in found.defects]
    assert json.loads((tmp_path / "run-1/t-1/coverage.json").read_text())["changed_line_coverage"] == 0.75


def test_no_coverage_file_when_nothing_was_measured(tmp_path):
    artifacts = _write(tmp_path, None, collect_defects(None, {}, None, None, None))
    assert [a["type"] for a in artifacts] == ["test_report", "defect_list"]
    assert not (tmp_path / "run-1/t-1/coverage.json").exists()
    assert json.loads((tmp_path / "run-1/t-1/test_report.json").read_text())["tests_run"] == 0


@pytest.mark.parametrize(("run_id", "task_id"), [("..", "t-1"), ("run-1", ".."), ("a/b", "t-1"), ("", "t-1"),
                                                 ("run-1", "")])
def test_ids_cannot_lead_outside_artifacts_dir(tmp_path, run_id, task_id):
    with pytest.raises(ValueError, match="single folder names"):
        _write(tmp_path / "art", None, collect_defects(None, {}, None, None, None), run_id=run_id, task_id=task_id)


# --------------------------------------------------------------------------- mutation-test kills

def _fresh(*words):
    """Strings as a parser makes them: equal to the literals but not the same objects, so a
    comparison written with ``is`` instead of ``==`` would fail."""
    return json.loads(json.dumps(list(words)))


def test_a_test_naming_several_criteria_is_traced_to_the_first():
    assert criterion_for("tests/g.py::test_a", {"tests/g.py::test_a": ["AC2", "AC5"]}, "") == "AC2"


def test_parsed_outcomes_and_severities_are_compared_by_value():
    failed, error, flaky, passed = _fresh("failed", "error", "flaky", "passed")
    assert settle_outcome(failed, _fresh("failed")) == "failed"
    run = _run(_case("tests/t.py::test_x", failed), _case("tests/t.py::test_e", error),
               _case("tests/t.py::test_f", flaky, reruns=[passed]))
    (low,) = _fresh("low")
    static = {"findings": [{"rule": "B101", "severity": low, "file": "app.py", "line": 5}]}
    found = collect_defects(run, {}, static, None, None)
    assert [d.title for d in found.defects] == ["Test fails: tests/t.py::test_x"]
    assert (found.errored, found.flaky) == (["tests/t.py::test_e"], ["tests/t.py::test_f"])


def test_a_low_bandit_finding_does_not_hide_the_ones_after_it():
    static = {"findings": [{"rule": "B101", "severity": "low", "file": "app.py", "line": 5},
                           {"rule": "B602", "severity": "high", "file": "app.py", "line": 8}]}
    assert [d.location for d in collect_defects(None, {}, static, None, None).defects] == ["app.py:8"]


@pytest.mark.parametrize(("line", "location"), [(1, "app.py:1"), (0, "app.py"), (None, "app.py")])
def test_line_one_is_a_line_and_zero_or_missing_is_not(line, location):
    secrets = {"findings": [{"rule": "token", "severity": "critical", "file": "app.py", "line": line}]}
    (d,) = collect_defects(None, {}, None, secrets, None).defects
    assert d.location == location
    assert to_contract_defect(d).get("line") == (1 if line == 1 else None)


def test_report_version_counts_and_rewrite(tmp_path):
    run = _run(_case("tests/t.py::test_a"), _case("tests/t.py::test_b"), _case("tests/t.py::test_c"))
    found = collect_defects(run, {}, None, None, None)
    _write(tmp_path, run, found)
    _write(tmp_path, run, found)  # a re-run of the same task overwrites its reports
    report = json.loads((tmp_path / "run-1/t-1/test_report.json").read_text())
    assert (report["report_version"], report["counts"]) == (1, {"failed": 3})
    assert json.loads((tmp_path / "run-1/t-1/defects.json").read_text())["report_version"] == 1
