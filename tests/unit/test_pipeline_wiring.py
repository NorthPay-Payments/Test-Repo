"""S2.4 (T2.4.1): the stages after test generation, wired in pipeline.py.

The sandboxed pytest run is replaced by a canned one (``fake_test_run`` in conftest), so these
tests check the wiring the same way on every platform: changed lines from git, coverage, Bandit,
the secret scanner, defects, the verdict, report files and the result. The real run on NP-101
is in tests/contract/test_np101_end_to_end.py (Linux with a network-isolated sandbox).
"""

from __future__ import annotations

import json

import pytest

from tester_agent import pipeline
from tester_agent.execution.diffparse import DiffError
from tester_agent.guardrails.scope import ScopeViolation
from tester_agent.pipeline import TesterAgent, _check_record, _criteria_map
from tester_agent.reporting import CheckRecord
from tests.conftest import git

GENERATED = "tests/test_np101_refunds_generated.py"
CLASS = f"{GENERATED}::RefundCriteriaTests::"
PASSING = [
    ("tests/test_api.py::PaymentTests::test_create_and_capture", "passed"),
    (CLASS + "test_refund_one_cent_above_captured_returns_422", "passed"),
    (CLASS + "test_refund_exactly_remaining_balance_is_accepted", "passed"),
    (CLASS + "test_zero_refund_returns_422", "passed"),
]
ALL_LINES = {"files": {"app.py": {"executed_lines": list(range(1, 400)), "missing_lines": []}}}


@pytest.fixture
def env(make_env):
    """The correct NP-101 change as Team 4 hands it over: uncommitted on top of base_commit."""
    return make_env("correct", commit_builder_change=False)


def _run(env, **kwargs):
    return TesterAgent(env.cfg, **kwargs).run(env.envelope())


def _report(env, result, kind):
    uri = next(a.uri for a in result.artifacts if a.type == kind)
    return json.loads((env.cfg.artifacts.root / uri).read_text(encoding="utf-8"))


def _checks(env, result):
    return {c["name"]: c for c in _report(env, result, "test_report")["checks"]}


def test_passing_tests_with_covered_changes_succeed(env, fake_test_run):
    given = fake_test_run(PASSING, ALL_LINES)
    result = _run(env)

    assert result.status == "succeeded", result.outputs.summary
    assert result.errors == [] and result.outputs.defects == []
    assert result.outputs.tests_run == len(PASSING)
    assert [f.path for f in given] == [GENERATED]  # the generated tests went to the sandbox
    # ADR-0007 / issue #65: after a pass, the generated tests go to Team 4 as a patch.
    assert [a.type for a in result.artifacts] == ["test_report", "defect_list", "coverage_report", "generated_tests"]
    assert _report(env, result, "coverage_report")["changed_lines_percent"] == 100.0
    checks = _checks(env, result)
    assert {name: c["status"] for name, c in checks.items()} == {
        "sandbox_isolation": "passed", "pytest": "passed", "static_analysis": "passed",
        "secret_scan": "passed", "card_logging": "passed", "runtime_log_scan": "passed",
        "mutation": "not_run",
    }
    assert checks["mutation"]["required"] is False
    assert result.outputs.summary.startswith("Generated 6 test(s) in 1 file(s) covering AC1, AC2, AC3")
    assert "Verdict pass" in result.outputs.summary and "4 tests run" in result.outputs.summary


def test_the_workspace_is_never_changed(env, fake_test_run):
    fake_test_run(PASSING, ALL_LINES)
    before = env.status()
    head = env.head()
    _run(env)
    assert env.status() == before and env.head() == head


def test_a_failing_generated_test_is_a_defect_traced_to_its_criterion(env, fake_test_run):
    failing = CLASS + "test_refund_exactly_remaining_balance_is_accepted"
    fake_test_run([(n, "failed" if n == failing else o) for n, o in PASSING], ALL_LINES)
    result = _run(env)

    assert result.status == "failed" and result.errors[0].code == "defects_found"
    defect, = result.outputs.defects
    assert defect.severity == "high"
    assert defect.description.startswith(f"[functional][AC2] Test fails: {failing}")
    assert (defect.file, defect.line) == (GENERATED, 3)
    assert _report(env, result, "defect_list")["defects"][0]["id"] == defect.id


def test_an_errored_test_is_inconclusive_and_not_a_defect(env, fake_test_run):
    errored = CLASS + "test_refund_one_cent_above_captured_returns_422"
    fake_test_run([(n, "error" if n == errored else o) for n, o in PASSING], ALL_LINES)
    result = _run(env)

    assert result.status == "needs_clarification" and result.errors[0].code == "inconclusive"
    assert result.outputs.defects == []
    assert "required check test_errors is error: 1 test(s) errored" in result.errors[0].message
    assert _report(env, result, "defect_list")["errored"] == [errored]


def test_a_flaky_test_is_inconclusive_and_not_a_defect(env, fake_test_run):
    flaky = CLASS + "test_refund_one_cent_above_captured_returns_422"
    fake_test_run([(n, "flaky" if n == flaky else o) for n, o in PASSING], ALL_LINES)
    result = _run(env)

    assert result.status == "needs_clarification" and result.outputs.defects == []
    assert "1 flaky test" in result.errors[0].message
    # L2: the human Team 4 asks sees which criterion failed only sometimes.
    assert f"{flaky} (AC1)." in result.outputs.summary
    assert _report(env, result, "defect_list")["flaky_criteria"] == {flaky: "AC1"}


def test_a_run_without_network_isolation_is_never_a_pass(env, fake_test_run):
    fake_test_run(PASSING, ALL_LINES, isolated=False)
    result = _run(env)

    assert result.status == "needs_clarification"
    assert "required check sandbox_isolation is not_run" in result.errors[0].message


def test_low_changed_line_coverage_is_inconclusive(env, fake_test_run):
    fake_test_run(PASSING, {"files": {"app.py": {"executed_lines": [], "missing_lines": list(range(1, 400))}}})
    result = _run(env)

    assert result.status == "needs_clarification"
    assert "changed-line coverage 0 % is below 80 %" in result.errors[0].message
    assert _report(env, result, "coverage_report")["missed_lines"]["app.py"]


def test_unmeasured_coverage_writes_no_coverage_report(env, fake_test_run):
    fake_test_run(PASSING, None)
    result = _run(env)

    assert result.status == "needs_clarification"
    assert "changed-line coverage not measured" in result.errors[0].message
    assert "coverage_report" not in {a.type for a in result.artifacts}


def test_unreadable_changes_are_an_error_not_a_pass(env, fake_test_run, monkeypatch):
    def broken(repo, base):
        raise DiffError("git diff failed")

    monkeypatch.setattr(pipeline, "workspace_changes", broken)
    fake_test_run(PASSING, ALL_LINES)
    result = _run(env)

    assert result.status == "needs_clarification"
    for reason in ("required check change_scope is error", "required check static_analysis is not_run",
                   "required check secret_scan is not_run", "required check card_logging is not_run",
                   "changed-line coverage not measured"):
        assert reason in result.errors[0].message


def test_a_secret_on_an_added_line_is_a_masked_defect(env, fake_test_run):
    """A file the prompt never sees (a secret in app.py's API shape is stopped earlier, #45)."""
    card = "4111 1111 1111 1111"
    (env.repo / "notes").mkdir()
    (env.repo / "notes" / "refunds.txt").write_text(f"Refund test card: {card}\n", encoding="utf-8")
    fake_test_run(PASSING, ALL_LINES)
    result = _run(env)

    assert result.status == "failed" and result.errors[0].code == "defects_found"
    secret = [d for d in result.outputs.defects if d.description.startswith("[secret]")]
    assert len(secret) == 1 and (secret[0].file, secret[0].line) == ("notes/refunds.txt", 1)
    assert secret[0].severity in ("high", "critical")
    text = json.dumps(result.to_dict()) + (env.cfg.artifacts.root / result.run_id).joinpath(
        result.task_id, "defects.json").read_text(encoding="utf-8")
    assert card not in text and card.replace(" ", "") not in text


def test_a_bandit_finding_on_an_added_line_is_a_defect(env, fake_test_run, monkeypatch):
    seen = {}

    def bandit(repo, files, added):
        seen.update(files=files, added=added)
        return {"status": "findings", "findings": [{"rule": "B602", "severity": "high", "confidence": "high",
                                                    "file": "app.py", "line": 7, "blocking": True}]}

    monkeypatch.setattr(pipeline, "classify_bandit", bandit)
    fake_test_run(PASSING, ALL_LINES)
    result = _run(env)

    assert "app.py" in seen["files"] and seen["added"]["app.py"]
    assert result.status == "failed"
    defect, = result.outputs.defects
    assert defect.description.startswith("[security] Bandit B602") and (defect.file, defect.line) == ("app.py", 7)


def test_bandit_is_given_every_changed_python_file_with_its_added_lines(env, fake_test_run, monkeypatch):
    seen = {}
    monkeypatch.setattr(pipeline, "classify_bandit",
                        lambda repo, files, added: seen.update(files=files, added=added) or {"status": "passed",
                                                                                             "findings": []})
    (env.repo / "legacy.py").write_text("OLD = 1\n", encoding="utf-8")
    git(env.repo, "add", "legacy.py")
    git(env.repo, "-c", "user.name=t", "-c", "user.email=t@example.test", "commit", "-qm", "legacy", "--", "legacy.py")
    env.cfg.repository.base_commit = env.head()
    (env.repo / "legacy.py").unlink()  # a deleted Python file has nothing to scan
    (env.repo / "notes.txt").write_text("not python\n", encoding="utf-8")  # changed, not Python
    fake_test_run(PASSING, ALL_LINES)
    _run(env)
    assert sorted(seen["files"]) == ["app.py", "tests/test_refunds.py"]
    assert set(seen["added"]) == set(seen["files"])
    assert all(isinstance(lines, set) and lines for lines in seen["added"].values())


# ------------------------------------------------------------------------- S4.3 (RT-1)


def _written(env, result) -> str:
    """The result and every file the run wrote, as text: where a card number must never be."""
    folder = env.cfg.artifacts.root / result.run_id / result.task_id
    return json.dumps(result.to_dict()) + "".join(
        path.read_text(encoding="utf-8") for path in sorted(folder.iterdir()) if path.is_file())


def test_card_number_in_captured_logs_fails(env, fake_test_run):
    """T4.3.2: a card number the program logged while the tests ran is a critical defect with the
    number masked, so the change fails although nothing in the diff holds a number."""
    card = "4111111111111111"
    fake_test_run(PASSING, ALL_LINES, captured=[
        ("tests/test_api.py::PaymentTests::test_create_and_capture",
         f"INFO     payments:app.py:70 Charging card {card} for 40.0 USD\n")])
    result = _run(env)

    assert result.status == "failed" and result.errors[0].code == "defects_found"
    defect, = result.outputs.defects
    assert defect.severity == "critical" and defect.file is None
    assert defect.description.startswith("[secret] Card number in the program's output")
    assert "4111********1111" in defect.description and "test_create_and_capture" in defect.description
    assert _checks(env, result)["runtime_log_scan"]["status"] == "findings"
    assert card not in _written(env, result)


def test_output_that_could_not_be_read_is_never_a_pass(env, fake_test_run):
    fake_test_run(PASSING, ALL_LINES, captured=None)
    result = _run(env)

    assert result.status == "needs_clarification"
    assert "required check runtime_log_scan is not_run: no_captured_output" in result.errors[0].message


def test_a_card_field_logged_on_an_added_line_is_a_defect(env, fake_test_run):
    """T4.3.1: the rule reads the changed files in the workspace; no number is in the change."""
    app = env.repo / "app.py"
    source = app.read_text(encoding="utf-8")
    app.write_text(source + '\n\ndef audit(card_number):\n    print("audit", card_number)\n', encoding="utf-8")
    fake_test_run(PASSING, ALL_LINES)
    result = _run(env)

    assert result.status == "failed" and result.errors[0].code == "defects_found"
    defect, = result.outputs.defects
    assert (defect.file, defect.line, defect.severity) == ("app.py", source.count("\n") + 4, "critical")
    assert defect.description.startswith("[secret] Card data logged: print is passed card_number")
    assert _checks(env, result)["card_logging"]["status"] == "findings"


def test_the_card_logging_rule_runs_with_the_scans_before_the_tests(env, sandbox_off, monkeypatch):
    """S0.8 runs the scans before the test run, and a run stopped there says they ran; the
    runtime log scan needs the run's output, so it comes after."""
    seen = []
    monkeypatch.setattr(pipeline.card_logging, "scan_changes",
                        lambda repo, added: seen.append(sorted(added)) or {"status": "passed", "findings": []})
    result = _run(env)

    assert result.status == "blocked_by_guardrail"
    assert seen == [["app.py", "tests/test_refunds.py"]]
    assert "the card-logging rule ran" in result.outputs.summary


def test_the_tests_step_logs_the_pytest_outcome_not_isolation(env, fake_test_run):
    failing = CLASS + "test_refund_exactly_remaining_balance_is_accepted"
    fake_test_run([(n, "failed" if n == failing else o) for n, o in PASSING], ALL_LINES)
    task = env.envelope()
    TesterAgent(env.cfg).run(task)
    log = env.cfg.artifacts.root / task.run_id / task.task_id / "steps.jsonl"
    steps = {e["step"]: e["outcome"] for e in map(json.loads, log.read_text(encoding="utf-8").splitlines())}
    assert steps["tests"] == "findings" and steps["verdict"] == "fail"


def test_an_unavailable_sandbox_blocks_and_runs_nothing(env, sandbox_off):
    result = _run(env)

    assert result.status == "blocked_by_guardrail" and result.errors[0].code == "sandbox_unavailable"
    assert result.errors[0].message == "Generated tests were not run: switched off for this test"
    assert result.outputs.tests_run == 0 and result.artifacts == []
    assert result.metrics.iterations == 1


@pytest.mark.parametrize("error", [OSError("disk full"), ScopeViolation("outside")])
def test_a_sandbox_that_breaks_is_a_failed_result_not_an_exception(env, monkeypatch, error):
    def broken(*_args, **_kwargs):
        raise error

    monkeypatch.setattr(pipeline, "_run_in_sandbox", broken)
    result = _run(env)

    assert result.status == "failed" and result.errors[0].code == "test_run_failed"
    assert result.errors[0].message == f"Generated tests could not be run: {error.__class__.__name__}"
    assert result.outputs.tests_run == 0 and result.metrics.iterations == 1


def test_a_criterion_no_test_that_ran_is_tagged_with_is_untested(env, fake_test_run):
    """The generated file claims AC1-AC3, but only AC1 and AC2 tests ran: AC3 is untested."""
    fake_test_run([(n, o) for n, o in PASSING if "zero_refund" not in n], ALL_LINES)
    result = _run(env)

    assert result.status == "needs_clarification"
    assert result.errors[0].message.endswith("no test for AC3")


def test_without_reports_a_succeeded_result_carries_no_artifacts(env, fake_test_run, monkeypatch):
    """Team 4 gave no artifacts_dir (ADR-0007): the summary carries the outcome instead."""
    monkeypatch.setattr(pipeline, "write_reports", lambda *a, **k: pytest.fail("no report files"))
    fake_test_run(PASSING, ALL_LINES)
    result = _run(env, reports=False)

    assert result.status == "succeeded" and result.artifacts == []
    assert "Verdict pass" in result.outputs.summary


def test_only_a_real_true_writes_reports(env, fake_test_run, monkeypatch):
    monkeypatch.setattr(pipeline, "write_reports", lambda *a, **k: pytest.fail("no report files"))
    fake_test_run(PASSING, ALL_LINES)
    assert _run(env, reports="yes").artifacts == []
    assert _run(env, reports=1).artifacts == []  # 1 == True, but it is not True


def test_the_coverage_report_rounds_the_percentage_to_two_places(env, fake_test_run, monkeypatch):
    monkeypatch.setattr(pipeline, "changed_line_coverage", lambda coverage, changed: (2 / 3, {"app.py": [5]}))
    fake_test_run(PASSING, ALL_LINES)
    result = _run(env)
    report = _report(env, result, "coverage_report")
    assert report["changed_lines_percent"] == 66.67 and report["changed_line_coverage"] == 2 / 3
    assert report["threshold"] == 0.8 and report["missed_lines"] == {"app.py": [5]}


# --- helpers ---------------------------------------------------------------------------------

@pytest.mark.parametrize(("result", "expected"), [
    (None, CheckRecord("x", "not_run", True, "the workspace's changes could not be read")),
    ({"status": "passed", "findings": []}, CheckRecord("x", "passed", True, None)),
    ({"status": "findings", "findings": [{}]}, CheckRecord("x", "findings", True, None)),
    ({"status": "not_run", "findings": [], "error": "bandit_unavailable"},
     CheckRecord("x", "not_run", True, "bandit_unavailable")),
    ({"status": "Passed", "findings": []}, CheckRecord("x", "error", True, "unknown status 'Passed'")),
    ({"findings": []}, CheckRecord("x", "error", True, "unknown status None")),
])
def test_scanner_results_become_required_checks(result, expected):
    assert _check_record("x", result) == expected


def test_criteria_are_found_for_tests_in_classes_and_parametrized_tests():
    from tester_agent.execution.results import PytestRun, TestCase
    from tester_agent.generation.generator import GeneratedFile

    source = ("class T:\n    # AC1: one\n    def test_a(self):\n        pass\n\n"
              "# AC2 and AC3\ndef test_b(x):\n    pass\n\ndef test_c():\n    pass\n")
    files = [GeneratedFile("tests/test_gen.py", source, ["AC1", "AC2", "AC3"])]
    cases = [TestCase(n, "passed", "", "tests/test_gen.py", 1) for n in (
        "tests/test_gen.py::T::test_a", "tests/test_gen.py::test_b[1]", "tests/test_gen.py::test_c",
        "tests/test_other.py::test_a")]
    mapping = _criteria_map(files, PytestRun([], None, cases, None))
    assert mapping == {"tests/test_gen.py": ["AC1", "AC2", "AC3"], "tests/test_gen.py::T::test_a": ["AC1"],
                       "tests/test_gen.py::test_b": ["AC2", "AC3"]}
