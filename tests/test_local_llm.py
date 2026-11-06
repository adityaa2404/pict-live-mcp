import pytest

from app.agent.local_llm import LocalLLMService
from app.config.settings import settings


def test_ollama_endpoint_accepts_loopback_hosts(monkeypatch):
    for endpoint in (
        "http://127.0.0.1:11434",
        "http://localhost:11434",
        "http://[::1]:11434",
    ):
        monkeypatch.setattr(settings, "ollama_base_url", endpoint)
        host, port = LocalLLMService._validate_local_endpoint()
        assert host in {"127.0.0.1", "localhost", "::1"}
        assert port == 11434


@pytest.mark.parametrize(
    "endpoint",
    (
        "https://api.example.com",
        "http://192.168.1.12:11434",
        "http://0.0.0.0:11434",
    ),
)
def test_ollama_endpoint_rejects_non_loopback_hosts(monkeypatch, endpoint):
    monkeypatch.setattr(settings, "ollama_base_url", endpoint)

    with pytest.raises(ValueError, match="localhost or 127.0.0.1"):
        LocalLLMService._validate_local_endpoint()
