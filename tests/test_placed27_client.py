from copy import deepcopy

import pytest

from app.parser.site_extractor import CrawledPage
from app.services.placed27_client import Placed27Client


class MemoryCache:
    def __init__(self, initial=None):
        self.values = deepcopy(initial or {})
        self.set_calls = []

    async def get(self, key):
        return deepcopy(self.values.get(key))

    async def set(self, key, value, ttl=None):
        self.values[key] = deepcopy(value)
        self.set_calls.append((key, deepcopy(value), ttl))


@pytest.mark.asyncio
async def test_search_ranks_indexed_pages_by_query_terms(monkeypatch):
    cache = MemoryCache()
    client = Placed27Client()
    pages = [
        CrawledPage(
            url="https://placed-27.pages.dev/companies",
            title="Companies",
            text="Company hiring and placement records for the campus.",
        ).model_dump(),
        CrawledPage(
            url="https://placed-27.pages.dev/about",
            title="About",
            text="A general description of the website and its contributors.",
        ).model_dump(),
    ]
    cache.values[client.cache_key] = pages
    monkeypatch.setattr("app.services.placed27_client.cache_manager", cache)

    result = await client.search("placement company")

    assert result["total"] >= 1
    assert result["pages"][0]["url"].endswith("/companies")


def test_get_page_target_rejects_external_hosts():
    client = Placed27Client()

    with pytest.raises(ValueError, match="configured source host"):
        client._normalise_target("https://evil.example/steal")


@pytest.mark.asyncio
async def test_refresh_caches_graph_output(monkeypatch):
    cache = MemoryCache()
    client = Placed27Client()
    monkeypatch.setattr("app.services.placed27_client.cache_manager", cache)

    class FakeGraph:
        async def ainvoke(self, state):
            return {
                "visited": [state["start_url"]],
                "documents": [
                    CrawledPage(
                        url=state["start_url"],
                        title="Placed",
                        text="Public placement page content.",
                    ).model_dump()
                ],
                "failures": [],
                "llm_status": "ollama_unavailable_skipped",
                "llm_enriched_pages": [],
            }

    monkeypatch.setattr(
        "app.services.placed27_client.build_placed27_graph",
        lambda: FakeGraph(),
    )

    result = await client.refresh(force=True, max_pages=2)

    assert result["pages_indexed"] == 1
    assert result["pages_visited"] == 1
    assert result["llm_status"] == "ollama_unavailable_skipped"
    assert len(cache.set_calls) == 1
