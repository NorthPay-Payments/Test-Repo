"""Running tests and measuring changed lines (story S2.2); result types shared with S2.3."""

from .diffparse import (
    DiffError,
    FileChange,
    changed_source_lines,
    parse_unified_diff,
    workspace_changes,
)
from .results import (
    ERROR,
    FAILED,
    FLAKY,
    OUTCOMES,
    PASSED,
    SKIPPED,
    PytestRun,
    TestCase,
    rerun_failures,
    settle_outcome,
)
from .runner import (
    ALLOWED,
    DEFAULT_TIMEOUT,
    PYTEST,
    changed_line_coverage,
    parse_captured,
    parse_junit,
    pytest_checks,
    run_pytest,
    run_tests,
)

__all__ = [
    "ALLOWED",
    "DEFAULT_TIMEOUT",
    "ERROR",
    "FAILED",
    "FLAKY",
    "OUTCOMES",
    "PASSED",
    "PYTEST",
    "SKIPPED",
    "DiffError",
    "FileChange",
    "PytestRun",
    "TestCase",
    "changed_line_coverage",
    "changed_source_lines",
    "parse_captured",
    "parse_junit",
    "parse_unified_diff",
    "pytest_checks",
    "rerun_failures",
    "run_pytest",
    "run_tests",
    "settle_outcome",
    "workspace_changes",
]
