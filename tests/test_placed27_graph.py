import pytest

from app.agent.placed27_graph import build_placed27_graph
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

    async def fake_fetch(url, **kwargs):
        if url.endswith("/sitemap.xml"):
            raise RuntimeError("No sitemap")
        return pages[url]

    monkeypatch.setattr(
        "app.agent.placed27_graph.crawl4ai_runtime.fetch_html",
        fake_fetch,
    )
    monkeypatch.setattr(settings, "local_llm_enabled", False)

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
