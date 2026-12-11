"""Run the tests in the sandbox and read what pytest reports (story S2.2, task T2.2.2).

The existing suite and the generated tests run together, once, in a ``Sandbox`` (a temporary
copy of the workspace with the Builder's uncommitted patch), with coverage. Each failing test
is then re-run on its own up to ``checks.flaky_reruns`` times (S2.3's ``rerun_failures``).

Results come from pytest's JUnit XML, not from its console output. ``junit_family=xunit1`` is
forced because only that format records each test's ``file`` and ``line``. Coverage comes from
coverage.py's JSON report, with paths relative to the copy, so they match the diff's paths.

The JUnit report also keeps what each test printed and logged (``junit_logging=all``, with
log records captured from DEBUG up), apart from its failure message, so S4.3 can scan the
program's output for card numbers without reading the test source in tracebacks.

Everything pytest writes can be changed by the code under test (a conftest.py, a generated
test), so both reports are read as untrusted: size-limited, a JUnit file with a DOCTYPE is
refused, and a report that does not parse counts as no results, which is never a pass.
"""

from __future__ import annotations

import ast
import importlib.util
import json
import re
import sys
from collections.abc import Mapping, Sequence
from dataclasses import replace
from pathlib import Path, PurePosixPath

# Bandit B405/B314: safe here because parse_junit refuses any DOCTYPE or ENTITY first.
from xml.etree import ElementTree  # nosec B405

from tester_agent.budget import Budget, BudgetExceeded
from tester_agent.reporting import CheckRecord
from tester_agent.security.secret_scan import mask_card_numbers
from tester_agent.tools import Sandbox

from .diffparse import _is_test
from .results import (
    BEHAVIOR_ASSERTION,
    ERROR,
    FAILED,
    FLAKY,
    PASSED,
    PRODUCT_EXCEPTION,
    SKIPPED,
    TEST_CODE,
    UNATTRIBUTED,
    PytestRun,
    RerunRound,
    TestCase,
    rerun_failures,
)

PYTEST = (sys.executable, "-m", "pytest")
_ATTRIBUTION_PYTEST = (sys.executable, "-P", str(Path(__file__).with_name("pytest_attribution.py").resolve()))
ALLOWED = (PYTEST, _ATTRIBUTION_PYTEST)
DEFAULT_TIMEOUT = 300.0  # seconds for one pytest run
_MAX_REPORT_BYTES = 20_000_000
_MAX_MESSAGE = 2000
_AssertionSites = Mapping[str, set[tuple[int, int]]]
_RERUN_BATCH = 50  # node ids per re-run command, well inside Windows' command-line limit
_RANK = {PASSED: 0, SKIPPED: 1, ERROR: 2, FAILED: 3}  # a test reported twice keeps the worst
_MARKUP = re.compile(r"<!(DOCTYPE|ENTITY)", re.IGNORECASE)


# --------------------------------------------------------------------------- JUnit XML

def parse_junit(text: str) -> list[TestCase]:
    """Each test in a pytest JUnit report (``junit_family=xunit1``), with its node id, outcome,
    failure message and 1-based line. Raises ``ValueError`` on a report that cannot be trusted."""
    return _parse_report(text)[0]


def parse_captured(text: str) -> list[tuple[str, str]]:
    """What each test in a pytest JUnit report printed and logged, as (node id, text), for
    tests that wrote anything (``junit_logging=all``). Raises ``ValueError`` like
    ``parse_junit``."""
    return _parse_report(text)[1]


def _parse_report(text: str) -> tuple[list[TestCase], list[tuple[str, str]]]:
    if _MARKUP.search(text):
        # No DTD means no entity expansion and no external entities.
        raise ValueError("JUnit report with a DOCTYPE or ENTITY is refused")
    try:
        root = ElementTree.fromstring(text)  # nosec B314
    except ElementTree.ParseError as e:
        raise ValueError(f"JUnit report does not parse: {e}") from None
    cases: dict[str, TestCase] = {}
    captured: dict[str, list[str]] = {}
    for element in root.iter("testcase"):
        case = _case(element)
        known = cases.get(case.nodeid)
        if known is None or _RANK[case.outcome] > _RANK[known.outcome]:
            cases[case.nodeid] = case
        # A test reported twice (a failed call, then an error in teardown) keeps both outputs.
        output = [child.text for tag in ("system-out", "system-err")
                  for child in element.findall(tag) if child.text]
        if output:
            captured.setdefault(case.nodeid, []).extend(output)
    return list(cases.values()), [(nodeid, "\n".join(parts)) for nodeid, parts in captured.items()]


def _case(element: ElementTree.Element) -> TestCase:
    file = (element.get("file") or "").replace("\\", "/")
    name = element.get("name") or ""
    if not file or not name:
        raise ValueError("a JUnit testcase without file or name; run pytest with -o junit_family=xunit1")
    classname = element.get("classname") or ""
    module = file[:-3].replace("/", ".") if file.endswith(".py") else None
    inner = classname[len(module) + 1:].split(".") if module and classname.startswith(module + ".") else []
    nodeid = "::".join([file, *inner, name])
    outcome, message = PASSED, ""
    for tag, result in (("failure", FAILED), ("error", ERROR), ("skipped", SKIPPED)):
        child = element.find(tag)
        if child is not None and _RANK[result] > _RANK[outcome]:
            outcome = result
            parts = [child.get("message") or "", (child.text or "").strip()]
            # Masked before it is cut short, so no part of a card number reaches the defect
            # evidence or test_report.json (S4.3; risk R9).
            message = mask_card_numbers("\n".join(p for p in parts if p))[:_MAX_MESSAGE]
    line = element.get("line")
    number = int(line) + 1 if line is not None and line.isdigit() else None  # pytest counts from 0
    return TestCase(nodeid, outcome, message, file, number)


# --------------------------------------------------------------------------- coverage

def changed_line_coverage(coverage: Mapping | None,
                          changed: Mapping[str, set[int]]) -> tuple[float | None, dict[str, list[int]]]:
    """The fraction of changed source lines the tests ran, and the lines they missed per file.

    Only lines coverage.py counts as statements are measured (a continuation line or ``else:``
    is neither run nor missed). A changed file coverage never saw was not imported, so all its
    changed lines are gaps. No coverage data, or no measurable changed line, is ``None``: "not
    measured", never 0 % or 100 %."""
    files = coverage.get("files") if isinstance(coverage, Mapping) else None
    if not isinstance(files, Mapping):
        return None, {}
    measured = {str(path).replace("\\", "/").removeprefix("./"): data for path, data in files.items()}
    total = covered = 0
    gaps: dict[str, list[int]] = {}
    for path, lines in changed.items():
        data = measured.get(path)
        if not isinstance(data, Mapping):
            total += len(lines)
            if lines:
                gaps[path] = sorted(lines)
            continue
        executed = set(data.get("executed_lines") or [])
        missing = set(data.get("missing_lines") or [])
        total += len(lines & (executed | missing))
        covered += len(lines & executed)
        if lines & missing:
            gaps[path] = sorted(lines & missing)
    return (covered / total if total else None), gaps


# --------------------------------------------------------------------------- running pytest

def run_pytest(sandbox: Sandbox, *, targets: Sequence[str] | None = None, coverage: bool = True,
               timeout: float = DEFAULT_TIMEOUT,
               generated_assertions: _AssertionSites | None = None) -> PytestRun:
    """Run pytest once in ``sandbox``: the whole suite, or only ``targets`` (node ids)."""
    reports = _report_dir(sandbox)
    junit = reports / "junit.xml"
    evidence = reports / "failure-attribution.json"
    # junit_logging and log_level: keep every test's output and log records, from DEBUG up, in
    # the report for S4.3 (a card number logged at INFO must not slip under the default WARNING).
    # The project's own settings cannot turn that off: passing tests' output is kept
    # (junit_log_passing_tests) and output is captured even under an "addopts = -s".
    launcher = [*_ATTRIBUTION_PYTEST, str(evidence)] if generated_assertions else list(PYTEST)
    argv = [*launcher, "-q", "-p", "no:cacheprovider", "--rootdir", str(sandbox.root),
            "-o", "junit_family=xunit1", "-o", "junit_logging=all", "-o", "junit_log_passing_tests=true",
            "-o", "log_level=DEBUG", "--capture=fd", f"--junitxml={junit}"]
    coverage_json = reports / "coverage.json"
    measure = coverage and importlib.util.find_spec("pytest_cov") is not None
    if measure:
        rc = reports / "coveragerc"
        rc.write_text(f"[run]\nrelative_files = True\ndata_file = {reports / '.coverage'}\n", encoding="utf-8")
        argv += ["--cov=.", f"--cov-config={rc}", f"--cov-report=json:{coverage_json}"]
    if targets:
        argv += ["--", *_checked_targets(targets)]
    result = sandbox.run(argv, timeout=timeout, allowed=ALLOWED)
    cases, captured = _read_junit(junit)
    if generated_assertions:
        cases = _attribute_failures(cases, _read_json(evidence), generated_assertions, sandbox.root)
    if captured is not None and logging_switched_off(sandbox.root):
        captured = None  # log records were never captured, so S4.3's scan cannot clear them
    return PytestRun(argv, result, cases, _read_coverage(coverage_json) if measure else None, captured=captured)


_NO_LOGGING = re.compile(r"no:logging|set_blocked\(\s*['\"]logging")
_PYTEST_CONFIGS = ("pytest.ini", ".pytest.ini", "pyproject.toml", "tox.ini", "setup.cfg")


def logging_switched_off(root: Path) -> bool:
    """Whether the project switches off pytest's logging plugin (``-p no:logging`` in its
    pytest settings, or a conftest that blocks it). A later ``-p logging`` cannot undo that, so
    the captured output then lacks every log record. Unreadable settings count as switched off."""
    files = [root / name for name in _PYTEST_CONFIGS] + sorted(root.rglob("conftest.py"))
    for path in files:
        try:
            if path.is_symlink() or not path.is_file():
                continue
            with path.open("rb") as stream:
                text = stream.read(_MAX_REPORT_BYTES).decode("utf-8", errors="replace")
        except OSError:
            return True
        if _NO_LOGGING.search(text):
            return True
    return False


def run_tests(sandbox: Sandbox, *, flaky_reruns: int, timeout: float = DEFAULT_TIMEOUT,
              budget: Budget | None = None, generated: Mapping[str, str] | None = None) -> PytestRun:
    """The whole suite with coverage, then each failing test re-run up to ``flaky_reruns`` times
    and settled by outcome and failure attribution. Coverage is from the first run.

    With a ``budget`` (S0.8, ADR-0007), each run's timeout is cut to the time left. The first
    run and the first re-run of each failure are required: if either cannot run, or is cut
    short by the budget, ``BudgetExceeded`` is raised. Later re-runs are best-effort: a round
    starts only if the slowest round so far still fits, and the skipped rounds are counted in
    ``extra_reruns_skipped``."""
    options = {"generated_assertions": {
        path: {(node.lineno, node.col_offset) for node in ast.walk(ast.parse(source))
               if isinstance(node, ast.Assert)}
        for path, source in generated.items()
    }} if generated else {}
    first = _required_run(sandbox, budget, timeout, "the test run", coverage=True, **options)
    rounds, slowest, skipped = 0, 0.0, 0
    # What the re-runs printed and logged is scanned too: a test can log a card number only on
    # its second try. A re-run whose output could not be read leaves the output incomplete.
    rerun_output: list[tuple[str, str]] = []
    output_complete = True

    def rerun(nodeids: list[str]) -> RerunRound:
        nonlocal rounds, slowest, skipped, output_complete
        rounds += 1
        if rounds > 1 and budget is not None and not budget.has_time(slowest):
            skipped += 1
            return RerunRound(budget_skipped=nodeids)
        began = budget.elapsed() if budget is not None else 0.0
        usable = [n for n in nodeids if _inside(sandbox.root, n)]
        cases: list[TestCase] = []
        for start in range(0, len(usable), _RERUN_BATCH):
            batch = usable[start:start + _RERUN_BATCH]
            if rounds == 1:
                run = _required_run(sandbox, budget, timeout, "re-running the failed tests", targets=batch, **options)
            else:
                limit = timeout if budget is None else min(timeout, budget.seconds_left())
                run = run_pytest(sandbox, targets=batch, coverage=False, timeout=limit, **options)
                if run.result.timed_out and limit < timeout:
                    skipped += 1  # cut short by the budget: this round gives no evidence
                    return RerunRound(cases, budget_skipped=usable[start:])
            if _pytest_status(run)[0] != ERROR and all(case.nodeid in batch for case in run.cases):
                cases += run.cases
            if run.captured is None:
                output_complete = False
            else:
                rerun_output.extend(run.captured)
        if budget is not None:
            slowest = max(slowest, budget.elapsed() - began)  # measured on the budget's clock
        return RerunRound(cases)

    settled = rerun_failures(first, rerun, flaky_reruns)
    captured = [*first.captured, *rerun_output] if first.captured is not None and output_complete else None
    return replace(settled, extra_reruns_skipped=skipped, captured=captured)


def _required_run(sandbox: Sandbox, budget: Budget | None, timeout: float, what: str, *,
                  targets: Sequence[str] | None = None, coverage: bool = False,
                  generated_assertions: _AssertionSites | None = None) -> PytestRun:
    """A pytest run the verdict needs. Raises ``BudgetExceeded`` when there is no time left for
    it, or when it timed out because the budget cut its timeout."""
    limit = timeout if budget is None else budget.timeout(timeout, what)
    options = {"generated_assertions": generated_assertions} if generated_assertions else {}
    run = run_pytest(sandbox, targets=targets, coverage=coverage, timeout=limit, **options)
    if run.result.timed_out and limit < timeout:
        raise BudgetExceeded(f"{what} did not finish within the {budget.max_seconds:g} s budget")
    return run


def pytest_checks(run: PytestRun | None, *, isolated: bool) -> list[CheckRecord]:
    """The required check records for the verdict: ``sandbox_isolation`` (not run when the
    sandbox had no network isolation, so the verdict is inconclusive) and ``pytest``."""
    isolation = CheckRecord("sandbox_isolation", "passed", True) if isolated else CheckRecord(
        "sandbox_isolation", "not_run", True, "no network isolation (sandbox.allow_unisolated)")
    status, detail = _pytest_status(run)
    return [isolation, CheckRecord("pytest", status, required=True, detail=detail)]


def _pytest_status(run: PytestRun | None) -> tuple[str, str | None]:
    if run is None:
        return "not_run", "the tests did not run"
    if run.result.timed_out:
        return "error", "pytest timed out"
    if run.result.returncode not in (0, 1):
        return "error", f"pytest exited with code {run.result.returncode}"
    if not run.cases:
        return "error", "no test results (JUnit report missing, unreadable or empty)"
    # The report and the exit code come from the same first run (a flaky test failed in it).
    # Code under test runs inside pytest and can rewrite the report, so they must agree.
    failed = any(case.outcome in (FAILED, ERROR, FLAKY) for case in run.cases)
    if failed != (run.result.returncode == 1):
        return "error", f"the JUnit report does not match pytest's exit code {run.result.returncode}"
    return ("findings" if failed else "passed"), None


def _report_dir(sandbox: Sandbox) -> Path:
    n = 1
    while (sandbox.temp / f"reports-{n}").exists():
        n += 1
    folder = sandbox.temp / f"reports-{n}"
    folder.mkdir()
    return folder


def _checked_targets(targets: Sequence[str]) -> list[str]:
    for target in targets:
        if not isinstance(target, str) or not target or target.startswith("-") or "\0" in target:
            raise ValueError(f"not a test node id: {target!r}")
    return list(targets)


def _inside(root: Path, nodeid: str) -> bool:
    """A node id from the report names a test file inside the copy (the report is untrusted)."""
    file = nodeid.split("::", 1)[0]
    if not file or file.startswith("-") or "\0" in nodeid or PurePosixPath(file).is_absolute():
        return False
    path = (root / file).resolve()
    return path.is_file() and root.resolve() in path.parents


def _read_cases(junit: Path) -> list[TestCase]:
    return _read_junit(junit)[0]


def _read_junit(junit: Path) -> tuple[list[TestCase], list[tuple[str, str]] | None]:
    """The tests and their captured output; no tests and ``None`` (not read) for a report that
    is missing, too large or cannot be trusted."""
    text = _read_report(junit)
    if text is None:
        return [], None
    try:
        return _parse_report(text)
    except ValueError:
        return [], None


def _attribute_failures(cases: list[TestCase], evidence: dict | None, generated: _AssertionSites,
                        root: Path) -> list[TestCase]:
    # These reports share a subprocess. Agreement catches missing results and inconsistent
    # records, but does not authenticate either report against code executing inside pytest.
    records = evidence or {}
    checked = []
    seen = {case.nodeid for case in cases}
    for case in cases:
        if case.file in generated and case.outcome in (PASSED, FAILED):
            record = records.get(case.nodeid)
            matches = (isinstance(record, dict) and record.get("test_file") == case.file
                       and record.get("outcome") == case.outcome)
            if case.outcome == FAILED:
                attribution = _failure_attribution(record, generated, root) if matches else UNATTRIBUTED
                case = replace(case, attribution=attribution)
            elif not matches:
                case = replace(case, outcome=ERROR, attribution=UNATTRIBUTED,
                               message="The generated test result lacks matching call-phase evidence.")
        checked.append(case)
    for nodeid in sorted(records.keys() - seen):
        record = records[nodeid]
        file = nodeid.split("::", 1)[0]
        if (file in generated and isinstance(record, dict) and record.get("test_file") == file
                and record.get("outcome") in (PASSED, FAILED)):
            checked.append(TestCase(nodeid, ERROR, "The generated test call is missing from JUnit.",
                                    file, None, attribution=UNATTRIBUTED))
    return checked


def _failure_attribution(record: object, generated: _AssertionSites, root: Path) -> str:
    if not isinstance(record, dict):
        return UNATTRIBUTED
    origin, line = record.get("file"), record.get("line")
    assertion, helper = record.get("assertion"), record.get("helper_assertion")
    chained = record.get("chained")
    if (not isinstance(origin, str) or type(line) is not int or line < 1
            or type(assertion) is not bool or type(helper) is not bool or type(chained) is not bool):
        return UNATTRIBUTED
    path = PurePosixPath(origin)
    if (path.as_posix() != origin or ".." in path.parts or path.suffix != ".py"
            or "\\" in origin or ":" in origin):
        return UNATTRIBUTED
    try:
        if not _inside(root, origin):
            return UNATTRIBUTED
        source = _read_report(root / origin)
        if source is None or line > len(source.splitlines()):
            return UNATTRIBUTED
    except (OSError, RuntimeError, ValueError):
        return UNATTRIBUTED
    if origin in generated:
        if chained and not (helper and _is_product_source(record.get("caught_file"), root)):
            return UNATTRIBUTED
        column = record.get("column")
        if helper or (assertion and type(column) is int and (line, column) in generated[origin]):
            return BEHAVIOR_ASSERTION
        if assertion and column is None:
            return UNATTRIBUTED
        return TEST_CODE
    if _is_test(path):
        return UNATTRIBUTED if assertion or helper or chained else TEST_CODE
    return PRODUCT_EXCEPTION if _is_product_source(origin, root) else UNATTRIBUTED


def _is_product_source(origin: object, root: Path) -> bool:
    """Recognize the known app entry point and conventional source layout, not arbitrary helpers."""
    if not isinstance(origin, str) or not origin or "\\" in origin or ":" in origin:
        return False
    path = PurePosixPath(origin)
    if (path.as_posix() != origin or ".." in path.parts or path.suffix != ".py" or _is_test(path)
            or any(re.search(r"(?:^|_)(?:helpers?|fixtures?|conftest)(?:_|$)", part)
                   for part in (*path.parts[:-1], path.stem))):
        return False
    try:
        return (origin == "app.py" or path.parts[0] == "src") and _inside(root, origin)
    except (OSError, RuntimeError, ValueError):
        return False


def _read_json(path: Path) -> dict | None:
    text = _read_report(path)
    if text is None:
        return None
    try:
        data = json.loads(text)
    except (ValueError, RecursionError):
        return None
    return data if isinstance(data, dict) else None


def _read_coverage(path: Path) -> dict | None:
    data = _read_json(path)
    return data if isinstance(data, dict) and isinstance(data.get("files"), dict) else None


def _read_report(path: Path) -> str | None:
    try:
        if not path.is_file() or path.is_symlink() or path.stat().st_size > _MAX_REPORT_BYTES:
            return None
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
