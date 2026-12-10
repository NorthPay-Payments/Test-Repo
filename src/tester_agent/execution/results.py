"""What one pytest run produced, and the flaky rule (stories S2.2 and S2.3).

S2.2's runner (T2.2.2) fills these from pytest's JUnit XML and coverage data; S2.3 turns them
into defects and report artifacts. Keeping the types here lets both stories build against
the same shape.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

from tester_agent.tools import CommandResult

PASSED, FAILED, ERROR, SKIPPED, FLAKY = "passed", "failed", "error", "skipped", "flaky"
OUTCOMES = frozenset({PASSED, FAILED, ERROR, SKIPPED, FLAKY})
_RERUN = frozenset({FAILED, ERROR})  # only a failing test is re-run (S2.3)


@dataclass(frozen=True)
class TestCase:
    """One test as pytest reported it. ``outcome`` is settled after any re-runs (see
    ``settle_outcome``); ``reruns`` keeps the outcome of each extra run, in order."""

    __test__ = False  # a result type, not a pytest test class

    nodeid: str
    outcome: str
    message: str
    file: str | None
    line: int | None
    reruns: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        # A misspelt outcome must not quietly turn a failure into a pass: it is a Tester bug.
        for outcome in (self.outcome, *self.reruns):
            if outcome not in OUTCOMES:
                raise ValueError(f"unknown test outcome {outcome!r}; use one of {sorted(OUTCOMES)}")


@dataclass(frozen=True)
class PytestRun:
    """One pytest command in the sandbox: what ran, how it ended, each test, and the
    coverage data (``None`` when none was measured, which can never pass)."""

    argv: list[str]
    result: CommandResult
    cases: list[TestCase]
    coverage: dict | None


def settle_outcome(first: str, reruns: Sequence[str]) -> str:
    """The outcome to report for a test: a failing test is ``flaky`` only if a re-run ended
    differently; one that failed every time stays failed (S2.3 acceptance criteria)."""
    for outcome in (first, *reruns):
        if outcome not in OUTCOMES - {FLAKY}:
            raise ValueError(f"not a pytest outcome: {outcome!r}")
    if first not in _RERUN:
        if reruns:
            raise ValueError(f"only a failing test is re-run, but {first!r} has re-runs")
        return first
    return FLAKY if any(outcome != first for outcome in reruns) else first
