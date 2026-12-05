from abc import ABC, abstractmethod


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