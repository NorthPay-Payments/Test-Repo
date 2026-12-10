"""Model clients (ADR-0003). Tests and CI use recorded replies, never the network."""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from abc import ABC, abstractmethod
from collections.abc import Callable
from pathlib import Path

from tester_agent.budget import BudgetExceeded


class LLMClient(ABC):
    """Common interface for all LLM providers."""

    # Tokens the provider reported for every reply so far (ADR-0003: from the provider's
    # response, never invented). Clients that call no model report 0.
    tokens_used: int = 0
    # Replies whose token count the provider did not report: counted, never estimated (S0.8).
    unreported: int = 0
    # Seconds left in the run's budget (S0.8, set by the pipeline). None: no limit here.
    time_left: Callable[[], float] | None = None

    @abstractmethod
    def generate(self, prompt: str) -> str:
        """Generate a response from the supplied prompt."""
        raise NotImplementedError


class MockLLM(LLMClient):
    """Deterministic LLM provider for local testing and CI."""

    def __init__(self, response: str = "") -> None:
        self.response = response

    def generate(self, prompt: str) -> str:
        return self.response


class NoRecording(LookupError):
    """There is no recorded reply for this ticket and task, so generation cannot run."""


class ReplayLLM(LLMClient):
    """Replays a recorded model reply: ``<ticket>.<task>.json``, else ``<ticket>.json``, from
    ``responses_dir``. Every attempt gets the same reply, so a bad recording fails every retry."""

    def __init__(self, responses_dir: Path, ticket_id: str, task_id: str) -> None:
        for name in (f"{ticket_id}.{task_id}.json", f"{ticket_id}.json"):
            path = Path(responses_dir) / name
            if path.is_file():
                self.source = path
                self.response = path.read_text(encoding="utf-8")
                self.prompts: list[str] = []
                return
        raise NoRecording(f"no recorded reply for {ticket_id}/{task_id} in {responses_dir}")

    def generate(self, prompt: str) -> str:
        self.prompts.append(prompt)
        return self.response


class ProviderError(RuntimeError):
    """The model could not be reached, or gave no usable reply. Asking again with feedback
    cannot fix this, so the run stops as failed / provider_unavailable (ADR-0003)."""


GEMINI_API = "https://generativelanguage.googleapis.com/v1beta"
# Rate limit and overload: worth a bounded retry. Any other HTTP error (a bad key, an
# unknown model, a malformed request) fails at once.
_RETRY_STATUS = frozenset({429, 500, 502, 503, 504})


class GeminiLLM(LLMClient):
    """Gemini's REST ``generateContent`` with the standard library only (ADR-0003).

    The key goes in the ``x-goog-api-key`` header, never in the URL, and no error message
    carries the key, the prompt or the reply. Rate-limit and overload replies, timeouts and
    connection errors are retried ``retries`` times with a doubling wait; then
    ``ProviderError``. Send synthetic data only: free-tier prompts may be used by Google."""

    def __init__(self, api_key: str, model: str, *, base_url: str = GEMINI_API, timeout: float = 30.0,
                 retries: int = 2, backoff: float = 2.0, sleep=time.sleep,
                 opener=urllib.request.urlopen) -> None:
        if not isinstance(api_key, str) or not api_key.strip():
            raise ProviderError("GEMINI_API_KEY is not set")
        self._key = api_key.strip()
        self.model = model
        self._url = f"{base_url.rstrip('/')}/models/{urllib.parse.quote(model, safe='')}:generateContent"
        self._timeout = timeout
        self._retries = max(0, retries)
        self._backoff = backoff
        self._sleep = sleep
        self._open = opener
        self.tokens_used = 0
        self.unreported = 0
        self.calls = 0

    def generate(self, prompt: str) -> str:
        body = json.dumps({
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0, "responseMimeType": "application/json"},
        }).encode("utf-8")
        problem = ""
        for attempt in range(1 + self._retries):
            if attempt:
                wait = self._backoff * 2 ** (attempt - 1)
                self._call_timeout(wait)  # stop rather than wait when the wait alone uses up the budget
                self._sleep(wait)
            timeout = self._call_timeout()
            request = urllib.request.Request(self._url, data=body, method="POST", headers={
                "Content-Type": "application/json", "x-goog-api-key": self._key})
            self.calls += 1
            try:
                with self._open(request, timeout=timeout) as response:
                    raw = response.read()
            except urllib.error.HTTPError as e:
                e.close()
                if e.code not in _RETRY_STATUS:
                    raise ProviderError(f"Gemini returned HTTP {e.code} for model {self.model}") from None
                problem = f"HTTP {e.code}"
            except (urllib.error.URLError, TimeoutError, OSError) as e:
                problem = type(e).__name__
            else:
                return self._read(raw)
        raise ProviderError(f"Gemini did not answer after {1 + self._retries} attempt(s) (last: {problem})")

    def _call_timeout(self, wait: float = 0.0) -> float:
        """The next request's timeout: ``timeout``, cut to the time left in the budget after
        ``wait`` (S0.8). Raises BudgetExceeded when nothing is left."""
        if self.time_left is None:
            return self._timeout
        left = self.time_left() - wait
        if left <= 0:
            raise BudgetExceeded("no time left in the budget for another call to Gemini")
        return min(self._timeout, left)

    def _read(self, raw: bytes) -> str:
        try:
            data = json.loads(raw)
        except ValueError:
            raise ProviderError("Gemini's reply is not JSON") from None
        if not isinstance(data, dict):
            raise ProviderError("Gemini's reply is not a JSON object")
        usage = data.get("usageMetadata")
        total = usage.get("totalTokenCount") if isinstance(usage, dict) else None
        if isinstance(total, int) and not isinstance(total, bool) and total >= 0:
            self.tokens_used += total
        else:
            self.unreported += 1
        candidates = data.get("candidates")
        first = candidates[0] if isinstance(candidates, list) and candidates else None
        content = first.get("content") if isinstance(first, dict) else None
        parts = content.get("parts") if isinstance(content, dict) else None
        texts = [p["text"] for p in parts if isinstance(p, dict) and isinstance(p.get("text"), str)] \
            if isinstance(parts, list) else []
        if not texts:
            # A blocked prompt or an empty answer: the same prompt would be blocked again.
            feedback = data.get("promptFeedback")
            reason = (feedback.get("blockReason") if isinstance(feedback, dict) else None) or \
                (first.get("finishReason") if isinstance(first, dict) else None) or "no candidates"
            raise ProviderError(f"Gemini returned no text ({reason})")
        return "".join(texts)
