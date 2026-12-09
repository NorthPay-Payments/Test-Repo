from tester_agent.execution import PytestRun, TestCase
from tester_agent.reporting import (
    Finding,
    collect_defects,
    to_contract_defect,
)
from tester_agent.reporting.report import criterion_for
from tester_agent.tools import CommandResult


def _defect(sev="high", cat="functional"):
    """Internal finding: richer than the contract's defect (see to_contract_defect)."""
    return Finding(id="D1", severity=sev, category=cat, title="t", criterion=None, location=None, evidence="e")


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
