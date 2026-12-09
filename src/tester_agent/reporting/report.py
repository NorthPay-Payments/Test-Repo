"""Verdict rules (story S2.3, ADR-0005).

The Tester decides an internal verdict, ``pass``, ``fail`` or ``inconclusive``, and folds it into
the shared status that Team 4 routes on (contract section 5). The rules, first match wins:

1. ``fail``: at least one blocking defect. Team 4 sends the defects back to the Builder.
2. ``inconclusive``: a required check did not run or cannot be trusted, a test is flaky, a
   criterion has no test, or changed-line coverage is missing or below the threshold. Team 4
   asks a human, because retrying the Builder cannot fix any of these.
3. ``pass``: everything else. Only this reaches the merge gate.

"Not run is never pass": anything the Tester could not check makes the verdict inconclusive.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

PASS, FAIL, INCONCLUSIVE = "pass", "fail", "inconclusive"

SEVERITIES = frozenset({"low", "medium", "high", "critical"})  # contract section 3
TEST_QUALITY = "test_quality"  # findings about the Tester's own tests, e.g. a surviving mutant

# Check statuses that count as evidence (security/status.py; pytest uses "passed" too).
# "findings" is evidence: the check ran, and what it found arrives separately as defects.
# Anything else is not evidence: "not_run", "error", a status we do not know, and
# "not_applicable" (PO decision): a required check with nothing in scope goes to a human.
# When nothing in scope is expected, the caller marks that check optional instead.
_TRUSTED_STATUSES = frozenset({"passed", "findings"})

_STATUS = {PASS: "succeeded", FAIL: "failed", INCONCLUSIVE: "needs_clarification"}
_FIRST_ERROR_CODE = {PASS: None, FAIL: "defects_found", INCONCLUSIVE: "inconclusive"}


@dataclass(frozen=True)
class CheckRecord:
    """One check the Tester ran or tried to run, such as pytest, secret_scan or mutation.
    ``required`` checks must produce evidence for a pass; optional ones (mutation testing,
    skipped first when the budget runs short, ADR-0007) may be missing."""

    name: str
    status: str
    required: bool
    detail: str | None = None


@dataclass(frozen=True)
class Finding:
    """An internal defect, richer than the contract's defect (see ``to_contract_defect``)."""

    id: str
    severity: str
    category: str
    title: str
    criterion: str | None
    location: str | None
    evidence: str

    def __post_init__(self) -> None:
        # A typo must not quietly decide the verdict: it is a Tester bug, so raise.
        if self.severity not in SEVERITIES:
            raise ValueError(f"unknown severity {self.severity!r}; use one of {sorted(SEVERITIES)}")


def is_blocking(finding: Finding) -> bool:
    """Medium and above block, whatever the category; low never blocks (contract section 5,
    ADR-0005). Critical and high: a succeeded result never carries them. Medium: for example a
    Bandit Medium on an added line (S4.2). A surviving mutant is a low ``test_quality`` note
    (ADR-0004), so it rides along on a succeeded result without a category exception."""
    return finding.severity != "low"


def decide_verdict(
    checks: Iterable[CheckRecord],
    defects: Iterable[Finding],
    coverage: float | None,
    coverage_threshold: float,
    flaky_count: int,
    untested_criteria: Sequence[str],
) -> tuple[str, list[str]]:
    """Return ``(verdict, reasons)``, the reasons most important first.

    ``coverage`` and ``coverage_threshold`` are fractions (0.0 to 1.0), like config's
    ``checks.coverage_threshold``, so nothing is converted. ``coverage`` is None, or NaN
    (0 of 0 measurable lines), when no coverage was measured (S2.2), which can never pass.
    A value outside 0 to 1, or a NaN threshold, is a Tester bug (for example a percentage
    passed by mistake) and raises, so a wrong unit can never quietly pass a change.
    """
    if flaky_count < 0:
        raise ValueError(f"flaky_count cannot be negative, got {flaky_count}")
    if not _is_fraction(coverage_threshold):
        raise ValueError(f"coverage_threshold must be a fraction from 0 to 1, got {coverage_threshold!r}")
    if coverage is not None and not math.isnan(coverage) and not _is_fraction(coverage):
        raise ValueError(f"coverage must be a fraction from 0 to 1, got {coverage!r}")
    blocking = [d for d in defects if is_blocking(d)]
    if blocking:
        listed = ", ".join(
            f"{d.id} ({d.severity})" + (f" against {d.criterion}" if d.criterion else "") for d in blocking
        )
        return FAIL, [f"{_count(len(blocking), 'blocking defect')}: {listed}"]

    checks = list(checks)
    reasons = []
    if not any(check.required for check in checks):
        # Not run is never pass: with no required check recorded there is no evidence at all.
        reasons.append("no required check was recorded")
    for check in checks:
        if check.required and check.status not in _TRUSTED_STATUSES:
            detail = f": {check.detail}" if check.detail else ""
            reasons.append(f"required check {check.name} is {check.status}{detail}")
    if flaky_count > 0:
        reasons.append(_count(flaky_count, "flaky test"))
    if untested_criteria:
        reasons.append("no test for " + ", ".join(untested_criteria))
    # NaN (e.g. 0 of 0 measurable lines) compares false with everything, so it would pass.
    if coverage is None or math.isnan(coverage):
        reasons.append("changed-line coverage not measured")
    elif coverage < coverage_threshold:
        reasons.append(f"changed-line coverage {_percent(coverage)} is below {_percent(coverage_threshold)}")
    if reasons:
        return INCONCLUSIVE, reasons
    return PASS, ["every required check ran and passed"]


def status_for_verdict(verdict: str) -> str:
    """The shared status Team 4 routes on (ADR-0005)."""
    return _STATUS[_known(verdict)]


def error_code_for_verdict(verdict: str) -> str | None:
    """The first error code Team 4 routes on: ``defects_found`` retries the Builder."""
    return _FIRST_ERROR_CODE[_known(verdict)]


def _known(verdict: str) -> str:
    if verdict not in _STATUS:
        raise ValueError(f"unknown verdict {verdict!r}; use pass, fail or inconclusive")
    return verdict


def _is_fraction(value: float) -> bool:
    """0 to 1 inclusive; NaN is not (every comparison with NaN is false)."""
    return 0 <= value <= 1


def _percent(fraction: float) -> str:
    return f"{round(fraction * 100, 2):g} %"


def _count(n: int, noun: str) -> str:
    return f"{n} {noun}" if n == 1 else f"{n} {noun}s"
