import socket

from tester_agent.llm.clients import LLMClient, MockLLM


def test_mock_implements_llm_client():
    client = MockLLM(response="test response")

    assert isinstance(client, LLMClient)


def test_mock_returns_expected_response():
    client = MockLLM(response="test response")

    assert client.generate("Generate tests") == "test response"


def test_mock_returns_consistent_response():
    client = MockLLM(response="test response")

    assert client.generate("First prompt") == client.generate("Second prompt")


def test_mock_works_without_api_key(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    client = MockLLM(response="test response")

    assert client.generate("Generate tests") == "test response"


def test_mock_llm_makes_no_network_calls(monkeypatch):
    def block_network(*args, **kwargs):
        raise AssertionError("Network access is not allowed")

    monkeypatch.setattr(socket, "socket", block_network)
    monkeypatch.setattr(socket, "create_connection", block_network)
    monkeypatch.setattr(socket, "getaddrinfo", block_network)

    client = MockLLM(response="test response")

    assert client.generate("Generate tests") == "test response"