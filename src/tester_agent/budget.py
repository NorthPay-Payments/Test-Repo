"""The Tester's budget (story S0.8, ADR-0007).

Team 4 gives every task ``budget.max_tokens`` and ``budget.max_seconds`` (20,000 and 120 for
the Tester). Both are hard limits: hitting one is ``failed`` / ``budget_exceeded`` (contract
section 5). The Tester spends them in ADR-0007's order:

1. **Required work:** generating the tests, running the existing and generated tests with one
   re-run of each failure (to tell a flaky test from a failing one), changed-line coverage,
   Bandit, the secret scans and the card-logging checks (S4.3). If any of it cannot run within the budget, ``BudgetExceeded``
   stops the run: never a verdict without its required checks.
2. **Best-effort work:** extra flaky re-runs (and mutation testing, should S3.1 be built after
   its cut). Each starts only if it still fits, judged from what this run has measured, and is
   otherwise reported as "not run". A check that did not run never counts as passed.

Predictions are measured, never guessed: the next model call is expected to cost as much as
the largest one so far, and the next re-run to take as long as the slowest one so far.
"""

from __future__ import annotations

from collections.abc import Callable
from time import perf_counter

# Seconds kept back at the end to write the reports and the result, so the Tester answers
# before Team 4's manager stops waiting at max_seconds.
FINISH_SECONDS = 5.0


class BudgetExceeded(Exception):
    """Required work cannot run within the budget: the result is failed / budget_exceeded."""


class Budget:
    """``max_tokens`` and ``max_seconds`` from the envelope, counted from ``start`` on ``clock``."""

    def __init__(self, max_tokens: int, max_seconds: float, *, start: float,
                 clock: Callable[[], float] = perf_counter, finish_seconds: float = FINISH_SECONDS) -> None:
        if isinstance(max_tokens, bool) or not isinstance(max_tokens, int) or max_tokens < 1:
            raise ValueError(f"max_tokens must be a whole number, 1 or more, got {max_tokens!r}")
        if isinstance(max_seconds, bool) or not isinstance(max_seconds, (int, float)) or not max_seconds > 0:
            raise ValueError(f"max_seconds must be a number above 0, got {max_seconds!r}")
        self.max_tokens = max_tokens
        self.max_seconds = float(max_seconds)
        self._start = start
        self._clock = clock
        self._finish = finish_seconds

    def elapsed(self) -> float:
        return self._clock() - self._start

    def seconds_left(self) -> float:
        """Seconds left for work, after keeping ``finish_seconds`` back for the result."""
        return self.max_seconds - self._finish - self.elapsed()

    def has_time(self, seconds: float) -> bool:
        """Whether a step predicted to take ``seconds`` still fits in the time left."""
        return self.seconds_left() >= seconds

    def has_tokens(self, tokens: int, used: int) -> bool:
        """Whether a step predicted to take ``tokens`` still fits, with ``used`` already spent."""
        return self.max_tokens - used >= tokens

    def require(self, what: str) -> float:
        """The seconds left for the required step ``what``. Raises ``BudgetExceeded`` when
        none are left."""
        left = self.seconds_left()
        if left <= 0:
            raise BudgetExceeded(f"no time left in the {self.max_seconds:g} s budget for {what}")
        return left

    def timeout(self, limit: float, what: str) -> float:
        """The timeout for the required step ``what``: its own ``limit``, cut to the time left."""
        return min(limit, self.require(what))

    def overrun(self, used_tokens: int) -> str | None:
        """Why the run went past a hard limit, or None. Checked before reporting a verdict."""
        if used_tokens > self.max_tokens:
            return f"used {used_tokens} tokens, over the budget of {self.max_tokens}"
        if self.elapsed() > self.max_seconds:
            return f"took {self.elapsed():.1f} s, over the budget of {self.max_seconds:g} s"
        return None


def repair_gate(budget: Budget, client, clock: Callable[[], float] = perf_counter) -> Callable[[], str | None]:
    """``may_continue`` for ``generate_tests``. Called before each repair attempt, it returns
    None when another attempt still fits, or the reason it does not. Another attempt is
    expected to cost as much as the largest attempt so far, in tokens and in seconds, both
    measured: tokens from the client's usage counter, seconds from ``clock``."""
    last_tokens, last_time = client.tokens_used, clock()
    most_tokens, most_seconds = 0, 0.0

    def may_continue() -> str | None:
        nonlocal last_tokens, last_time, most_tokens, most_seconds
        now, used = clock(), client.tokens_used
        most_tokens = max(most_tokens, used - last_tokens)
        most_seconds = max(most_seconds, now - last_time)
        last_tokens, last_time = used, now
        if not budget.has_tokens(most_tokens, used):
            return (f"another attempt would pass the token budget ({used} of {budget.max_tokens} used; "
                    f"the largest attempt took {most_tokens})")
        if not budget.has_time(most_seconds):
            return (f"another attempt would not finish in time ({budget.seconds_left():.1f} s left; "
                    f"the longest attempt took {most_seconds:.1f} s)")
        return None

    return may_continue
