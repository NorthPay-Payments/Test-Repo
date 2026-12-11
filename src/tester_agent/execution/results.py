"""What one pytest run produced, and the flaky rule (stories S2.2 and S2.3).

S2.2's runner (T2.2.2) fills these from pytest's JUnit XML and coverage data; S2.3 turns them
into defects and report artifacts. Keeping the types here lets both stories build against
the same shape.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field, replace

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
    coverage data (``None`` when none was measured, which can never pass).

    ``captured``: what each test printed and logged (stdout, stderr and log records), as
    (node id, text) pairs, for S4.3's scan for card numbers in logs. ``None`` when it could not
    be read, which can never pass. It is raw output and may hold a card number, so it is only
    scanned, never written to a report or a result."""

    argv: list[str]
    result: CommandResult
    cases: list[TestCase]
    coverage: dict | None
    # Re-run rounds beyond the first that were skipped to stay within the time budget (S0.8).
    extra_reruns_skipped: int = 0
    captured: list[tuple[str, str]] | None = None  # pass by keyword: S0.8's field comes first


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


def rerun_failures(run: PytestRun, rerun: Callable[[list[str]], Iterable[TestCase]], times: int) -> PytestRun:
    """Re-run each failed or errored test up to ``times`` times (config ``checks.flaky_reruns``)
    and settle its outcome: ``flaky`` once a re-run ends differently, unchanged if every re-run
    ends the same way (S2.3 acceptance criteria).

    ``rerun`` runs the given node ids once, in the sandbox, and returns what pytest reported;
    S2.2's runner provides it. A test stops being re-run as soon as it is flaky. A test missing
    from a re-run's results (the run timed out, or collection broke) gains no re-run for that
    round: missing evidence never turns a failure into a flaky test."""
    if isinstance(times, bool) or not isinstance(times, int) or times < 0:
        raise ValueError(f"times must be a whole number of re-runs, 0 or more, got {times!r}")
    first = {case.nodeid: case.outcome for case in run.cases if case.outcome in _RERUN}
    if any(case.reruns for case in run.cases):
        raise ValueError("this run was already re-run")
    history: dict[str, list[str]] = {nodeid: [] for nodeid in first}
    pending = list(first)
    for _ in range(times):
        if not pending:
            break
        seen: dict[str, str] = {}
        for case in rerun(list(pending)):
            seen.setdefault(case.nodeid, case.outcome)
        for nodeid in pending:
            if nodeid in seen:
                history[nodeid].append(seen[nodeid])
        pending = [nodeid for nodeid in pending if settle_outcome(first[nodeid], history[nodeid]) != FLAKY]
    cases = [replace(case, outcome=settle_outcome(case.outcome, history[case.nodeid]), reruns=history[case.nodeid])
             if case.nodeid in history else case for case in run.cases]
    return replace(run, cases=cases)
