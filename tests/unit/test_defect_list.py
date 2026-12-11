"""S2.3 T2.3.2 and T2.3.3: the flaky rule, the defect list and the report artifacts."""

import json
import shlex
import subprocess
import sys
from dataclasses import replace

import pytest

from tester_agent.contract.models import Artifact, Defect
from tester_agent.execution import PytestRun, TestCase, rerun_failures, settle_outcome
from tester_agent.execution.results import RerunRound
from tester_agent.reporting import (
    CheckRecord,
    DefectList,
    Finding,
    build_summary,
    collect_defects,
    criterion_for,
    decide_verdict,
    reproduction_command,
    status_for_verdict,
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


def test_card_logging_defects_come_after_secrets_and_tell_the_builder_what_to_fix():
    """S4.3: a log call passed a card field (located, no value), then a card number in the
    tests' output (masked, located by the test that wrote it, not by a file)."""
    secrets = {"findings": [{"rule": "aws_access_key", "severity": "critical", "file": "app.py", "line": 9,
                             "masked": "AKIA************MPLE"}]}
    fields = {"findings": [{"rule": "card_field_logged", "severity": "critical", "file": "app.py", "line": 70,
                            "call": "logger.info", "field": "card_number"}]}
    numbers = {"findings": [{"rule": "card_number_in_logs", "severity": "critical", "masked": "4111********1111",
                             "test": "tests/test_api.py::PaymentTests::test_create"}]}
    found = collect_defects(None, {}, None, secrets, None, card_logging=fields, captured_logs=numbers)
    assert [(d.id, d.severity, d.category) for d in found.defects] == [
        ("D1", "critical", "secret"), ("D2", "critical", "secret"), ("D3", "critical", "secret")]
    field, number = (to_contract_defect(d) for d in found.defects[1:])
    assert field == {"id": "D2", "severity": "critical", "file": "app.py", "line": 70, "description":
                     "[secret] Card data logged: logger.info is passed card_number. "
                     "Evidence: log at most the last four digits or a masked copy"}
    assert number == {"id": "D3", "severity": "critical", "description":
                      "[secret] Card number in the program's output while the tests ran. Evidence: masked: "
                      "4111********1111, in the output of tests/test_api.py::PaymentTests::test_create"}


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


# --------------------------------------------------------------------------- re-runs (flaky rule)

class _Reruns:
    """A fake runner: each call re-runs the given tests once with the next scripted outcomes."""

    def __init__(self, *rounds):
        self.rounds, self.calls = list(rounds), []

    def __call__(self, nodeids):
        self.calls.append(list(nodeids))
        outcomes = self.rounds.pop(0)
        return [_case(n, outcomes[n]) for n in nodeids if n in outcomes]


def test_a_failure_rerun_with_the_same_result_stays_a_failure():
    reruns = _Reruns({"t::a": "failed"}, {"t::a": "failed"})
    (case,) = rerun_failures(_run(_case("t::a")), reruns, 2).cases
    assert (case.outcome, case.reruns, reruns.calls) == ("failed", ["failed", "failed"], [["t::a"], ["t::a"]])


def test_partial_budget_skip_preserves_completed_and_missing_rerun_evidence():
    changed, missing, skipped = (replace(_case(node), attribution="behavior_assertion")
                                 for node in ("t::changed", "t::missing", "t::skipped"))
    rounds = iter([
        RerunRound([changed, missing, skipped]),
        RerunRound([replace(changed, attribution="test_code")], budget_skipped=[skipped.nodeid]),
    ])
    run = rerun_failures(_run(changed, missing, skipped), lambda _: next(rounds), 2)
    assert [(case.outcome, case.attribution, case.rerun_attributions) for case in run.cases] == [
        ("flaky", "behavior_assertion", ["behavior_assertion", "test_code"]),
        ("failed", "unattributed", ["behavior_assertion"]),
        ("failed", "behavior_assertion", ["behavior_assertion"]),
    ]


def test_a_failure_that_passes_on_a_rerun_is_flaky_and_not_rerun_again():
    reruns = _Reruns({"t::a": "passed", "t::b": "failed"}, {"t::b": "failed"})
    a, b = rerun_failures(_run(_case("t::a"), _case("t::b")), reruns, 2).cases
    assert (a.outcome, a.reruns) == ("flaky", ["passed"])
    assert (b.outcome, b.reruns) == ("failed", ["failed", "failed"])
    assert reruns.calls == [["t::a", "t::b"], ["t::b"]]


def test_only_failed_and_errored_tests_are_rerun():
    reruns = _Reruns({"t::e": "passed"})
    run = _run(_case("t::ok", "passed"), _case("t::s", "skipped"), _case("t::e", "error"))
    ok, skipped, errored = rerun_failures(run, reruns, 1).cases
    assert reruns.calls == [["t::e"]]
    assert (ok.outcome, skipped.outcome, errored.outcome, errored.reruns) == ("passed", "skipped", "flaky", ["passed"])


def test_no_reruns_configured_or_nothing_failed_runs_nothing():
    reruns = _Reruns()
    assert rerun_failures(_run(_case()), reruns, 0).cases == [_case()]
    assert rerun_failures(_run(_case(outcome="passed")), reruns, 2).cases == [_case(outcome="passed")]
    assert reruns.calls == []


def test_a_test_missing_from_a_rerun_gains_no_rerun():
    """A re-run that timed out or broke collection is no evidence: the failure stands."""
    reruns = _Reruns({}, {"t::a": "failed"})
    (case,) = rerun_failures(_run(_case("t::a")), reruns, 2).cases
    assert (case.outcome, case.reruns, len(reruns.calls)) == ("failed", ["failed"], 2)


def test_rerun_results_for_other_tests_are_ignored():
    reruns = lambda nodeids: [_case("t::other", "passed"), _case("t::a", "failed"), _case("t::a", "passed")]
    (case,) = rerun_failures(_run(_case("t::a")), reruns, 1).cases
    assert (case.outcome, case.reruns) == ("failed", ["failed"])  # the first report of t::a counts


@pytest.mark.parametrize("times", [-1, 1.0, True, "2", None])
def test_rerun_count_must_be_a_whole_number(times):
    with pytest.raises(ValueError, match="times"):
        rerun_failures(_run(_case()), _Reruns(), times)


def test_a_run_is_not_rerun_twice():
    with pytest.raises(ValueError, match="already re-run"):
        rerun_failures(_run(_case(reruns=["failed"])), _Reruns(), 1)


def test_settled_reruns_flow_into_the_defect_list():
    run = rerun_failures(_run(_case("t::a"), _case("t::b")), _Reruns({"t::a": "passed", "t::b": "failed"}), 1)
    found = collect_defects(run, {}, None, None, None)
    assert found.flaky == ["t::a"] and [d.title for d in found.defects] == ["Test fails: t::b"]


# --------------------------------------------------------------------------- summary

GREEN_CHECKS = [CheckRecord("pytest", "passed", True), CheckRecord("secret_scan", "passed", True)]


def test_summary_lists_flaky_and_errored_tests_apart_from_defects():
    run = _run(_case("t::bad"), _case("t::f", "flaky", reruns=["passed"]), _case("t::e", "error"),
               _case("t::ok", "passed"), _case("t::ok2", "passed"), _case("t::s", "skipped"))
    found = collect_defects(run, {}, None, None, None)
    summary = build_summary("fail", ["1 blocking defect: D1 (high)"], run=run, found=found, coverage=0.75,
                            checks=[*GREEN_CHECKS, CheckRecord("mutation", "not_run", False)])
    assert summary == (
        "Verdict fail: 1 blocking defect: D1 (high). "
        "6 tests run: 2 passed, 1 failed, 1 errored, 1 skipped, 1 flaky. "
        "Flaky, not defects (re-runs ended differently): t::f. "
        "Errored, not defects (setup or collection broke): t::e. "
        "Changed-line coverage 75 %. Defects: 1 functional. "
        "Checks: pytest passed, secret_scan passed, mutation not run."
    )


def test_summary_when_nothing_ran_or_was_measured():
    summary = build_summary("inconclusive", ["no required check was recorded"], run=None,
                            found=collect_defects(None, {}, None, None, None), coverage=None, checks=[])
    assert summary == ("Verdict inconclusive: no required check was recorded. Tests did not run. "
                       "Changed-line coverage not measured. Defects: none. Checks: none recorded.")


def test_summary_counts_one_test_and_treats_nan_coverage_as_not_measured():
    run = _run(_case(outcome="passed"))
    summary = build_summary("pass", ["every required check ran and passed"], run=run,
                            found=collect_defects(run, {}, None, None, None), coverage=float("nan"), checks=GREEN_CHECKS)
    assert "1 test run: 1 passed, 0 failed, 0 errored, 0 skipped, 0 flaky." in summary
    assert "Changed-line coverage not measured." in summary


def test_summary_shortens_long_lists_and_counts_defects_by_category():
    flaky = [f"t::f{i}" for i in range(7)]
    secrets = {"findings": [{"rule": "k", "severity": "critical", "file": "a.py", "line": 1}] * 2}
    found = collect_defects(_run(_case()), {}, None, secrets, None)
    found = DefectList(found.defects, flaky, [])
    summary = build_summary("fail", ["x"], run=None, found=found, coverage=1.0, checks=GREEN_CHECKS)
    assert "t::f0, t::f1, t::f2, t::f3, t::f4 and 2 more." in summary
    assert "Defects: 1 functional, 2 secret." in summary
    assert "Changed-line coverage 100 %." in summary


def test_summary_is_never_blank_and_refuses_an_unknown_verdict():
    found = collect_defects(None, {}, None, None, None)
    assert build_summary("pass", [], run=None, found=found, coverage=1.0, checks=[]).startswith(
        "Verdict pass: no reason recorded.")
    with pytest.raises(ValueError, match="unknown verdict"):
        build_summary("passed", [], run=None, found=found, coverage=1.0, checks=[])


@pytest.mark.parametrize(("count", "tail"), [(5, "t::f3, t::f4."), (6, "t::f3, t::f4 and 1 more."), (12, "t::f3, t::f4 and 7 more.")])
def test_summary_lists_up_to_five_names_then_counts_the_rest(count, tail):
    found = DefectList([], [f"t::f{i}" for i in range(count)], [])
    summary = build_summary("inconclusive", ["x"], run=None, found=found, coverage=1.0, checks=GREEN_CHECKS)
    assert f"(re-runs ended differently): t::f0, t::f1, t::f2, {tail}" in summary


def test_summary_of_a_run_with_no_tests_says_so():
    summary = build_summary("inconclusive", ["x"], run=_run(), found=DefectList([], [], []), coverage=None,
                            checks=GREEN_CHECKS)
    assert "0 tests run: 0 passed, 0 failed, 0 errored, 0 skipped, 0 flaky." in summary


# --------------------------------------------------------------------------- L2: NP-102

# NP-102 AC1: a retry with the same idempotency key and body returns the original payment and
# creates no new one. A race can create a duplicate payment only sometimes, so its test fails
# on one run and passes on a re-run: a flaky outcome.
NP102_RETRY = "tests/test_np102_idempotency_generated.py::IdempotencyTests::test_concurrent_retries_create_one_payment"
NP102_CONFLICT = "tests/test_np102_idempotency_generated.py::IdempotencyTests::test_reused_key_with_new_body_returns_409"
NP102_MAP = {NP102_RETRY: ["AC1"], NP102_CONFLICT: ["AC2"]}


def _np102_duplicate_payment_only_sometimes():
    run = _run(_case(NP102_RETRY, "flaky", "AssertionError: 2 payments created for one idempotency key",
                     "tests/test_np102_idempotency_generated.py", 12, reruns=["passed"]),
               _case(NP102_CONFLICT, "passed"))
    return run, collect_defects(run, NP102_MAP, None, None, None)


def test_an_intermittent_duplicate_payment_goes_to_a_human_never_passes():
    """L2: on NP-102 an intermittent duplicate payment is for human review, not a flaky test to
    ignore. The Tester never passes it, and never sends it to the Builder as a defect it could
    "fix" by retrying: the verdict is inconclusive, which Team 4 routes to a human."""
    _, found = _np102_duplicate_payment_only_sometimes()
    verdict, reasons = decide_verdict(GREEN_CHECKS, found.defects, 1.0, 0.8, len(found.flaky), [])

    assert found.defects == [] and found.flaky == [NP102_RETRY]
    assert verdict == "inconclusive" and "1 flaky test" in reasons
    assert status_for_verdict(verdict) == "needs_clarification"


def test_an_intermittent_duplicate_payment_names_its_criterion():
    run, found = _np102_duplicate_payment_only_sometimes()
    summary = build_summary("inconclusive", ["1 flaky test"], run=run, found=found, coverage=1.0,
                            checks=GREEN_CHECKS)

    assert found.flaky_criteria == {NP102_RETRY: "AC1"}
    assert f"Flaky, not defects (re-runs ended differently): {NP102_RETRY} (AC1)." in summary


def test_the_defect_list_report_keeps_the_flaky_tests_criteria(tmp_path):
    run, found = _np102_duplicate_payment_only_sometimes()
    write_reports(tmp_path, "run-1", "t-1", verdict="inconclusive", reasons=["1 flaky test"],
                  run=run, found=found, checks=GREEN_CHECKS)
    report = json.loads((tmp_path / "run-1/t-1/defects.json").read_text(encoding="utf-8"))

    assert report["flaky"] == [NP102_RETRY] and report["flaky_criteria"] == {NP102_RETRY: "AC1"}
    assert report["defects"] == []


def test_a_flaky_test_without_a_known_criterion_is_listed_by_name_only():
    run = _run(_case("t::f", "flaky", "boom", reruns=["passed"]))
    found = collect_defects(run, {}, None, None, None)
    assert found.flaky_criteria == {}
    assert "re-runs ended differently): t::f." in build_summary(
        "inconclusive", ["1 flaky test"], run=run, found=found, coverage=None, checks=GREEN_CHECKS)
