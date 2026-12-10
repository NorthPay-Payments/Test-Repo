"""Running tests and measuring changed lines (story S2.2); result types shared with S2.3."""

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

__all__ = [
    "ERROR",
    "FAILED",
    "FLAKY",
    "OUTCOMES",
    "PASSED",
    "SKIPPED",
    "PytestRun",
    "TestCase",
    "rerun_failures",
    "settle_outcome",
]
