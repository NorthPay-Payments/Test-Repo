"""Verdict rules (S2.3, T2.3.1 and T2.3.4; ADR-0005).

Split from test_verdict_and_defects.py so these tests run now: that file also imports
S2.2's runner types and the rest of S2.3, so conftest.py skips it until those exist."""

import dataclasses
import json

import pytest

from tester_agent.reporting import (
    CheckRecord,
    Finding,
    decide_verdict,
    error_code_for_verdict,
    is_blocking,
    status_for_verdict,
)


def _defect(sev="high", cat="functional", id="D1", criterion=None):
    """Internal finding: richer than the contract's defect (see to_contract_defect)."""
    return Finding(id=id, severity=sev, category=cat, title="t", criterion=criterion, location=None, evidence="e")


GREEN = [CheckRecord("pytest", "passed", True), CheckRecord("secret_scan", "passed", True)]


# --- Moved unchanged from test_verdict_and_defects.py ---------------------------------------

def test_pass_when_everything_ran_and_passed():
    assert decide_verdict(GREEN, [], 1.0, 0.8, 0, [])[0] == "pass"


def test_blocking_defect_fails():
    verdict, reasons = decide_verdict(GREEN, [_defect()], 1.0, 0.8, 0, [])
    assert verdict == "fail" and "blocking" in reasons[0]


def test_low_test_quality_defect_does_not_fail():
    assert decide_verdict(GREEN, [_defect("low", "test_quality")], 1.0, 0.8, 0, [])[0] == "pass"


def test_low_coverage_is_inconclusive():
    """PO decision: below 80 % the Tester's own tests missed code, which the Builder cannot fix,
    so the result is inconclusive (needs_clarification), not fail (which retries the Builder)."""
    verdict, reasons = decide_verdict(GREEN, [], 0.5, 0.8, 0, [])
    assert verdict == "inconclusive"
    assert any("coverage" in r for r in reasons)


def test_coverage_at_threshold_passes():
    assert decide_verdict(GREEN, [], 0.8, 0.8, 0, [])[0] == "pass"


def test_required_check_not_run_is_inconclusive_not_pass():
    checks = [*GREEN, CheckRecord("static_analysis", "not_run", True, detail="bandit missing")]
    verdict, reasons = decide_verdict(checks, [], 1.0, 0.8, 0, [])
    assert verdict == "inconclusive" and "static_analysis" in reasons[0]


def test_optional_check_not_run_still_passes():
    checks = [*GREEN, CheckRecord("mutation", "not_run", False)]
    assert decide_verdict(checks, [], 1.0, 0.8, 0, [])[0] == "pass"


def test_flaky_and_untested_criteria_are_inconclusive():
    assert decide_verdict(GREEN, [], 1.0, 0.8, 1, [])[0] == "inconclusive"
    assert decide_verdict(GREEN, [], 1.0, 0.8, 0, ["AC3"])[0] == "inconclusive"


def test_verdict_maps_to_team4_status():
    """ADR-0005: Team 4 routes on status, so the verdict is folded into it."""
    assert status_for_verdict("pass") == "succeeded"
    assert status_for_verdict("fail") == "failed"
    assert status_for_verdict("inconclusive") == "needs_clarification"


# --- Which defects block (contract section 5, ADR-0005) --------------------------------------

@pytest.mark.parametrize("severity", ["critical", "high", "medium"])
def test_functional_and_security_defects_block_from_medium_up(severity):
    """A Bandit Medium on an added line blocks (S4.2), and so does any medium functional defect."""
    assert is_blocking(_defect(severity, "functional"))
    assert is_blocking(_defect(severity, "security"))


def test_low_defects_never_block():
    assert not is_blocking(_defect("low", "functional"))
    assert not is_blocking(_defect("low", "security"))


def test_medium_test_quality_defect_blocks():
    """One rule for every category: medium and above block. A surviving mutant is a low
    test-quality note (ADR-0004), and only low rides along on a succeeded result (contract section 5)."""
    assert is_blocking(_defect("medium", "test_quality"))
    assert decide_verdict(GREEN, [_defect("medium", "test_quality")], 1.0, 0.8, 0, [])[0] == "fail"


@pytest.mark.parametrize("severity", ["critical", "high"])
def test_high_test_quality_defect_still_blocks(severity):
    """Contract section 5: a succeeded result never carries a critical or high defect, whatever its category."""
    assert is_blocking(_defect(severity, "test_quality"))


def test_other_medium_categories_block():
    """Whatever categories S2.3 adds, medium blocks."""
    assert is_blocking(_defect("medium", "validation"))


def test_severity_read_from_json_is_compared_by_value():
    """Severities arrive from tool output (Bandit JSON, defect lists), not from literals in our
    code, so they must be compared with == and !=, never with `is`."""
    severity, category = json.loads('["medium", "security"]')
    assert is_blocking(_defect(severity, category))
    severity, quality = json.loads('["low", "test_quality"]')
    assert not is_blocking(_defect(severity, quality))


def test_records_cannot_be_changed_after_they_are_made():
    """A later step must not be able to turn a check that did not run into one that passed,
    or soften a finding, after the evidence was recorded."""
    with pytest.raises(dataclasses.FrozenInstanceError):
        GREEN[0].status = "not_run"
    with pytest.raises(dataclasses.FrozenInstanceError):
        _defect().severity = "low"


def test_negative_flaky_count_is_refused():
    """A count below zero is a Tester bug, raised as an error rather than read as 'no flaky tests'."""
    with pytest.raises(ValueError, match="flaky_count"):
        decide_verdict(GREEN, [], 1.0, 0.8, -1, [])


def test_finding_with_unknown_severity_is_refused():
    """A typo must not silently decide the verdict: it is a Tester bug, raised as an error."""
    with pytest.raises(ValueError, match="severity"):
        _defect("severe")


# --- Order of rules and the reasons given -----------------------------------------------------

def test_fail_takes_precedence_over_inconclusive():
    """S2.3: when more than one rule applies, the first of fail, inconclusive, pass wins."""
    checks = [*GREEN, CheckRecord("static_analysis", "not_run", True)]
    assert decide_verdict(checks, [_defect()], None, 0.8, 2, ["AC1"])[0] == "fail"


def test_fail_reason_names_each_blocking_defect():
    defects = [_defect("high", id="D1", criterion="AC2"), _defect("low", id="D2"),
               _defect("critical", "secret", id="D3")]
    verdict, reasons = decide_verdict(GREEN, defects, 1.0, 0.8, 0, [])
    assert verdict == "fail"
    assert reasons == ["2 blocking defects: D1 (high) against AC2, D3 (critical)"]


def test_one_blocking_defect_reads_singular():
    """Matches the contract's example summary: '1 blocking defect: D1 (high) against AC2'."""
    reasons = decide_verdict(GREEN, [_defect("high", criterion="AC2")], 1.0, 0.8, 0, [])[1]
    assert reasons == ["1 blocking defect: D1 (high) against AC2"]


def test_inconclusive_lists_every_reason_with_checks_first():
    checks = [CheckRecord("pytest", "passed", True),
              CheckRecord("static_analysis", "error", True, detail="bandit crashed"),
              CheckRecord("secret_scan", "not_run", True)]
    verdict, reasons = decide_verdict(checks, [], 0.5, 0.8, 2, ["AC1", "AC3"])
    assert verdict == "inconclusive"
    assert reasons == [
        "required check static_analysis is error: bandit crashed",
        "required check secret_scan is not_run",
        "2 flaky tests",
        "no test for AC1, AC3",
        "changed-line coverage 50 % is below 80 %",
    ]


def test_one_flaky_test_reads_singular():
    assert decide_verdict(GREEN, [], 1.0, 0.8, 1, [])[1] == ["1 flaky test"]


def test_pass_gives_a_reason():
    assert decide_verdict(GREEN, [], 1.0, 0.8, 0, []) == ("pass", ["every required check ran and passed"])


# --- Check statuses (security/status.py) and coverage ----------------------------------------

def test_required_check_that_errored_is_inconclusive():
    """ADR-0005: a check whose result cannot be trusted is not evidence, so never a pass."""
    checks = [*GREEN, CheckRecord("static_analysis", "error", True)]
    assert decide_verdict(checks, [], 1.0, 0.8, 0, [])[0] == "inconclusive"


def test_unknown_check_status_is_inconclusive():
    """Fail closed: a status we do not know is not evidence that the check passed."""
    checks = [*GREEN, CheckRecord("static_analysis", "skipped", True)]
    assert decide_verdict(checks, [], 1.0, 0.8, 0, [])[0] == "inconclusive"


def test_findings_status_allows_a_pass():
    """findings: the check ran, the findings arrive as defects, and only blocking defects fail
    the verdict (here there are none)."""
    checks = [*GREEN, CheckRecord("static_analysis", "findings", True)]
    assert decide_verdict(checks, [_defect("low", "security")], 1.0, 0.8, 0, [])[0] == "pass"


def test_required_check_not_applicable_is_inconclusive():
    """PO decision: a required check with nothing in scope (e.g. Bandit with no Python file
    changed) is not evidence, so a human decides."""
    checks = [*GREEN, CheckRecord("static_analysis", "not_applicable", True)]
    verdict, reasons = decide_verdict(checks, [], 1.0, 0.8, 0, [])
    assert verdict == "inconclusive"
    assert reasons == ["required check static_analysis is not_applicable"]


def test_optional_check_not_applicable_still_passes():
    """The caller marks a check optional when nothing in scope is expected."""
    checks = [*GREEN, CheckRecord("static_analysis", "not_applicable", False)]
    assert decide_verdict(checks, [], 1.0, 0.8, 0, [])[0] == "pass"


def test_coverage_not_measured_is_inconclusive():
    """S2.2: no coverage data means 'not measured', never 0 % or 100 %, so it cannot pass."""
    verdict, reasons = decide_verdict(GREEN, [], None, 0.8, 0, [])
    assert verdict == "inconclusive" and reasons == ["changed-line coverage not measured"]


def test_coverage_just_below_threshold_is_inconclusive():
    assert decide_verdict(GREEN, [], 0.7999, 0.8, 0, [])[0] == "inconclusive"


# --- Verdict to the shared status and first error code (ADR-0005) ----------------------------

def test_verdict_maps_to_first_error_code():
    """Team 4 routes on errors[0].code: defects_found retries the Builder, inconclusive goes to a human."""
    assert error_code_for_verdict("pass") is None
    assert error_code_for_verdict("fail") == "defects_found"
    assert error_code_for_verdict("inconclusive") == "inconclusive"


@pytest.mark.parametrize("mapper", [status_for_verdict, error_code_for_verdict])
def test_unknown_verdict_is_refused(mapper):
    with pytest.raises(ValueError, match="verdict"):
        mapper("maybe")


# --- No evidence is never a pass (review of #36) ---------------------------------------------

@pytest.mark.parametrize("checks", [[], [CheckRecord("mutation", "passed", False)]])
def test_no_required_check_is_inconclusive(checks):
    """'Every required check ran and passed' must not be said when no required check ran."""
    verdict, reasons = decide_verdict(checks, [], 1.0, 0.8, 0, [])
    assert verdict == "inconclusive"
    assert reasons == ["no required check was recorded"]


def test_checks_given_as_a_generator_are_all_read():
    """Looking for a required check must not use up the first one before the rules read it."""
    checks = (c for c in [CheckRecord("static_analysis", "error", True), *GREEN])
    assert decide_verdict(checks, [], 1.0, 0.8, 0, [])[0] == "inconclusive"


def test_nan_coverage_is_not_measured():
    """0 of 0 measurable lines gives NaN, which compares false with the threshold."""
    verdict, reasons = decide_verdict(GREEN, [], float("nan"), 0.8, 0, [])
    assert verdict == "inconclusive" and reasons == ["changed-line coverage not measured"]


# --- Coverage is a fraction, and a wrong unit raises (review of #36, decision 3) --------------

@pytest.mark.parametrize("threshold", [float("nan"), 80, 80.0, 1.01, -0.01])
def test_a_threshold_that_is_not_a_fraction_is_refused(threshold):
    """A NaN threshold, or a percentage passed by mistake, would otherwise pass any change."""
    with pytest.raises(ValueError, match="coverage_threshold"):
        decide_verdict(GREEN, [], 0.5, threshold, 0, [])


@pytest.mark.parametrize("coverage", [50, 50.0, 1.01, -0.01])
def test_a_coverage_that_is_not_a_fraction_is_refused(coverage):
    with pytest.raises(ValueError, match="coverage must"):
        decide_verdict(GREEN, [], coverage, 0.8, 0, [])


@pytest.mark.parametrize("coverage, threshold", [(0.0, 0.0), (1.0, 1.0), (0, 1), (1, 0)])
def test_both_ends_of_the_range_are_fractions(coverage, threshold):
    decide_verdict(GREEN, [], coverage, threshold, 0, [])


def test_the_config_threshold_is_used_as_it_is():
    """Config stores 0.8, and decide_verdict takes it unchanged: nothing to convert or forget."""
    from tester_agent.config import ChecksConfig

    threshold = ChecksConfig().coverage_threshold
    assert decide_verdict(GREEN, [], threshold, threshold, 0, [])[0] == "pass"
    assert decide_verdict(GREEN, [], 0.5, threshold, 0, [])[0] == "inconclusive"


def test_the_reason_shows_coverage_as_a_percentage():
    reasons = decide_verdict(GREEN, [], 0.7999, 0.8, 0, [])[1]
    assert reasons == ["changed-line coverage 79.99 % is below 80 %"]


def test_the_percentage_is_rounded_to_two_decimals():
    assert decide_verdict(GREEN, [], 0.79994, 0.8, 0, [])[1] == ["changed-line coverage 79.99 % is below 80 %"]
