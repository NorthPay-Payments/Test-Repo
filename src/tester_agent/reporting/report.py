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
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field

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


# --------------------------------------------------------------------------- defect list (T2.3.2)

_CRITERION = re.compile(r"\bAC\d+\b")
_PARAMS = re.compile(r"\[.*\]$")  # a parametrized test id, e.g. test_exact[0.00]
_EVIDENCE_LIMIT = 500  # characters of a failure message kept in a defect


@dataclass(frozen=True)
class DefectList:
    """What one run found. ``defects`` feed the verdict and go back to the Builder; ``flaky``
    and ``errored`` tests are not defects, and each makes the verdict inconclusive, so Team 4
    asks a human. ``flaky_criteria``: the criterion each flaky test covers, when known, so the
    human sees which rule failed only sometimes (L2: on NP-102, an intermittent duplicate
    payment is for human review, never a flaky test to ignore)."""

    defects: list[Finding]
    flaky: list[str]
    errored: list[str]
    flaky_criteria: dict[str, str] = field(default_factory=dict)


def criterion_for(nodeid: str, mapping: Mapping[str, Sequence[str]], message: str) -> str | None:
    """The criterion a test covers: its own entry in ``mapping`` (a parametrized id uses its
    base test), else its file's entry when that names exactly one criterion, else the first
    ``AC<n>`` in the failure message. ``mapping`` holds test ids and file paths, from S1.2's
    ``# AC1`` comments and each generated file's ``criteria``."""
    base = _PARAMS.sub("", nodeid)
    if mapping.get(base):
        return mapping[base][0]
    in_file = mapping.get(base.split("::", 1)[0]) or []
    if len(in_file) == 1:
        return in_file[0]
    found = _CRITERION.search(message or "")
    return found.group(0) if found else None


def collect_defects(run, mapping: Mapping[str, Sequence[str]], static: Mapping | None,
                    secrets: Mapping | None, mutation: Mapping | None, *,
                    card_logging: Mapping | None = None, captured_logs: Mapping | None = None) -> DefectList:
    """Turn one run's results into findings, in a fixed order: failing tests, then Bandit,
    then secrets, then card data in logs. ``run`` is S2.2's ``PytestRun`` (None when the tests
    did not run); ``static`` and ``secrets`` are the S4.2 and S4.1 results; ``card_logging`` and
    ``captured_logs`` are S4.3's (card fields passed to a log call, and card numbers in what
    the tests printed and logged).

    - A stable product failure is a high ``functional`` defect, traced to its criterion.
    - Flaky tests, execution errors, and generated failures without product attribution
      are listed apart and never sent to the Builder as defects.
    - Bandit: Low is never a defect. When S4.2 classified the findings against added lines,
      only those marked ``blocking`` are, so code the change did not touch is not blamed on it.
    - Every secret finding is a defect, carrying only the masked value.
    - Every card-logging finding is a defect: a log call passed a card field (named, with no
      value) or a card number in the tests' output (masked).
    """
    if mutation is not None:
        # S3.1 defines the mutation result; until then refuse rather than ignore it silently.
        raise ValueError("mutation results are not supported until S3.1")
    findings: list[Finding] = []
    flaky: list[str] = []
    flaky_criteria: dict[str, str] = {}
    errored: list[str] = []

    def add(severity: str, category: str, title: str, criterion: str | None, location: str | None,
            evidence: str) -> None:
        findings.append(Finding(f"D{len(findings) + 1}", severity, category, title, criterion, location,
                                (evidence or "")[:_EVIDENCE_LIMIT]))

    for case in (run.cases if run is not None else []):
        if case.outcome == "flaky":
            flaky.append(case.nodeid)
            criterion = criterion_for(case.nodeid, mapping, case.message)
            if criterion:
                flaky_criteria[case.nodeid] = criterion
        elif case.test_error:
            errored.append(case.nodeid)
        elif case.outcome == "failed":
            add("high", "functional", f"Test fails: {case.nodeid}",
                criterion_for(case.nodeid, mapping, case.message), _location(case.file, case.line), case.message)
    for item in (static or {}).get("findings", []):
        if item["severity"] == "low" or not item.get("blocking", True):
            continue
        add(item["severity"], "security", f"Bandit {item['rule']}: {item.get('message') or item['rule']}",
            None, _location(item.get("file"), item.get("line")),
            f"{item['severity']} severity, {item.get('confidence', 'unknown')} confidence")
    for item in (secrets or {}).get("findings", []):
        add(item["severity"], "secret", f"Secret in the change: {item['rule']}", None,
            _location(item.get("file"), item.get("line")), f"masked: {item.get('masked', '[redacted]')}")
    for item in (card_logging or {}).get("findings", []):
        add(item["severity"], "secret", f"Card data logged: {item['call']} is passed {item['field']}", None,
            _location(item.get("file"), item.get("line")),
            "log at most the last four digits or a masked copy")
    for item in (captured_logs or {}).get("findings", []):
        add(item["severity"], "secret", "Card number in the program's output while the tests ran", None, None,
            f"masked: {item.get('masked', '[redacted]')}, in the output of {item.get('test') or 'a test'}")
    return DefectList(findings, flaky, errored, flaky_criteria)


def to_contract_defect(finding: Finding) -> dict:
    """The contract defect, which is also the Builder's ``repair_context`` shape (Team 4 passes it
    on unchanged): ``id``, ``severity``, ``description`` and, when known, ``file`` and ``line``.
    The description starts with the category and criterion, e.g. ``[functional][AC2]``."""
    tags = f"[{finding.category}]" + (f"[{finding.criterion}]" if finding.criterion else "")
    defect = {"id": finding.id, "severity": finding.severity,
              "description": f"{tags} {finding.title}. Evidence: {finding.evidence}".strip()}
    if finding.location:
        file, _, line = finding.location.rpartition(":")
        if file and line.isdigit() and int(line) >= 1:
            defect["file"], defect["line"] = file, int(line)
        else:
            defect["file"] = finding.location
    return defect


_LISTED = 5  # test names shown per list in the summary; the test report has them all
_OUTCOME_ORDER = ("passed", "failed", "error", "skipped", "flaky")


def build_summary(verdict: str, reasons: Sequence[str], *, run, found: DefectList,
                  coverage: float | None, checks: Iterable[CheckRecord]) -> str:
    """The result's ``outputs.summary``, which Team 4 shows at the merge gate. TESTER_CONTRACT.md:
    never blank; it states the tests run and their outcomes, flaky and errored tests (listed
    apart from defects, S2.3), changed-line coverage, defects by category, and every check
    with its status, so a check that did not run is named."""
    parts = [f"Verdict {_known(verdict)}: {'; '.join(reasons) or 'no reason recorded'}."]
    cases = run.cases if run is not None else []
    if run is None:
        parts.append("Tests did not run.")
    else:
        counts = {outcome: 0 for outcome in _OUTCOME_ORDER}
        for case in cases:
            counts[case.outcome] += 1
        parts.append(f"{_count(len(cases), 'test')} run: "
                     + ", ".join(f"{n} {'errored' if outcome == 'error' else outcome}"
                                 for outcome, n in counts.items()) + ".")
    if found.flaky:
        # Each with its criterion, when known: the human Team 4 asks needs to see which rule
        # failed only sometimes (a duplicate payment on NP-102 is one; L2).
        named = [f"{nodeid} ({found.flaky_criteria[nodeid]})" if nodeid in found.flaky_criteria else nodeid
                 for nodeid in found.flaky]
        parts.append(f"Flaky, not defects (re-runs ended differently): {_names(named)}.")
    if found.errored:
        obscured = any(case.outcome == "failed" and case.test_error for case in cases)
        reason = "test code, unverified origin, or setup/collection" if obscured else "setup or collection broke"
        parts.append(f"Errored, not defects ({reason}): {_names(found.errored)}.")
    measured = coverage is not None and not math.isnan(coverage)
    parts.append(f"Changed-line coverage {_percent(coverage) if measured else 'not measured'}.")
    by_category: dict[str, int] = {}
    for finding in found.defects:
        by_category[finding.category] = by_category.get(finding.category, 0) + 1
    parts.append("Defects: " + (", ".join(f"{n} {category}" for category, n in by_category.items())
                                if by_category else "none") + ".")
    listed = [f"{check.name} {check.status.replace('_', ' ')}" for check in checks]
    parts.append("Checks: " + (", ".join(listed) if listed else "none recorded") + ".")
    return " ".join(parts)


def _names(nodeids: Sequence[str]) -> str:
    shown = ", ".join(nodeids[:_LISTED])
    return shown if len(nodeids) <= _LISTED else f"{shown} and {len(nodeids) - _LISTED} more"


def _location(file: str | None, line: int | None) -> str | None:
    if not file:
        return None
    return f"{file}:{line}" if isinstance(line, int) and line >= 1 else file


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
