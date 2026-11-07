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



@pytest.mark.asyncio
async def test_pict_llm_fallback_accepts_only_values_with_exact_source_evidence(monkeypatch):
    from unittest.mock import AsyncMock

    from app.agent.local_llm import InterviewMetadataFallback, local_llm
    from app.parser.site_extractor import SiteExtractor

    html = """
    <html><head><title>PhonePe Interview Experience</title></head>
    <body>
      <h1>PhonePe Interview Experience</h1>
      <p>Company: PhonePe</p>
      <p>Role: SDE Intern</p>
      <p>Batch: 2027</p>
      <p>Branch: AIDS</p>
    </body></html>
    """
    page = SiteExtractor.extract(
        "https://www.pict.live/single/phonepe",
        html,
        base_url="https://www.pict.live",
    )
    answer = InterviewMetadataFallback(
        company="PhonePe",
        role="SDE Intern",
        author="Invented Candidate",
        batch="2027",
        branch="AIDS",
        evidence={
            "company": "Company: PhonePe",
            "role": "Role: SDE Intern",
            "author": "Candidate: Someone Not On The Page",
            "batch": "Batch: 2027",
            "branch": "Branch: AIDS",
        },
    )

    class FakeModel:
        def with_structured_output(self, schema, *, method):
            assert schema is InterviewMetadataFallback
            assert method == "json_mode"
            return self

        async def ainvoke(self, prompt):
            return answer

    monkeypatch.setattr(settings, "local_llm_enabled", True)
    monkeypatch.setattr(local_llm, "is_available", AsyncMock(return_value=True))
    monkeypatch.setattr(local_llm, "_model", lambda: FakeModel())

    result = await local_llm.extract_interview_metadata(page)

    assert result is not None
    assert result.company == "PhonePe"
    assert result.role == "SDE Intern"
    assert result.batch == "2027"
    assert result.branch == "AIDS"
    assert result.author is None
