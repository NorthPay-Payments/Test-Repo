from tester_agent.execution import PytestRun, TestCase
from tester_agent.reporting import (
    CheckRecord,
    Finding,
    collect_defects,
    decide_verdict,
    status_for_verdict,
    to_contract_defect,
)
from tester_agent.reporting.report import criterion_for
from tester_agent.tools import CommandResult


def _defect(sev="high", cat="functional"):
    """Internal finding: richer than the contract's defect (see to_contract_defect)."""
    return Finding(id="D1", severity=sev, category=cat, title="t", criterion=None, location=None, evidence="e")


GREEN = [CheckRecord("pytest", "passed", True), CheckRecord("secret_scan", "passed", True)]


def test_pass_when_everything_ran_and_passed():
    assert decide_verdict(GREEN, [], 100.0, 80, 0, [])[0] == "pass"


def test_blocking_defect_fails():
    verdict, reasons = decide_verdict(GREEN, [_defect()], 100.0, 80, 0, [])
    assert verdict == "fail" and "blocking" in reasons[0]


def test_low_test_quality_defect_does_not_fail():
    assert decide_verdict(GREEN, [_defect("low", "test_quality")], 100.0, 80, 0, [])[0] == "pass"


def test_low_coverage_is_inconclusive():
    """PO decision: below 80 % the Tester's own tests missed code, which the Builder cannot fix,
    so the result is inconclusive (needs_clarification), not fail (which retries the Builder)."""
    verdict, reasons = decide_verdict(GREEN, [], 50.0, 80, 0, [])
    assert verdict == "inconclusive"
    assert any("coverage" in r for r in reasons)


def test_coverage_at_threshold_passes():
    assert decide_verdict(GREEN, [], 80.0, 80, 0, [])[0] == "pass"


def test_required_check_not_run_is_inconclusive_not_pass():
    checks = [*GREEN, CheckRecord("static_analysis", "not_run", True, detail="bandit missing")]
    verdict, reasons = decide_verdict(checks, [], 100.0, 80, 0, [])
    assert verdict == "inconclusive" and "static_analysis" in reasons[0]


def test_optional_check_not_run_still_passes():
    checks = [*GREEN, CheckRecord("mutation", "not_run", False)]
    assert decide_verdict(checks, [], 100.0, 80, 0, [])[0] == "pass"


def test_flaky_and_untested_criteria_are_inconclusive():
    assert decide_verdict(GREEN, [], 100.0, 80, 1, [])[0] == "inconclusive"
    assert decide_verdict(GREEN, [], 100.0, 80, 0, ["AC3"])[0] == "inconclusive"


def test_flaky_tests_are_not_reported_as_defects():
    run = PytestRun([], CommandResult([], 1, "", "", 0.1), [
        TestCase("tests/t.py::test_a", "failed", "boom", "tests/t.py", 3, ["failed", "failed"]),
        TestCase("tests/t.py::test_b", "flaky", "boom", "tests/t.py", 9, ["passed"]),
    ], None)
    f = collect_defects(run, {}, {"findings": []}, {"findings": []}, None)
    assert [d.title for d in f.defects] == ["Test fails: tests/t.py::test_a"]


def test_secret_and_bandit_findings_become_defects():
    static = {"findings": [{"rule": "B105", "severity": "medium", "confidence": "high",
                            "file": "src/a.py", "line": 2, "message": "hardcoded password"},
                           {"rule": "B101", "severity": "low", "confidence": "high",
                            "file": "src/a.py", "line": 3, "message": "assert used"}]}
    secrets = {"findings": [{"rule": "payment_card_number", "severity": "critical",
                             "file": "src/a.py", "line": 9, "masked": "4111********1111"}]}
    f = collect_defects(None, {}, static, secrets, None)
    assert [(d.category, d.severity) for d in f.defects] == [("security", "medium"), ("secret", "critical")]


def test_criterion_traceability():
    mapping = {"tests/g.py": ["AC1", "AC2"], "tests/g.py::test_exact": ["AC2"]}
    assert criterion_for("tests/g.py::test_exact", mapping, "") == "AC2"
    assert criterion_for("tests/g.py::test_exact[0.00]", mapping, "") == "AC2"
    assert criterion_for("tests/g.py::test_other", mapping, "") is None
    assert criterion_for("tests/h.py::test_z", {}, "AC3 violated") == "AC3"


def test_verdict_maps_to_team4_status():
    """ADR-0005: Team 4 routes on status, so the verdict is folded into it."""
    assert status_for_verdict("pass") == "succeeded"
    assert status_for_verdict("fail") == "failed"
    assert status_for_verdict("inconclusive") == "needs_clarification"


def test_finding_becomes_builder_repair_defect():
    """Team 4 hands our defects to the Builder as repair_context, so they use its shape."""
    finding = Finding(id="D1", severity="high", category="functional",
                      title="Test fails: tests/g.py::test_exact", criterion="AC2",
                      location="app.py:27", evidence="RefundError: refund exceeds the balance")
    defect = to_contract_defect(finding)
    assert set(defect) == {"id", "severity", "description", "file", "line"}
    assert (defect["id"], defect["severity"], defect["file"], defect["line"]) == ("D1", "high", "app.py", 27)
    for part in ("functional", "AC2", "test_exact", "RefundError"):
        assert part in defect["description"]


def test_finding_without_location_has_no_file_or_line():
    defect = to_contract_defect(_defect())
    assert set(defect) == {"id", "severity", "description"}
