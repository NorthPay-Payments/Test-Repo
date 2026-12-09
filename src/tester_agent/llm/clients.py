"""Model clients (ADR-0003). Tests and CI use recorded replies, never the network."""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path


class LLMClient(ABC):
    """Common interface for all LLM providers."""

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
