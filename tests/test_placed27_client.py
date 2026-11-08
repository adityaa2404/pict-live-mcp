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
        async def ainvoke(self, state, config=None):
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
        lambda checkpointer=None: FakeGraph(),
    )

    result = await client.refresh(force=True, max_pages=2)

    assert result["pages_indexed"] == 1
    assert result["pages_visited"] == 1
    assert result["llm_status"] == "ollama_unavailable_skipped"
    assert len(cache.set_calls) == 1



@pytest.mark.asyncio
async def test_partial_refresh_preserves_cached_pages_that_fail_this_run(monkeypatch):
    cache = MemoryCache()
    client = Placed27Client()
    old_page = CrawledPage(
        url="https://placed-27.pages.dev/old",
        title="Previously indexed",
        text="Previously available public content.",
    )
    cache.values[client.cache_key] = [old_page.model_dump()]
    monkeypatch.setattr("app.services.placed27_client.cache_manager", cache)

    class PartialGraph:
        async def ainvoke(self, state, config=None):
            fresh = CrawledPage(
                url="https://placed-27.pages.dev/new",
                title="New page",
                text="New public content.",
            )
            return {
                "visited": [
                    state["start_url"],
                    "https://placed-27.pages.dev/old",
                    "https://placed-27.pages.dev/new",
                ],
                "documents": [fresh.model_dump()],
                "failures": [
                    {
                        "url": "https://placed-27.pages.dev/old",
                        "error": "simulated timeout",
                    }
                ],
                "llm_status": "not_needed",
                "llm_enriched_pages": [],
            }

    monkeypatch.setattr(
        "app.services.placed27_client.build_placed27_graph",
        lambda checkpointer=None: PartialGraph(),
    )

    report = await client.refresh(force=True, max_pages=5)
    cached = await client._cached_pages()

    assert {page.url for page in cached} == {
        "https://placed-27.pages.dev/old",
        "https://placed-27.pages.dev/new",
    }
    assert report["cache_action"] == "merged_partial_refresh"
    assert report["pages_indexed"] == 2



@pytest.mark.asyncio
async def test_inventory_and_table_tools_report_observed_schema(monkeypatch):
    cache = MemoryCache()
    client = Placed27Client()
    page = CrawledPage(
        url="https://placed-27.pages.dev/companies",
        title="Company Placement Overview",
        text="Companies and their placement roles.",
        headings=["Companies", "Placement Overview"],
        tables=[
            [
                ["Company", "Role", "Package"],
                ["Acme", "SDE", "12 LPA"],
                ["Beta", "Analyst", "8 LPA"],
            ]
        ],
        json_ld=[{"@type": "Organization", "name": "Acme"}],
        page_type="company",
    )
    cache.values[client.cache_key] = [page.model_dump()]
    monkeypatch.setattr("app.services.placed27_client.cache_manager", cache)

    inventory = await client.inventory()
    pages = await client.list_pages()
    tables = await client.list_tables("/companies")

    assert inventory["pages_indexed"] == 1
    assert inventory["page_types"] == {"company": 1}
    assert inventory["json_ld_types"] == {"Organization": 1}
    assert inventory["table_schemas"][0]["columns"] == ["Company", "Role", "Package"]
    assert pages["pages"][0]["url"].endswith("/companies")
    assert tables["tables"][0]["rows"][1] == ["Beta", "Analyst", "8 LPA"]
