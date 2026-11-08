import pytest

from app.agent.placed27_graph import _normalise_url, build_placed27_graph
from app.config.settings import settings


@pytest.mark.asyncio
async def test_graph_expands_same_host_frontier_without_calling_llm(monkeypatch):
    base = "https://placed-27.pages.dev"
    pages = {
        base: """
          <html><head><title>Placed</title></head><body>
            <h1>Placement overview</h1>
            <a href="/companies">Companies</a>
          </body></html>
        """,
        f"{base}/companies": """
          <html><head><title>Companies</title></head><body>
            <h1>Company placements</h1>
            <a href="/statistics">Statistics</a>
            <a href="https://evil.example/private">External</a>
          </body></html>
        """,
        f"{base}/statistics": """
          <html><head><title>Statistics</title></head><body>
            <h1>Placement statistics</h1>
            <p>Public statistics content.</p>
          </body></html>
        """,
    }

    async def fake_fetch_page(url, **kwargs):
        if url not in pages:
            raise AssertionError(f"Unexpected page URL: {url}")
        return pages[url], ""

    async def fake_fetch_html(url, **kwargs):
        if url.endswith("/sitemap.xml"):
            raise RuntimeError("No sitemap")
        raise AssertionError(f"Unexpected raw HTML URL: {url}")

    monkeypatch.setattr(
        "app.agent.placed27_graph.crawl4ai_runtime.fetch_page",
        fake_fetch_page,
    )
    monkeypatch.setattr(
        "app.agent.placed27_graph.crawl4ai_runtime.fetch_html",
        fake_fetch_html,
    )
    monkeypatch.setattr(settings, "local_llm_enrichment_enabled", False)

    graph = build_placed27_graph()
    result = await graph.ainvoke(
        {
            "start_url": base,
            "max_pages": 5,
            "force_refresh": True,
            "frontier": [],
            "visited": [],
            "documents": [],
            "failures": [],
            "llm_candidate_urls": [],
            "llm_enriched_pages": [],
            "llm_status": "not_requested",
        }
    )

    urls = {page["url"] for page in result["documents"]}
    assert urls == {base, f"{base}/companies", f"{base}/statistics"}
    assert all("evil.example" not in url for url in urls)
    assert result["llm_status"] == "disabled"



def test_url_normalization_keeps_content_query_and_drops_tracking_query():
    assert _normalise_url(
        "https://placed-27.pages.dev/companies?page=2&utm_source=email&fbclid=abc"
    ) == "https://placed-27.pages.dev/companies?page=2"



@pytest.mark.asyncio
async def test_graph_retries_failed_page_once_and_records_recovery(monkeypatch):
    base = "https://placed-27.pages.dev"
    flaky = f"{base}/statistics"
    calls = {flaky: 0}
    pages = {
        base: f"""
          <html><head><title>Placed</title></head><body>
            <h1>Placement overview</h1><a href="{flaky}">Statistics</a>
          </body></html>
        """,
        flaky: """
          <html><head><title>Statistics</title></head><body>
            <h1>Placement statistics</h1>
            <p>Public placement statistics from the source.</p>
          </body></html>
        """,
    }

    async def fake_fetch_page(url, **kwargs):
        if url.endswith("/sitemap.xml"):
            raise RuntimeError("No sitemap")
        if url == flaky:
            calls[flaky] += 1
            if calls[flaky] == 1:
                raise RuntimeError("temporary timeout")
        return pages[url], ""

    async def fake_fetch_html(url, **kwargs):
        raise RuntimeError("No sitemap")

    monkeypatch.setattr(
        "app.agent.placed27_graph.crawl4ai_runtime.fetch_page",
        fake_fetch_page,
    )
    monkeypatch.setattr(
        "app.agent.placed27_graph.crawl4ai_runtime.fetch_html",
        fake_fetch_html,
    )
    monkeypatch.setattr(settings, "local_llm_enrichment_enabled", False)

    graph = build_placed27_graph()
    result = await graph.ainvoke(
        {
            "start_url": base,
            "max_pages": 5,
            "force_refresh": True,
            "frontier": [],
            "visited": [],
            "documents": [],
            "failures": [],
            "llm_candidate_urls": [],
            "llm_enriched_pages": [],
            "llm_status": "not_requested",
        }
    )

    assert calls[flaky] == 2
    assert result["failures"] == []
    assert result["recovered_urls"] == [flaky]
    assert result["coverage_report"]["complete"] is True


@pytest.mark.asyncio
async def test_graph_reports_incomplete_coverage_when_page_budget_is_reached(monkeypatch):
    base = "https://placed-27.pages.dev"
    pages = {
        base: """
          <html><head><title>Placed</title></head><body>
            <h1>Placement overview</h1>
            <a href="/companies">Companies</a>
            <a href="/statistics">Statistics</a>
            <a href="/about">About</a>
          </body></html>
        """,
        f"{base}/companies": """
          <html><head><title>Companies</title></head><body>
            <h1>Companies</h1><p>Company placement details.</p>
          </body></html>
        """,
    }

    async def fake_fetch_page(url, **kwargs):
        if url not in pages:
            raise AssertionError(f"Budget should prevent fetching {url}")
        return pages[url], ""

    async def fake_fetch_html(url, **kwargs):
        raise RuntimeError("No sitemap")

    monkeypatch.setattr(
        "app.agent.placed27_graph.crawl4ai_runtime.fetch_page",
        fake_fetch_page,
    )
    monkeypatch.setattr(
        "app.agent.placed27_graph.crawl4ai_runtime.fetch_html",
        fake_fetch_html,
    )
    monkeypatch.setattr(settings, "local_llm_enrichment_enabled", False)

    graph = build_placed27_graph()
    result = await graph.ainvoke(
        {
            "start_url": base,
            "max_pages": 2,
            "force_refresh": True,
            "frontier": [],
            "visited": [],
            "documents": [],
            "failures": [],
            "llm_candidate_urls": [],
            "llm_enriched_pages": [],
            "llm_status": "not_requested",
        }
    )

    assert result["coverage_report"]["page_budget_exhausted"] is True
    assert result["coverage_report"]["complete"] is False
    assert result["coverage_report"]["pending_pages"] >= 1
