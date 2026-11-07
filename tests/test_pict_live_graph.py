from unittest.mock import AsyncMock

import pytest
from langgraph.checkpoint.memory import MemorySaver

from app.agent.pict_live_graph import build_pict_live_graph, check_coverage
from app.config.settings import settings
from app.models.schemas import Interview


PHONEPE_HTML = """
<html><body>
  <div>Single Experience</div>
  <div>Interview Experience Fresh</div>
  <a href="/profile/public/harsh-lembhe">Harsh Lembhe</a>
  <div>PhonePe</div><div>Intern</div><div>AIDS 2027</div>
  <div>Saturday, September 5, 2026</div><div>18 reads</div>
  <h1>PhonePe Interview Experience</h1>
  <h2>Online Assessment</h2>
  <p>The assessment contained four programming questions.</p>
  <ul><li>How would you optimize a dynamic programming solution?</li></ul>
</body></html>
"""


@pytest.mark.asyncio
async def test_pict_graph_runs_deterministic_extraction_and_reports_coverage(monkeypatch):
    from app.services.live_client import live_client

    url = "https://www.pict.live/single/phonepe-current"
    monkeypatch.setattr(live_client, "discover_urls", AsyncMock(return_value=[url]))
    monkeypatch.setattr(
        live_client,
        "_fetch",
        AsyncMock(return_value=PHONEPE_HTML),
    )
    monkeypatch.setattr(
        live_client,
        "last_discovery_report",
        {
            "company_coverage": [
                {
                    "company": "PhonePe",
                    "url": "https://www.pict.live/companies/phonepe",
                    "expected_interviews": 1,
                    "discovered_count": 1,
                    "discovered_urls": [url],
                    "coverage_gap": 0,
                    "coverage_attempts": 1,
                }
            ]
        },
        raising=False,
    )
    monkeypatch.setattr(settings, "local_llm_enabled", False)

    graph = build_pict_live_graph(checkpointer=MemorySaver())
    result = await graph.ainvoke(
        {
            "max_pages": 10,
            "urls": [],
            "cursor": 0,
            "records": [],
            "fetch_failed_urls": [],
            "fetch_failures": [],
            "parse_rejected_urls": [],
            "fallback_attempted_urls": [],
            "fallback_succeeded_urls": [],
            "fallback_failed_urls": [],
            "company_coverage": [],
            "coverage_retry_count": 0,
            "discovery_truncated": False,
            "coverage_report": {},
            "page_latencies_ms": [],
            "discovery_report": {},
        },
        config={"configurable": {"thread_id": "pict-graph-test"}},
    )

    assert len(result["records"]) == 1
    assert result["records"][0]["company"] == "PhonePe"
    assert result["coverage_report"]["complete"] is True
    assert result["coverage_report"]["fetch_failures"] == 0


@pytest.mark.asyncio
async def test_pict_graph_rediscovery_follows_company_coverage_gap(monkeypatch):
    from app.services.live_client import live_client

    base = "https://www.pict.live"
    first = f"{base}/single/phonepe-one"
    second = f"{base}/single/phonepe-two"
    company_url = f"{base}/companies/phonepe"

    async def discover_urls(force_refresh=False):
        live_client.last_discovery_report = {
            "company_coverage": [
                {
                    "company": "PhonePe",
                    "url": company_url,
                    "expected_interviews": 2,
                    "discovered_count": 1,
                    "discovered_urls": [first],
                    "coverage_gap": 1,
                    "coverage_attempts": 1,
                }
            ]
        }
        return [first]

    async def fetch(url):
        if url == company_url:
            return f'<html><a href="{second}">PhonePe experience</a></html>'
        if url in {first, second}:
            return PHONEPE_HTML
        raise AssertionError(f"Unexpected URL fetched: {url}")

    monkeypatch.setattr(live_client, "discover_urls", discover_urls)
    monkeypatch.setattr(live_client, "_fetch", fetch)
    monkeypatch.setattr(settings, "local_llm_enabled", False)
    monkeypatch.setattr(settings, "coverage_retry_limit", 1)

    graph = build_pict_live_graph(checkpointer=MemorySaver())
    result = await graph.ainvoke(
        {
            "max_pages": 10,
            "urls": [],
            "cursor": 0,
            "records": [],
            "fetch_failed_urls": [],
            "fetch_failures": [],
            "parse_rejected_urls": [],
            "fallback_attempted_urls": [],
            "fallback_succeeded_urls": [],
            "fallback_failed_urls": [],
            "company_coverage": [],
            "coverage_retry_count": 0,
            "discovery_truncated": False,
            "coverage_report": {},
            "page_latencies_ms": [],
            "discovery_report": {},
        },
        config={"configurable": {"thread_id": "pict-coverage-test"}},
    )

    source_urls = {item["source_url"] for item in result["records"]}
    assert source_urls == {first, second}
    assert result["coverage_retry_count"] == 1
    assert result["coverage_report"]["complete"] is True


@pytest.mark.asyncio
async def test_pict_graph_uses_local_llm_only_for_deterministic_parse_rejection(monkeypatch):
    from app.agent.local_llm import local_llm
    from app.services.live_client import live_client

    url = "https://www.pict.live/single/parser-rejected"
    invalid_html = (
        "<html><body><h1>Interview experience</h1>"
        "<p>Company and candidate details are visible in this article.</p></body></html>"
    )
    recovered = Interview(
        id="pict-recovered",
        source_url=url,
        company="Example Company",
        role="SDE",
    )
    monkeypatch.setattr(live_client, "discover_urls", AsyncMock(return_value=[url]))
    monkeypatch.setattr(live_client, "_fetch", AsyncMock(return_value=invalid_html))
    monkeypatch.setattr(settings, "local_llm_enabled", True)
    monkeypatch.setattr(local_llm, "is_available", AsyncMock(return_value=True))
    monkeypatch.setattr(
        local_llm,
        "extract_interview_metadata",
        AsyncMock(return_value=recovered),
    )

    graph = build_pict_live_graph(checkpointer=MemorySaver())
    result = await graph.ainvoke(
        {
            "max_pages": 5,
            "urls": [],
            "cursor": 0,
            "records": [],
            "fetch_failed_urls": [],
            "fetch_failures": [],
            "parse_rejected_urls": [],
            "fallback_attempted_urls": [],
            "fallback_succeeded_urls": [],
            "fallback_failed_urls": [],
            "company_coverage": [],
            "coverage_retry_count": 0,
            "discovery_truncated": False,
            "coverage_report": {},
            "page_latencies_ms": [],
            "discovery_report": {},
        },
        config={"configurable": {"thread_id": "pict-fallback-test"}},
    )

    assert result["records"][0]["company"] == "Example Company"
    assert result["fallback_attempted_urls"] == [url]
    assert result["fallback_succeeded_urls"] == [url]
    local_llm.extract_interview_metadata.assert_awaited_once()



@pytest.mark.asyncio
async def test_pict_graph_recovers_a_transient_fetch_failure(monkeypatch):
    from app.services.live_client import live_client

    url = "https://www.pict.live/single/recoverable"
    attempts = 0

    async def fetch(target):
        nonlocal attempts
        if target == url:
            attempts += 1
            if attempts == 1:
                raise RuntimeError("temporary network failure")
            return PHONEPE_HTML
        raise AssertionError(f"Unexpected URL: {target}")

    monkeypatch.setattr(live_client, "discover_urls", AsyncMock(return_value=[url]))
    monkeypatch.setattr(live_client, "_fetch", fetch)
    monkeypatch.setattr(live_client, "last_discovery_report", {}, raising=False)
    monkeypatch.setattr(settings, "local_llm_enabled", False)

    graph = build_pict_live_graph(checkpointer=MemorySaver())
    result = await graph.ainvoke(
        {
            "max_pages": 5,
            "urls": [],
            "cursor": 0,
            "records": [],
            "fetch_failed_urls": [],
            "fetch_failures": [],
            "fetch_recovery_attempts": 0,
            "parse_rejected_urls": [],
            "fallback_attempted_urls": [],
            "fallback_succeeded_urls": [],
            "fallback_failed_urls": [],
            "company_coverage": [],
            "coverage_retry_count": 0,
            "discovery_truncated": False,
            "coverage_report": {},
            "page_latencies_ms": [],
            "discovery_report": {},
        },
        config={"configurable": {"thread_id": "pict-fetch-recovery-test"}},
    )

    assert attempts == 2
    assert len(result["records"]) == 1
    assert result["fetch_failed_urls"] == []
    assert result["coverage_report"]["fetch_failures"] == 0
    assert result["coverage_report"]["records_parsed_or_recovered"] == 1


@pytest.mark.asyncio
async def test_coverage_reports_discovered_but_unparsed_company_pages_by_url():
    company_url = "https://www.pict.live/companies/bny-mellon"
    parsed_url = "https://www.pict.live/single/parsed"
    missing_url = "https://www.pict.live/single/missing"
    result = await check_coverage(
        {
            "urls": [parsed_url, missing_url],
            "cursor": 2,
            "records": [
                {
                    "source_url": parsed_url,
                    # Company aliases vary across source pages; URL membership
                    # is the reliable join key for crawl coverage.
                    "company": "The Bank of New York Mellon",
                }
            ],
            "fetch_failed_urls": [],
            "parse_rejected_urls": [missing_url],
            "fallback_succeeded_urls": [],
            "fallback_attempted_urls": [],
            "fallback_failed_urls": [],
            "company_coverage": [
                {
                    "company": "BNY Mellon",
                    "url": company_url,
                    "expected_interviews": 2,
                    "discovered_count": 2,
                    "discovered_urls": [parsed_url, missing_url],
                    "coverage_attempts": 1,
                }
            ],
            "discovery_truncated": False,
            "page_latencies_ms": [100.0, 120.0],
        }
    )

    report = result["coverage_report"]
    row = report["company_parse_gaps"][0]
    assert row["parsed_records_exact_name"] == 0
    assert row["parsed_discovered_interviews"] == 1
    assert row["unparsed_discovered_interviews"] == 1
    assert row["missing_parse_urls"] == [missing_url]
    assert report["company_urls_discovered"] == 2
    assert report["company_urls_parsed"] == 1
    assert report["complete"] is False


@pytest.mark.asyncio
async def test_crawl_parse_exceptions_are_not_counted_as_fetch_failures(monkeypatch):
    from app.services.live_client import live_client
    from app.parser.extractor import ExtractorEngine

    url = "https://www.pict.live/single/parser-exception"
    monkeypatch.setattr(live_client, "discover_urls", AsyncMock(return_value=[url]))
    monkeypatch.setattr(live_client, "_fetch", AsyncMock(return_value=PHONEPE_HTML))
    monkeypatch.setattr(
        ExtractorEngine,
        "parse_interview_page",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(ValueError("bad markup")),
    )
    monkeypatch.setattr(live_client, "last_discovery_report", {}, raising=False)
    monkeypatch.setattr(settings, "local_llm_enabled", False)

    graph = build_pict_live_graph(checkpointer=MemorySaver())
    result = await graph.ainvoke(
        {
            "max_pages": 5,
            "urls": [],
            "cursor": 0,
            "records": [],
            "fetch_failed_urls": [],
            "fetch_failures": [],
            "parse_rejected_urls": [],
            "fallback_attempted_urls": [],
            "fallback_succeeded_urls": [],
            "fallback_failed_urls": [],
            "company_coverage": [],
            "coverage_retry_count": 0,
            "discovery_truncated": False,
            "coverage_report": {},
            "page_latencies_ms": [],
            "discovery_report": {},
        },
        config={"configurable": {"thread_id": "pict-parse-exception-test"}},
    )

    assert result["fetch_failed_urls"] == []
    assert result["coverage_report"]["fetch_failures"] == 0
    assert result["coverage_report"]["parse_failures"] == 1
    assert result["coverage_report"]["parse_failure_details"] == [
        {"url": url, "error": "bad markup"}
    ]


def test_coverage_route_does_not_rediscover_pages_for_parse_gaps(monkeypatch):
    from app.agent.pict_live_graph import route_after_coverage

    monkeypatch.setattr(settings, "coverage_retry_limit", 1)
    state = {
        "coverage_report": {
            "company_discovery_gaps": [],
            "company_parse_gaps": [{"company": "ExampleCo", "unparsed_discovered_interviews": 1}],
            "company_coverage_gaps": [{"company": "ExampleCo"}],
        },
        "coverage_retry_count": 0,
        "fetch_failed_urls": [],
        "fetch_recovery_attempts": 0,
    }

    assert route_after_coverage(state) == "finish"


def test_coverage_route_retries_only_company_discovery_gaps(monkeypatch):
    from app.agent.pict_live_graph import route_after_coverage

    monkeypatch.setattr(settings, "coverage_retry_limit", 1)
    state = {
        "coverage_report": {
            "company_discovery_gaps": [{"company": "ExampleCo", "missing_discovery_links": 1}],
            "company_parse_gaps": [],
        },
        "coverage_retry_count": 0,
        "fetch_failed_urls": [],
        "fetch_recovery_attempts": 0,
    }

    assert route_after_coverage(state) == "rediscover"
