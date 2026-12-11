"""S0.8: spend the budget in ADR-0007's order (T0.8.1 budget guard, T0.8.2 measured metrics).

Team 4's budget is a hard limit (contract section 5): required work that cannot fit is
``failed`` / ``budget_exceeded``; best-effort work is skipped first and reported as not run.
"""

from __future__ import annotations

import io
import json
import urllib.error
from dataclasses import replace
from types import SimpleNamespace

import pytest

from tester_agent import pipeline
from tester_agent.budget import FINISH_SECONDS, Budget, BudgetExceeded, repair_gate
from tester_agent.execution import PytestRun, TestCase, run_tests
from tester_agent.execution import runner as runner_module
from tester_agent.generation.generator import generate_tests
from tester_agent.llm.clients import GEMINI_API, GeminiLLM, LLMClient, MockLLM, ReplayLLM
from tester_agent.pipeline import TesterAgent
from tester_agent.tools import CommandResult, Sandbox


class Clock:
    """A clock the test moves by hand."""

    def __init__(self, now: float = 100.0):
        self.now = now

    def __call__(self) -> float:
        return self.now


def budget(max_tokens=20_000, max_seconds=120, *, clock=None, start=100.0):
    return Budget(max_tokens, max_seconds, start=start, clock=clock or Clock(start))


# --------------------------------------------------------------------------- Budget


@pytest.mark.parametrize("tokens, seconds", [
    (0, 120), (-1, 120), (True, 120), (1.5, 120), ("20000", 120),
    (20_000, 0), (20_000, -1), (20_000, True), (20_000, "120"), (20_000, float("nan")),
])
def test_a_budget_needs_real_limits(tokens, seconds):
    with pytest.raises(ValueError):
        Budget(tokens, seconds, start=0.0)


def test_the_smallest_budget_is_accepted():
    small = Budget(1, 0.5, start=0.0, clock=Clock(0.0))
    assert (small.max_tokens, small.max_seconds) == (1, 0.5)


def test_seconds_left_keeps_the_finish_time_back():
    clock = Clock(100.0)
    b = budget(clock=clock)
    assert b.seconds_left() == 120 - FINISH_SECONDS
    clock.now = 130.0
    assert b.elapsed() == 30.0 and b.seconds_left() == 120 - FINISH_SECONDS - 30


def test_the_finish_time_can_be_set():
    b = Budget(100, 60, start=0.0, clock=Clock(10.0), finish_seconds=0.0)
    assert b.seconds_left() == 50.0


def test_time_and_tokens_fit_up_to_and_including_the_limit():
    b = budget(max_tokens=1_000, max_seconds=60)  # 55 s left
    assert b.has_time(55.0) and not b.has_time(55.01)
    assert b.has_tokens(400, 600) and not b.has_tokens(401, 600)
    assert b.has_tokens(0, 1_000) and not b.has_tokens(0, 1_001)


def test_time_and_tokens_are_judged_separately():
    """Out of time is not out of tokens, and the other way round."""
    late = budget(max_tokens=1_000, max_seconds=60, clock=Clock(170.0))  # 15 s past the limit
    assert late.has_tokens(1_000, 0) and not late.has_time(0.0)
    assert budget(max_tokens=10).has_time(50.0) and not budget(max_tokens=10).has_tokens(11, 0)


def test_a_required_step_gets_its_own_limit_cut_to_the_time_left():
    clock = Clock(100.0)
    b = budget(max_seconds=60, clock=clock)  # 55 s left
    assert b.require("the scans") == 55.0
    assert b.timeout(300.0, "the test run") == 55.0
    assert b.timeout(20.0, "the test run") == 20.0
    almost = budget(max_seconds=60, clock=Clock(154.5))  # half a second left: still a step's worth
    assert almost.require("the scans") == 0.5


@pytest.mark.parametrize("spent", [55.0, 70.0])
def test_a_required_step_without_time_left_raises(spent):
    b = budget(max_seconds=60, clock=Clock(100.0 + spent))
    with pytest.raises(BudgetExceeded, match=r"^no time left in the 60 s budget for the test run$"):
        b.timeout(300.0, "the test run")


def test_overrun_names_the_limit_that_was_passed():
    clock = Clock(100.0)
    b = budget(max_tokens=1_000, max_seconds=60, clock=clock)
    assert b.overrun(1_000) is None
    assert b.overrun(1_001) == "used 1001 tokens, over the budget of 1000"
    clock.now = 160.0
    assert b.overrun(0) is None  # exactly at the limit is not past it
    clock.now = 160.5
    assert b.overrun(0) == "took 60.5 s, over the budget of 60 s"


# --------------------------------------------------------------------------- repair gate


class Counting:
    tokens_used = 0


def test_a_repair_goes_ahead_while_the_largest_attempt_still_fits():
    client, clock = Counting(), Clock(100.0)
    gate = repair_gate(budget(clock=clock), client, clock)
    client.tokens_used, clock.now = 3_000, 110.0
    assert gate() is None


def test_the_gate_refuses_a_repair_that_would_pass_the_token_budget():
    client, clock = Counting(), Clock(100.0)
    gate = repair_gate(budget(clock=clock), client, clock)
    client.tokens_used = 10_000  # the first attempt took 10,000: another fits exactly
    assert gate() is None
    client.tokens_used = 15_000  # the second took 5,000, but the next may take 10,000 again
    assert gate() == ("another attempt would pass the token budget (15000 of 20000 used; "
                      "the largest attempt took 10000)")


def test_attempt_costs_are_counted_from_where_the_client_started():
    """The client had already spent 2,000 tokens; the second attempt is the largest (10,000)."""
    client, clock = Counting(), Clock(100.0)
    client.tokens_used = 2_000
    gate = repair_gate(budget(clock=clock), client, clock)
    client.tokens_used = 4_000   # first attempt: 2,000
    assert gate() is None
    client.tokens_used = 14_000  # second attempt: 10,000, so a third (14,000 + 10,000) cannot fit
    assert "the largest attempt took 10000" in gate()


def test_the_gate_refuses_a_repair_that_would_not_finish_in_time():
    client, clock = Counting(), Clock(100.0)
    gate = repair_gate(budget(clock=clock), client, clock)  # 115 s for work
    clock.now = 160.0  # the attempt took 60 s: 55 s left
    assert gate() == "another attempt would not finish in time (55.0 s left; the longest attempt took 60.0 s)"


def test_attempt_times_are_measured_from_when_the_gate_was_made():
    """A clock near zero: an attempt from 2 s to 62 s took 60 s."""
    client, clock = Counting(), Clock(2.0)
    gate = repair_gate(budget(clock=clock, start=0.0), client, clock)  # 113 s left
    clock.now = 62.0  # 53 s left, and the next attempt may take 60
    assert "the longest attempt took 60.0 s" in gate()


def test_a_free_attempt_predicts_nothing():
    """A replayed reply costs no tokens and no time: with every token used and half a second
    left, another free attempt still fits."""
    client, clock = Counting(), Clock(100.0)
    client.tokens_used = 20_000
    b = Budget(20_000, 60, start=40.5, clock=clock, finish_seconds=0.0)  # 0.5 s left
    gate = repair_gate(b, client, clock)
    assert gate() is None  # the attempt took 0 s and 0 tokens


def test_the_prediction_is_the_largest_attempt_so_far_not_the_last():
    client, clock = Counting(), Clock(100.0)
    gate = repair_gate(budget(clock=clock), client, clock)
    client.tokens_used, clock.now = 8_000, 140.0   # 8,000 tokens, 40 s
    assert gate() is None
    client.tokens_used, clock.now = 9_000, 141.0   # 1,000 tokens, 1 s: still predicts 8,000
    assert gate() is None
    client.tokens_used = 12_001                    # 3,001 more: 12,001 + 8,000 > 20,000
    assert "the largest attempt took 8000" in gate()


def test_the_time_prediction_is_the_longest_attempt_so_far_not_the_last():
    """Seconds follow the same rule as tokens: a short attempt after a long one still
    predicts the long one."""
    client, clock = Counting(), Clock(100.0)
    gate = repair_gate(budget(clock=clock), client, clock)  # 115 s for work
    clock.now = 150.0  # the first attempt took 50 s: 65 s left
    assert gate() is None
    clock.now = 170.0  # the second took 20 s: 45 s left, but the next may take 50 again
    assert gate() == "another attempt would not finish in time (45.0 s left; the longest attempt took 50.0 s)"


# --------------------------------------------------------------------------- generation


class Replies(LLMClient):
    """A model client that returns its replies in order and counts ``tokens`` per reply."""

    def __init__(self, *replies, tokens=0, unreported=0):
        self.replies = list(replies)
        self.per_reply = tokens
        self.tokens_used = 0
        self.unreported = unreported
        self.prompts = []

    def generate(self, prompt):
        self.prompts.append(prompt)
        self.tokens_used += self.per_reply
        return self.replies.pop(0)


def _generate(client, tmp_path, may_continue):
    (tmp_path / "tests").mkdir(exist_ok=True)
    return generate_tests(client, lambda feedback: "prompt", repo=tmp_path, write_roots=["tests/"],
                          criterion_ids=["AC1"], max_iterations=2, may_continue=may_continue)


def test_generation_stops_before_a_repair_the_gate_refuses(tmp_path):
    client = Replies("not json", "not json", "not json")
    asked = []

    def gate():
        asked.append(True)
        return "no budget left"

    result = _generate(client, tmp_path, gate)
    assert (result.attempts, result.stopped, len(client.prompts), len(asked)) == (1, "no budget left", 1, 1)
    assert not result.ok and result.problems  # the last attempt's problems are kept


def test_the_gate_is_asked_before_each_repair_and_never_before_the_first_attempt(tmp_path):
    asked = []

    def gate():
        asked.append(True)

    result = _generate(Replies("not json", "not json", "not json"), tmp_path, gate)
    assert (result.attempts, result.stopped, len(asked)) == (3, None, 2)


# --------------------------------------------------------------------------- Gemini


class FakeOpener:
    def __init__(self, *outcomes):
        self.outcomes = list(outcomes)
        self.timeouts = []

    def __call__(self, request, timeout):
        self.timeouts.append(timeout)
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, BaseException):
            raise outcome
        return io.BytesIO(outcome)


def _reply(usage=True):
    data = {"candidates": [{"content": {"parts": [{"text": '{"files": []}'}]}}]}
    if usage:
        data["usageMetadata"] = {"totalTokenCount": 120}
    return json.dumps(data).encode("utf-8")


def _gemini(*outcomes, left=None):
    opener, sleeps = FakeOpener(*outcomes), []
    gemini = GeminiLLM("test-key-not-real", "gemini-test", opener=opener, sleep=sleeps.append)
    if left is not None:
        gemini.time_left = lambda: left
    return gemini, opener, sleeps


@pytest.mark.parametrize("left, timeout", [(None, 30.0), (100.0, 30.0), (12.5, 12.5), (0.5, 0.5)])
def test_a_model_call_is_cut_to_the_time_left(left, timeout):
    gemini, opener, _ = _gemini(_reply(), left=left)
    gemini.generate("Write tests")
    assert opener.timeouts == [timeout]


@pytest.mark.parametrize("left", [0.0, -3.0])
def test_no_model_call_without_time_left(left):
    gemini, opener, _ = _gemini(_reply(), left=left)
    with pytest.raises(BudgetExceeded, match="no time left in the budget for another call to Gemini"):
        gemini.generate("Write tests")
    assert opener.timeouts == []


def test_a_retry_wait_that_uses_up_the_budget_stops_instead_of_waiting():
    overloaded = urllib.error.HTTPError(GEMINI_API, 503, "busy", {}, io.BytesIO(b"{}"))
    gemini, opener, sleeps = _gemini(overloaded, _reply(), left=2.0)  # the first wait is 2.0 s
    with pytest.raises(BudgetExceeded):
        gemini.generate("Write tests")
    assert sleeps == [] and len(opener.timeouts) == 1


def test_a_retry_that_fits_waits_then_calls_again():
    overloaded = urllib.error.HTTPError(GEMINI_API, 503, "busy", {}, io.BytesIO(b"{}"))
    gemini, opener, sleeps = _gemini(overloaded, _reply(), left=20.0)
    assert gemini.generate("Write tests") == '{"files": []}'
    assert sleeps == [2.0] and opener.timeouts == [20.0, 20.0]


def test_each_retry_waits_twice_as_long_while_it_fits():
    overloaded = [urllib.error.HTTPError(GEMINI_API, 503, "busy", {}, io.BytesIO(b"{}")) for _ in range(3)]
    opener, sleeps = FakeOpener(*overloaded, _reply()), []
    gemini = GeminiLLM("test-key-not-real", "gemini-test", opener=opener, sleep=sleeps.append, retries=3)
    gemini.time_left = lambda: 100.0
    gemini.generate("Write tests")
    assert sleeps == [2.0, 4.0, 8.0] and opener.timeouts == [30.0] * 4


def test_clients_that_call_no_model_have_nothing_unreported(tmp_path):
    (tmp_path / "NP-1.json").write_text("{}", encoding="utf-8")
    assert MockLLM().unreported == 0 and ReplayLLM(tmp_path, "NP-1", "T1").unreported == 0


def test_a_reply_without_a_token_count_is_counted_not_estimated():
    gemini, _, _ = _gemini(_reply(usage=False), _reply())
    gemini.generate("a")
    gemini.generate("b")
    assert (gemini.tokens_used, gemini.unreported) == (120, 1)


# --------------------------------------------------------------------------- runner

APP = "def add(a, b):\n    return a + b\n"
TESTS = "from app import add\n\n\ndef test_ok():\n    assert add(1, 2) == 3\n\n\ndef test_bad():\n" \
        "    assert add(1, 1) == 3\n"
OK, BAD = "tests/test_app.py::test_ok", "tests/test_app.py::test_bad"


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "project"
    (root / "tests").mkdir(parents=True)
    (root / "app.py").write_text(APP, encoding="utf-8")
    (root / "tests" / "test_app.py").write_text(TESTS, encoding="utf-8")
    return root


@pytest.fixture
def scripted_time(monkeypatch):
    """Real pytest runs; each one moves the budget's clock on by the next scripted number of seconds."""
    clock = Clock(0.0)
    real = runner_module.run_pytest

    def install(*seconds, spent=0.0):
        steps = list(seconds)
        clock.now = spent

        def timed(*args, **kwargs):
            run = real(*args, **kwargs)
            clock.now += steps.pop(0)
            return run

        monkeypatch.setattr(runner_module, "run_pytest", timed)
        return Budget(20_000, 60, start=0.0, clock=clock)  # 55 s for work

    return install


@pytest.mark.parametrize(("test_body", "attribution"), [
    (TESTS, "behavior_assertion"),
    (TESTS.replace("assert add(1, 1) == 3", "().get('id')"), "test_code"),
])
def test_best_effort_checks_are_skipped_first(project, scripted_time, test_body, attribution):
    """The first run and the first re-run are required and run; when the slowest re-run no
    longer fits, the extra re-runs are skipped and counted, never the required ones."""
    b = scripted_time(20.0, 35.0)  # after both: 0 s left, so the extra re-run cannot fit
    (project / "tests" / "test_app.py").write_text(test_body, encoding="utf-8")
    with Sandbox(project, allow_unisolated=True) as box:
        run = run_tests(box, flaky_reruns=2, timeout=120, budget=b, generated={"tests/test_app.py": test_body})
    bad = next(c for c in run.cases if c.nodeid == BAD)
    assert (bad.outcome, bad.reruns) == ("failed", ["failed"])
    assert (bad.attribution, bad.rerun_attributions) == (attribution, [attribution])
    assert run.extra_reruns_skipped == 1 and run.coverage is not None


def test_a_required_run_cut_short_by_the_budget_raises(project):
    (project / "tests" / "test_slow.py").write_text("import time\n\n\ndef test_slow():\n    time.sleep(60)\n",
                                                   encoding="utf-8")
    b = Budget(20_000, 3.0, start=0.0, clock=lambda: 0.0, finish_seconds=0.0)  # a 3 s cut
    with Sandbox(project, allow_unisolated=True) as box, \
            pytest.raises(BudgetExceeded, match=r"^the test run did not finish within the 3 s budget$"):
        run_tests(box, flaky_reruns=2, timeout=120, budget=b)


@pytest.fixture
def runs(monkeypatch, project):
    """Fake pytest runs: each takes the next ``(seconds, outcome of test_bad)``; ``None`` means it
    timed out. Gives back the budget's clock, the sandbox stand-in and each call's arguments."""
    clock, calls, script = Clock(0.0), [], []

    def fake(sandbox, *, targets=None, coverage=True, timeout):
        seconds, outcome, *origin = script.pop(0)
        calls.append({"targets": targets, "coverage": coverage, "timeout": timeout})
        clock.now += seconds
        if outcome is None:
            return PytestRun(["pytest"], CommandResult(["pytest"], None, "", "", seconds, timed_out=True), [], None)
        cases = [TestCase(BAD, outcome, "", "tests/test_app.py", 9, attribution=origin[0] if origin else None)]
        if targets is None:
            cases.insert(0, TestCase(OK, "passed", "", "tests/test_app.py", 5))
        code = 1 if outcome == "failed" else 0
        return PytestRun(["pytest"], CommandResult(["pytest"], code, "", "", seconds), cases,
                         {"files": {}} if coverage else None, captured=[(cases[0].nodeid, f"run {len(calls)}")])

    def install(*steps):
        script.extend(steps)
        return clock, SimpleNamespace(root=project), calls

    monkeypatch.setattr(runner_module, "run_pytest", fake)
    return install


def _budget_on(clock, spent=0.0):
    clock.now = spent
    return Budget(20_000, 60, start=0.0, clock=clock)  # 55 s for work


def _bad(run):
    return next(c for c in run.cases if c.nodeid == BAD)


@pytest.mark.parametrize("timeout, expected", [(120, [55, 45, 40]), (30, [30, 30, 30])])
def test_each_run_gets_its_own_timeout_cut_to_the_time_left(runs, timeout, expected):
    clock, box, calls = runs((10, "failed"), (5, "failed"), (5, "failed"))
    run_tests(box, flaky_reruns=2, timeout=timeout, budget=_budget_on(clock))
    assert [c["timeout"] for c in calls] == expected
    assert [c["coverage"] for c in calls] == [True, False, False] and calls[1]["targets"] == [BAD]


def test_without_a_budget_nothing_is_cut_or_skipped(runs):
    _, box, calls = runs((100, "failed"), (100, "failed"), (100, "failed"))
    run = run_tests(box, flaky_reruns=2, timeout=120)
    assert [c["timeout"] for c in calls] == [120, 120, 120]
    assert _bad(run).reruns == ["failed", "failed"] and run.extra_reruns_skipped == 0


@pytest.mark.parametrize("first, rerun, reruns, skipped", [
    (20, 10, ["failed", "failed"], 0),  # the re-run took 10 s and 25 s are left: the next fits
    (5, 30, ["failed"], 1),             # the re-run took 30 s and 20 s are left: it does not
])
def test_extra_rounds_follow_the_slowest_measured_round(runs, first, rerun, reruns, skipped):
    clock, box, _ = runs((first, "failed"), (rerun, "failed"), (1, "failed"))
    run = run_tests(box, flaky_reruns=2, timeout=120, budget=_budget_on(clock))
    assert _bad(run).reruns == reruns and run.extra_reruns_skipped == skipped


def test_a_free_round_predicts_nothing(runs):
    """The first re-run took no time and half a second is left: the next round still runs."""
    clock, box, calls = runs((54.5, "failed"), (0, "failed"), (0, "failed"))
    run = run_tests(box, flaky_reruns=2, timeout=120, budget=_budget_on(clock))
    assert _bad(run).reruns == ["failed", "failed"] and calls[2]["timeout"] == 0.5


def test_invalid_rerun_exit_cannot_confirm_reported_pass(runs, monkeypatch):
    clock, box, _ = runs((1, "failed", "behavior_assertion"), (1, "passed"))
    real = runner_module.run_pytest

    def invalid(*args, **kwargs):
        run = real(*args, **kwargs)
        return replace(run, result=replace(run.result, returncode=2)) if kwargs.get("targets") else run

    monkeypatch.setattr(runner_module, "run_pytest", invalid)
    run = run_tests(box, flaky_reruns=1, budget=_budget_on(clock))
    assert (_bad(run).outcome, _bad(run).attribution, _bad(run).reruns) == ("failed", "unattributed", [])


def test_a_best_effort_round_cut_short_by_the_budget_is_skipped(runs):
    clock, box, calls = runs((1, "failed", "behavior_assertion"), (1, "failed", "behavior_assertion"), (1, None))
    run = run_tests(box, flaky_reruns=2, timeout=120, budget=_budget_on(clock))
    assert calls[2]["timeout"] == 53 and run.extra_reruns_skipped == 1
    assert (_bad(run).outcome, _bad(run).reruns) == ("failed", ["failed"])
    assert _bad(run).attribution == "behavior_assertion"


def test_skipped_rounds_keep_the_first_runs_captured_output(runs):
    """S4.3 scans what the tests printed and logged in the first run and in each re-run that
    ran (review of #77); S0.8's skipped re-runs never replace it or lose it."""
    clock, box, _ = runs((1, "failed"), (1, "failed"), (1, None))
    run = run_tests(box, flaky_reruns=2, timeout=120, budget=_budget_on(clock))
    assert run.extra_reruns_skipped == 1
    assert run.captured == [(OK, "run 1"), ("tests/test_app.py::test_bad", "run 2")]


def test_a_best_effort_round_that_times_out_on_its_own_limit_is_not_a_skip(runs):
    clock, box, calls = runs((1, "failed", "behavior_assertion"), (1, "failed", "behavior_assertion"), (10, None))
    run = run_tests(box, flaky_reruns=2, timeout=10, budget=_budget_on(clock))
    assert calls[2]["timeout"] == 10 and run.extra_reruns_skipped == 0
    assert _bad(run).reruns == ["failed"]  # no evidence from that round, as without a budget
    assert _bad(run).attribution == "unattributed"


def test_a_required_rerun_cut_short_by_the_budget_raises(runs):
    clock, box, calls = runs((1, "failed"), (54, None))
    with pytest.raises(BudgetExceeded, match=r"^re-running the failed tests did not finish within the 60 s budget$"):
        run_tests(box, flaky_reruns=2, timeout=120, budget=_budget_on(clock))
    assert calls[1]["timeout"] == 54


def test_a_required_run_that_times_out_on_its_own_limit_is_not_a_budget_stop(runs):
    clock, box, _ = runs((10, None))
    run = run_tests(box, flaky_reruns=2, timeout=10, budget=_budget_on(clock))
    assert run.result.timed_out and run.cases == []  # an error check for the verdict, not budget_exceeded


@pytest.mark.parametrize("spent, steps, what", [
    (55.0, [], "the test run"),                         # no time for the first run
    (0.0, [(55, "failed")], "re-running the failed tests"),  # the run used it all: 0 s left
    (0.0, [(60, "failed")], "re-running the failed tests"),  # the run went 5 s over
])
def test_a_required_run_without_time_raises_budget_exceeded(runs, spent, steps, what):
    clock, box, calls = runs(*steps)
    with pytest.raises(BudgetExceeded, match=f"^no time left in the 60 s budget for {what}$"):
        run_tests(box, flaky_reruns=1, timeout=120, budget=_budget_on(clock, spent))
    assert len(calls) == len(steps)


# --------------------------------------------------------------------------- pipeline

CLASS = "tests/test_np101_refunds_generated.py::RefundCriteriaTests::"
PASSING = [
    ("tests/test_api.py::PaymentTests::test_create_and_capture", "passed"),
    (CLASS + "test_refund_one_cent_above_captured_returns_422", "passed"),
    (CLASS + "test_refund_exactly_remaining_balance_is_accepted", "passed"),
    (CLASS + "test_zero_refund_returns_422", "passed"),
]
ALL_LINES = {"files": {"app.py": {"executed_lines": list(range(1, 400)), "missing_lines": []}}}


@pytest.fixture
def env(make_env):
    return make_env("correct", commit_builder_change=False)


@pytest.fixture
def model(env, monkeypatch):
    """Swap the model client: ``model("not json", RECORDING, tokens=...)``. RECORDING is the
    valid NP-101 reply the fixtures were recorded with."""
    recording = (env.cfg.llm.responses_dir / "NP-101.T2.1.json").read_text(encoding="utf-8")

    def install(*replies, **kwargs):
        client = Replies(*[recording if r is RECORDING else r for r in replies], **kwargs)
        monkeypatch.setattr(pipeline, "_client", lambda llm, task: client)
        return client

    return install


RECORDING = object()


def _sandbox_returns(monkeypatch, cases, *, skipped=0, then=None):
    """Replace the sandboxed run; ``then`` runs inside it (for example, to move a clock)."""
    made = [TestCase(n, o, "AssertionError: boom" if o != "passed" else "", n.split("::")[0], 3) for n, o in cases]
    code = 1 if any(c.outcome != "passed" for c in made) else 0
    run = PytestRun(["pytest"], CommandResult(["pytest"], code, "", "", 0.1), made, ALL_LINES,
                    extra_reruns_skipped=skipped, captured=[])
    seen = {}

    def fake(repo, files, write_roots, config, support=None, *, budget=None):
        seen["budget"] = budget
        if then:
            then()
        return run, True

    monkeypatch.setattr(pipeline, "_run_in_sandbox", fake)
    return seen


def _checks(env, result):
    uri = next(a.uri for a in result.artifacts if a.type == "test_report")
    report = json.loads((env.cfg.artifacts.root / uri).read_text(encoding="utf-8"))
    return {c["name"]: c for c in report["checks"]}


def test_the_envelopes_budget_reaches_the_test_run(env, monkeypatch):
    seen = _sandbox_returns(monkeypatch, PASSING)
    result = TesterAgent(env.cfg).run(env.envelope(budget={"max_tokens": 9_000, "max_seconds": 90}))
    assert result.status == "succeeded", result.outputs.summary
    assert (seen["budget"].max_tokens, seen["budget"].max_seconds) == (9_000, 90.0)


def test_skipped_best_effort_checks_are_reported_as_not_run(env, monkeypatch):
    failing = CLASS + "test_refund_exactly_remaining_balance_is_accepted"
    _sandbox_returns(monkeypatch, [(n, "failed" if n == failing else o) for n, o in PASSING], skipped=1)
    result = TesterAgent(env.cfg).run(env.envelope())

    # The required checks ran, so the verdict stands: a failing test is a defect, not a budget stop.
    assert result.status == "failed" and result.errors[0].code == "defects_found"
    checks = _checks(env, result)
    assert checks["flaky_reruns"] == {
        "name": "flaky_reruns", "status": "not_run", "required": False,
        "detail": "1 extra re-run round(s) skipped to stay within the time budget"}
    assert checks["mutation"]["status"] == "not_run"
    assert {checks[n]["status"] for n in ("pytest", "static_analysis", "secret_scan")} == {"findings", "passed"}
    assert "flaky_reruns not run" in result.outputs.summary


def test_no_skipped_rerun_means_no_flaky_reruns_check(env, monkeypatch):
    _sandbox_returns(monkeypatch, PASSING)
    result = TesterAgent(env.cfg).run(env.envelope())
    assert "flaky_reruns" not in _checks(env, result)


def test_required_check_over_budget_fails_with_budget_exceeded(env, model, monkeypatch):
    """Each required stage the budget cannot cover ends the run with failed / budget_exceeded:
    before generating (no time), after generating (tokens over), and in the test run."""
    # No time at all: a 1 s budget is gone once 5 s are kept back for the result.
    seen = _sandbox_returns(monkeypatch, PASSING)
    result = TesterAgent(env.cfg).run(env.envelope(budget={"max_tokens": 20_000, "max_seconds": 1}))
    assert result.status == "failed" and result.errors[0].code == "budget_exceeded"
    assert result.errors[0].message == "no time left in the 1 s budget for generating tests"
    assert (result.metrics.iterations, result.metrics.tokens, result.outputs.tests_run) == (0, 0, 0)
    assert "budget" not in seen and result.artifacts == []
    assert "no verdict is given past the budget" in result.outputs.summary

    # Tokens over the limit after generation: nothing more runs.
    model(RECORDING, tokens=25_000)
    result = TesterAgent(env.cfg).run(env.envelope())
    assert result.status == "failed" and result.errors[0].code == "budget_exceeded"
    assert result.errors[0].message == "generating tests used 25000 tokens, over the budget of 20000"
    assert (result.metrics.iterations, result.metrics.tokens) == (1, 25_000) and "budget" not in seen


def test_no_time_left_for_the_scans_is_budget_exceeded(env, model, monkeypatch):
    """Generation took the run to 118 s of 120: under the limit, but no time is left for the
    required scans and test run, so neither starts."""
    clock = Clock(0.0)
    monkeypatch.setattr(pipeline, "perf_counter", clock)
    seen = _sandbox_returns(monkeypatch, PASSING)
    client = model(RECORDING)
    generate = client.generate

    def slow(prompt):
        clock.now = 118.0
        return generate(prompt)

    client.generate = slow
    result = TesterAgent(env.cfg).run(env.envelope())
    assert result.status == "failed" and result.errors[0].code == "budget_exceeded"
    assert result.errors[0].message == "no time left in the 120 s budget for the scans and the test run"
    assert "budget" not in seen and result.metrics.iterations == 1


def test_a_model_call_the_budget_stops_counts_as_an_attempt(env, model, monkeypatch):
    """The client stops a call for lack of time (GeminiLLM does this): failed / budget_exceeded,
    with the attempt and the tokens measured so far."""
    seen = _sandbox_returns(monkeypatch, PASSING)
    client = model(RECORDING, tokens=900)

    def out_of_time(prompt):
        client.tokens_used += 900
        raise BudgetExceeded("no time left in the budget for another call to Gemini")

    client.generate = out_of_time
    result = TesterAgent(env.cfg).run(env.envelope())
    assert result.status == "failed" and [(e.code, e.message) for e in result.errors] == [
        ("budget_exceeded", "no time left in the budget for another call to Gemini")]
    assert (result.metrics.iterations, result.metrics.tokens) == (1, 900) and "budget" not in seen


def test_a_test_run_the_budget_cuts_short_is_budget_exceeded(env, monkeypatch):
    def cut(*_args, **_kwargs):
        raise BudgetExceeded("the test run did not finish within the 120 s budget")

    monkeypatch.setattr(pipeline, "_run_in_sandbox", cut)
    result = TesterAgent(env.cfg).run(env.envelope())
    assert result.status == "failed" and [(e.code, e.message) for e in result.errors] == [
        ("budget_exceeded", "the test run did not finish within the 120 s budget")]
    assert result.outputs.tests_run == 0 and result.metrics.iterations == 1
    assert "Bandit, changed-line secret scanning and the card-logging rule ran" in result.outputs.summary


def test_a_repair_that_would_pass_the_token_budget_is_not_made(env, model, monkeypatch):
    seen = _sandbox_returns(monkeypatch, PASSING)
    client = model("not json", RECORDING, tokens=12_000)
    result = TesterAgent(env.cfg).run(env.envelope())

    assert result.status == "failed" and result.errors[0].code == "budget_exceeded"
    assert result.errors[0].message == (
        "stopped generating tests after 1 attempt(s): another attempt would pass the token budget "
        "(12000 of 20000 used; the largest attempt took 12000)")
    assert result.errors[1].code == "test_generation_failed"  # what the last attempt got wrong
    assert (len(client.prompts), result.metrics.iterations, result.metrics.tokens) == (1, 1, 12_000)
    assert "budget" not in seen


def test_at_most_ten_generation_problems_are_listed(env, model):
    """Twelve files outside the write scope: the budget stop leads, then the first ten problems."""
    files = [{"path": f"src/x{i}.py", "content": "def test_x():\n    assert True\n"} for i in range(12)]
    model(json.dumps({"files": files, "untestable": []}), "unused", tokens=12_000)
    result = TesterAgent(env.cfg).run(env.envelope())
    assert [e.code for e in result.errors] == ["budget_exceeded"] + ["test_generation_failed"] * 10


def test_a_repair_that_fits_is_made(env, model, monkeypatch):
    _sandbox_returns(monkeypatch, PASSING)
    model("not json", RECORDING, tokens=3_000)
    result = TesterAgent(env.cfg).run(env.envelope())
    assert result.status == "succeeded", result.outputs.summary
    assert (result.metrics.iterations, result.metrics.tokens) == (2, 6_000)


def test_metrics_are_measured_not_estimated(env, model, monkeypatch):
    """Tokens are the provider's counts (a reply without one is said so, never guessed),
    attempts are the attempts made, and seconds are the wall clock from start to result."""
    clock = Clock(1_000.0)
    monkeypatch.setattr(pipeline, "perf_counter", clock)
    _sandbox_returns(monkeypatch, PASSING, then=lambda: setattr(clock, "now", 1_003.5))
    model("not json", RECORDING, tokens=700, unreported=1)
    result = TesterAgent(env.cfg).run(env.envelope())

    assert result.status == "succeeded", result.outputs.summary
    assert (result.metrics.iterations, result.metrics.tokens, result.metrics.seconds) == (2, 1_400, 3.5)
    assert result.outputs.summary.endswith(
        "Token count incomplete: 1 model reply did not report usage, so metrics.tokens counts only "
        "the replies that did.")


def test_the_note_counts_every_reply_without_a_count(env, model, monkeypatch):
    _sandbox_returns(monkeypatch, PASSING)
    model(RECORDING, tokens=700, unreported=2)
    result = TesterAgent(env.cfg).run(env.envelope())
    assert "Token count incomplete: 2 model replies did not report usage" in result.outputs.summary


def test_every_count_reported_means_no_note(env, model, monkeypatch):
    _sandbox_returns(monkeypatch, PASSING)
    model(RECORDING, tokens=700)
    result = TesterAgent(env.cfg).run(env.envelope())
    assert result.status == "succeeded" and "Token count incomplete" not in result.outputs.summary


def test_a_client_without_the_unreported_counter_has_no_note(env, monkeypatch):
    """Team 4 or a test may hand in any object with generate() and tokens_used."""
    recording = (env.cfg.llm.responses_dir / "NP-101.T2.1.json").read_text(encoding="utf-8")

    class Plain:
        tokens_used = 50

        def generate(self, prompt):
            return recording

    monkeypatch.setattr(pipeline, "_client", lambda llm, task: Plain())
    _sandbox_returns(monkeypatch, PASSING)
    result = TesterAgent(env.cfg).run(env.envelope())
    assert result.status == "succeeded" and result.metrics.tokens == 50
    assert "Token count incomplete" not in result.outputs.summary


def test_a_replayed_reply_has_no_token_note(env, monkeypatch):
    _sandbox_returns(monkeypatch, PASSING)
    result = TesterAgent(env.cfg).run(env.envelope())  # the recorded reply: no model call, 0 tokens
    assert result.status == "succeeded" and result.metrics.tokens == 0
    assert "Token count incomplete" not in result.outputs.summary


def test_a_run_past_a_hard_limit_gives_no_verdict(env, monkeypatch):
    """The scans or the run took the Tester past max_seconds: no verdict, even a pass."""
    clock = Clock(0.0)
    monkeypatch.setattr(pipeline, "perf_counter", clock)
    _sandbox_returns(monkeypatch, PASSING, then=lambda: setattr(clock, "now", 130.0))
    result = TesterAgent(env.cfg).run(env.envelope())

    assert result.status == "failed" and result.errors[0].code == "budget_exceeded"
    assert result.errors[0].message == "the run took 130.0 s, over the budget of 120 s"
    assert result.outputs.tests_run == len(PASSING) and result.artifacts == []
