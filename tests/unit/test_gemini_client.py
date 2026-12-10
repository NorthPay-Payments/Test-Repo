"""The Gemini client (ADR-0003) and how the pipeline uses it. No test here reaches the network:
the HTTP call is replaced by a fake opener, and the pipeline tests replace the whole client."""

from __future__ import annotations

import io
import json
import urllib.error
from typing import ClassVar

import pytest

from tester_agent import pipeline
from tester_agent.llm.clients import (
    GEMINI_API,
    GeminiLLM,
    LLMClient,
    MockLLM,
    ProviderError,
    ReplayLLM,
)
from tester_agent.pipeline import TesterAgent

KEY = "test-key-not-real-0123456789"
CLASS = "tests/test_np101_refunds_generated.py::RefundCriteriaTests::"
PASSING = [  # one generated test per criterion, as in test_pipeline_wiring.py
    ("tests/test_api.py::PaymentTests::test_create_and_capture", "passed"),
    (CLASS + "test_refund_one_cent_above_captured_returns_422", "passed"),
    (CLASS + "test_refund_exactly_remaining_balance_is_accepted", "passed"),
    (CLASS + "test_zero_refund_returns_422", "passed"),
]
ALL_LINES = {"files": {"app.py": {"executed_lines": list(range(1, 400)), "missing_lines": []}}}


def reply(text='{"files": []}', tokens=120, **extra):
    data = {"candidates": [{"content": {"parts": [{"text": text}]}, "finishReason": "STOP"}],
            "usageMetadata": {"promptTokenCount": tokens - 20, "candidatesTokenCount": 20,
                              "totalTokenCount": tokens}}
    data.update(extra)
    return json.dumps(data).encode("utf-8")


def http_error(code):
    return urllib.error.HTTPError(GEMINI_API, code, "error", {}, io.BytesIO(b'{"error": {}}'))


class FakeOpener:
    """Stands in for urllib.request.urlopen: each call takes the next outcome (reply bytes
    or an exception) and records the request."""

    def __init__(self, *outcomes):
        self.outcomes = list(outcomes)
        self.requests = []

    def __call__(self, request, timeout):
        self.requests.append((request, timeout))
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, BaseException):
            raise outcome
        return io.BytesIO(outcome)


def client(*outcomes, **kwargs):
    opener = FakeOpener(*outcomes)
    sleeps = []
    gemini = GeminiLLM(kwargs.pop("key", KEY), kwargs.pop("model", "gemini-3.1-flash-lite"),
                       opener=opener, sleep=sleeps.append, **kwargs)
    return gemini, opener, sleeps


# --------------------------------------------------------------------------- the request

def test_a_reply_gives_its_text_and_counts_its_tokens():
    gemini, _, sleeps = client(reply('{"files": [1]}', tokens=150))

    assert isinstance(gemini, LLMClient)
    assert gemini.generate("Write tests") == '{"files": [1]}'
    assert gemini.tokens_used == 150 and gemini.calls == 1 and sleeps == []


def test_the_key_goes_in_a_header_never_in_the_url():
    gemini, opener, _ = client(reply())
    gemini.generate("Write tests")

    request, timeout = opener.requests[0]
    assert request.get_method() == "POST" and timeout == 30.0
    assert request.full_url == f"{GEMINI_API}/models/gemini-3.1-flash-lite:generateContent"
    assert KEY not in request.full_url
    assert request.get_header("X-goog-api-key") == KEY
    assert request.get_header("Content-type") == "application/json"


def test_the_prompt_is_sent_with_temperature_zero_and_a_json_reply():
    gemini, opener, _ = client(reply())
    gemini.generate("Write tests for AC1")

    body = json.loads(opener.requests[0][0].data)
    assert body == {"contents": [{"role": "user", "parts": [{"text": "Write tests for AC1"}]}],
                    "generationConfig": {"temperature": 0, "responseMimeType": "application/json"}}


def test_the_model_name_is_quoted_into_the_path():
    gemini, opener, _ = client(reply(), model="x/../y", base_url="http://localhost:9/v1/")
    gemini.generate("p")

    assert opener.requests[0][0].full_url == "http://localhost:9/v1/models/x%2F..%2Fy:generateContent"


def test_the_key_is_stripped_and_a_missing_key_is_refused():
    gemini, opener, _ = client(reply(), key=f"  {KEY}\n")
    gemini.generate("p")
    assert opener.requests[0][0].get_header("X-goog-api-key") == KEY

    for missing in ("", "   ", None):
        with pytest.raises(ProviderError, match="GEMINI_API_KEY is not set"):
            GeminiLLM(missing, "m", opener=FakeOpener())


def test_text_in_several_parts_is_joined():
    data = {"candidates": [{"content": {"parts": [{"text": '{"fi'}, {"other": 1}, {"text": 'les": []}'}]}}]}
    gemini, _, _ = client(json.dumps(data).encode())

    assert gemini.generate("p") == '{"files": []}'


# --------------------------------------------------------------------------- tokens

def test_tokens_add_up_over_every_reply():
    gemini, _, _ = client(reply(tokens=100), reply(tokens=250))
    gemini.generate("first")
    gemini.generate("second, with feedback")

    assert gemini.tokens_used == 350


@pytest.mark.parametrize("usage", [None, {}, {"totalTokenCount": "12"}, {"totalTokenCount": -5},
                                   {"totalTokenCount": True}, [1]])
def test_a_missing_or_strange_token_count_is_never_invented(usage):
    data = {"candidates": [{"content": {"parts": [{"text": "ok"}]}}], "usageMetadata": usage}
    gemini, _, _ = client(json.dumps(data).encode())

    assert gemini.generate("p") == "ok"
    assert gemini.tokens_used == 0


def test_clients_that_call_no_model_report_zero_tokens(tmp_path):
    (tmp_path / "NP-101.json").write_text("{}", encoding="utf-8")
    assert MockLLM("x").tokens_used == 0
    assert ReplayLLM(tmp_path, "NP-101", "T1").tokens_used == 0


# --------------------------------------------------------------------------- retries

@pytest.mark.parametrize("code", [429, 500, 502, 503, 504])
def test_rate_limit_and_overload_are_retried(code):
    gemini, _, sleeps = client(http_error(code), reply("ok"))

    assert gemini.generate("p") == "ok"
    assert gemini.calls == 2 and sleeps == [2.0]


@pytest.mark.parametrize("error", [urllib.error.URLError("refused"), TimeoutError(), ConnectionResetError()])
def test_timeouts_and_connection_errors_are_retried(error):
    gemini, _, sleeps = client(error, reply("ok"))

    assert gemini.generate("p") == "ok"
    assert sleeps == [2.0]


def test_the_wait_doubles_and_the_retries_are_bounded():
    gemini, opener, sleeps = client(http_error(429), http_error(503), http_error(429), reply())

    with pytest.raises(ProviderError) as raised:
        gemini.generate("p")
    assert str(raised.value) == "Gemini did not answer after 3 attempt(s) (last: HTTP 429)"
    assert gemini.calls == 3 and sleeps == [2.0, 4.0] and len(opener.outcomes) == 1


def test_retries_and_backoff_can_be_set():
    gemini, _, sleeps = client(http_error(503), http_error(503), retries=1, backoff=0.5)

    with pytest.raises(ProviderError, match=r"after 2 attempt\(s\) \(last: HTTP 503\)"):
        gemini.generate("p")
    assert sleeps == [0.5]


def test_no_retries_means_one_call():
    gemini, _, sleeps = client(TimeoutError(), retries=-3)

    with pytest.raises(ProviderError, match=r"after 1 attempt\(s\) \(last: TimeoutError\)"):
        gemini.generate("p")
    assert gemini.calls == 1 and sleeps == []


@pytest.mark.parametrize("code", [400, 401, 403, 404])
def test_other_http_errors_fail_at_once(code):
    gemini, _, sleeps = client(http_error(code), reply())

    with pytest.raises(ProviderError, match=f"HTTP {code} for model gemini-3.1-flash-lite"):
        gemini.generate("p")
    assert gemini.calls == 1 and sleeps == []


# --------------------------------------------------------------------------- unusable replies

@pytest.mark.parametrize(("raw", "message"), [
    (b"<html>", "Gemini's reply is not JSON"),
    (b"[1, 2]", "Gemini's reply is not a JSON object"),
    (json.dumps({"promptFeedback": {"blockReason": "SAFETY"}}).encode(), r"no text \(SAFETY\)"),
    (json.dumps({"candidates": [{"finishReason": "RECITATION"}]}).encode(), r"no text \(RECITATION\)"),
    (json.dumps({"candidates": [{"content": {"parts": []}, "finishReason": "MAX_TOKENS"}]}).encode(),
     r"no text \(MAX_TOKENS\)"),
    (json.dumps({"candidates": []}).encode(), r"no text \(no candidates\)"),
    (json.dumps({"candidates": ["x"]}).encode(), r"no text \(no candidates\)"),
    (json.dumps({"candidates": [{"content": "x"}]}).encode(), r"no text \(no candidates\)"),
    (json.dumps({"candidates": [{"content": {"parts": "x"}}], "promptFeedback": "x"}).encode(),
     r"no text \(no candidates\)"),
])
def test_an_unusable_reply_stops_without_a_retry(raw, message):
    gemini, _, sleeps = client(raw, reply())

    with pytest.raises(ProviderError, match=message):
        gemini.generate("p")
    assert gemini.calls == 1 and sleeps == []


def test_tokens_of_an_empty_reply_still_count():
    gemini, _, _ = client(json.dumps({"usageMetadata": {"totalTokenCount": 40}}).encode())

    with pytest.raises(ProviderError):
        gemini.generate("p")
    assert gemini.tokens_used == 40


@pytest.mark.parametrize("outcome", [http_error(401), http_error(429), b"<html>", TimeoutError()])
def test_no_error_message_carries_the_key_or_the_prompt(outcome):
    gemini, _, _ = client(outcome, outcome, outcome)

    with pytest.raises(ProviderError) as raised:
        gemini.generate("SECRET PROMPT TEXT")
    assert KEY not in str(raised.value) and "SECRET PROMPT" not in str(raised.value)
    assert raised.value.__cause__ is None


# --------------------------------------------------------------------------- in the pipeline

class FakeGemini(LLMClient):
    """Replaces GeminiLLM in the pipeline: answers with the NP-101 recording and reports tokens."""

    made: ClassVar[list[FakeGemini]] = []

    def __init__(self, api_key, model, *, replies=None, tokens_per_reply=900, fail=None):
        self.api_key, self.model = api_key, model
        self.replies, self.tokens_per_reply, self.fail = replies, tokens_per_reply, fail
        self.tokens_used = 0
        FakeGemini.made.append(self)

    def generate(self, prompt):
        self.tokens_used += self.tokens_per_reply
        if self.fail:
            raise ProviderError(self.fail)
        return self.replies.pop(0)


@pytest.fixture
def gemini_env(make_env, monkeypatch):
    """The correct NP-101 change with ``provider: gemini``, a key set and the client faked."""
    env = make_env("correct", commit_builder_change=False)
    env.cfg.llm.provider = "gemini"
    env.cfg.llm.gemini_model = "gemini-test-model"
    monkeypatch.setenv("GEMINI_API_KEY", f" {KEY} ")
    recording = (env.cfg.llm.responses_dir / "NP-101.T2.1.json").read_text(encoding="utf-8")
    FakeGemini.made = []

    def use(**kwargs):
        kwargs.setdefault("replies", [recording])
        monkeypatch.setattr(pipeline, "GeminiLLM", lambda key, model: FakeGemini(key, model, **kwargs))

    return env, use


def test_gemini_tokens_reach_the_result(gemini_env, fake_test_run):
    gemini_env, use = gemini_env
    use()
    fake_test_run(PASSING, ALL_LINES)
    result = TesterAgent(gemini_env.cfg).run(gemini_env.envelope())

    assert result.status == "succeeded", result.outputs.summary
    assert result.metrics.tokens == 900 and result.metrics.iterations == 1
    made = FakeGemini.made[0]
    assert (made.api_key, made.model) == (KEY, "gemini-test-model")


def test_tokens_of_every_attempt_count_when_generation_fails(gemini_env):
    gemini_env, use = gemini_env
    use(replies=["not json", "still not json", "nope"], tokens_per_reply=300)
    result = TesterAgent(gemini_env.cfg).run(gemini_env.envelope())

    assert result.status == "failed" and result.errors[0].code == "test_generation_failed"
    assert result.metrics.iterations == 3 and result.metrics.tokens == 900


def test_tokens_count_when_the_sandbox_is_unavailable(gemini_env, sandbox_off):
    gemini_env, use = gemini_env
    use()
    result = TesterAgent(gemini_env.cfg).run(gemini_env.envelope())

    assert result.errors[0].code == "sandbox_unavailable" and result.metrics.tokens == 900


def test_tokens_count_when_the_test_run_breaks(gemini_env, monkeypatch):
    gemini_env, use = gemini_env
    use()

    def broken(*args, **kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(pipeline, "_run_in_sandbox", broken)
    result = TesterAgent(gemini_env.cfg).run(gemini_env.envelope())

    assert result.errors[0].code == "test_run_failed" and result.metrics.tokens == 900


def test_an_unreachable_model_is_a_failed_result_not_an_exception(gemini_env):
    gemini_env, use = gemini_env
    use(fail="Gemini did not answer after 3 attempt(s) (last: HTTP 429)")
    result = TesterAgent(gemini_env.cfg).run(gemini_env.envelope())

    assert result.status == "failed" and result.outputs.tests_run == 0
    assert result.errors[0].code == "provider_unavailable"
    assert result.errors[0].message == "Gemini did not answer after 3 attempt(s) (last: HTTP 429)"
    assert result.outputs.summary.startswith("Gemini did not answer after 3 attempt(s) (last: HTTP 429). ")
    assert "Pytest, Bandit" in result.outputs.summary
    assert result.metrics.tokens == 900


@pytest.mark.parametrize("value", [None, "", "   "])
def test_gemini_without_a_key_fails_before_any_scan(gemini_env, monkeypatch, value):
    gemini_env, use = gemini_env
    use()
    if value is None:
        monkeypatch.delenv("GEMINI_API_KEY")
    else:
        monkeypatch.setenv("GEMINI_API_KEY", value)

    def no_scan(*args, **kwargs):
        raise AssertionError("the history scan must not run without a key")

    monkeypatch.setattr(pipeline.secret_scan, "scan_git_history", no_scan)
    result = TesterAgent(gemini_env.cfg).run(gemini_env.envelope())

    assert result.status == "failed" and result.errors[0].code == "provider_unavailable"
    assert result.errors[0].message == "GEMINI_API_KEY is not set, so the gemini provider cannot run"
    assert FakeGemini.made == []


def test_the_pipeline_builds_the_real_gemini_client(gemini_env):
    gemini_env, _ = gemini_env
    client = pipeline._client(gemini_env.cfg.llm, gemini_env.envelope())

    assert isinstance(client, GeminiLLM) and client.model == "gemini-test-model"
    assert client._key == KEY and client.calls == 0


def test_replay_still_reports_zero_tokens(make_env, fake_test_run):
    env = make_env("correct", commit_builder_change=False)
    fake_test_run(PASSING, ALL_LINES)
    result = TesterAgent(env.cfg).run(env.envelope())

    assert result.status == "succeeded" and result.metrics.tokens == 0
