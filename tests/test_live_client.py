from __future__ import annotations

from copy import deepcopy
from unittest.mock import AsyncMock

import pytest

from app.config.settings import settings
from app.models.schemas import Interview
from app.parser.extractor import ExtractorEngine
from app.services.live_client import (
    PARTIAL_CACHE_TTL_SECONDS,
    PICTLiveClient,
)
from app.services.search import SearchEngine
from app.source_index import projection_from_interview


PHONEPE_CURRENT_LAYOUT_HTML = """
<html>
  <body>
    <div>Single Experience</div>
    <div>HL</div>
    <div>Interview Experience Fresh</div>
    <a href="/profile/public/harsh-lembhe">Harsh Lembhe</a>
    <div>PhonePe</div>
    <div>Intern</div>
    <div>AIDS 2027</div>
    <div>Saturday, September 5, 2026</div>
    <div>18 reads</div>
    <div>7 min read</div>
    <h1>PhonePe Interview Experience</h1>
    <h2>Online Assessment</h2>
    <p>The assessment contained four programming questions.</p>
    <ul>
      <li>How would you optimize a dynamic programming solution?</li>
    </ul>
    <h2>Technical Interview Round 1</h2>
    <p>The interviewer discussed graph algorithms and system design.</p>
    <ul>
      <li>Explain topological sorting and its complexity.</li>
    </ul>
  </body>
</html>
"""


LEGACY_SIEMENS_HTML = """
<html>
  <body>
    <h1>Interview Experience</h1>
    <a href="/profile/public/test-candidate">Test Candidate</a>
    <div>Siemens</div>
    <div>Intern</div>
    <div>CS 2027</div>
    <div>Monday, May 4, 2026</div>
    <h2>Technical Round</h2>
    <p>The interview covered object oriented programming and databases.</p>
    <ul><li>Explain inheritance in object oriented programming.</li></ul>
  </body>
</html>
"""


INVALID_EXPERIENCE_HTML = """
<html>
  <body>
    <h1>Article without the required company metadata</h1>
    <p>This page is not a parseable interview experience.</p>
  </body>
</html>
"""


class MemoryCache:
    """Small async cache fake that records TTLs and preserves stored values."""

    def __init__(self, initial=None):
        self.values = deepcopy(initial or {})
        self.set_calls = []
        self.get_calls = []

    async def get(self, key):
        self.get_calls.append(key)
        value = self.values.get(key)
        return deepcopy(value)

    async def get_with_stale(self, key):
        return await self.get(key), False

    async def set(self, key, value, ttl=None):
        saved = deepcopy(value)
        self.values[key] = saved
        self.set_calls.append((key, saved, ttl))


def test_company_directory_discovers_only_same_host_companies_with_interviews():
    directory = """
    <html><body>
      <a href="/companies/phonepe">
        <h2>PhonePe</h2><span>7 Interviews</span><span>View Details</span>
      </a>
      <a href="/companies/no-interviews">
        <h2>No Interviews Ltd</h2><span>0 Interviews</span>
      </a>
      <a href="https://evil.example/companies/phonepe">
        <h2>External</h2><span>9 Interviews</span>
      </a>
      <a href="/companies/phonepe?tab=interviews#top">
        <h2>Duplicate PhonePe card</h2><span>7 Interviews</span>
      </a>
    </body></html>
    """

    urls = ExtractorEngine.discover_company_urls(
        directory, "https://www.pict.live"
    )

    assert urls == ["https://www.pict.live/companies/phonepe"]


def build_client(monkeypatch, cache, pages):
    client = PICTLiveClient()
    urls = list(pages)

    async def fetch(url):
        value = pages[url]
        if isinstance(value, Exception):
            raise value
        return value

    monkeypatch.setattr("app.services.live_client.cache_manager", cache)
    monkeypatch.setattr(client, "discover_urls", AsyncMock(return_value=urls))
    monkeypatch.setattr(client, "_fetch", AsyncMock(side_effect=fetch))
    client.last_discovery_report = {
        "sitemap_experience_urls": 0,
        "listing_experience_urls": len(urls),
        "company_pages_discovered": 0,
        "company_page_experience_urls": 0,
        "company_page_fetch_failures": [],
        "total_experience_urls": len(urls),
        "urls_discovered": len(urls),
    }
    monkeypatch.setattr(settings, "max_concurrent_tabs", 2)
    return client


def test_parser_accepts_current_pict_live_fresh_badge_layout():
    parsed = ExtractorEngine.parse_interview_page(
        PHONEPE_CURRENT_LAYOUT_HTML,
        "https://www.pict.live/single/phonepe-current-layout",
    )

    assert parsed is not None
    assert parsed.company == "PhonePe"
    assert parsed.role == "Intern"
    assert parsed.author == "Harsh Lembhe"
    assert parsed.batch == "2027"
    assert parsed.branch == "AIDS"
    assert parsed.date == "Saturday, September 5, 2026"
    assert parsed.reads == 18
    assert "Explain topological sorting and its complexity." in parsed.questions


@pytest.mark.asyncio
async def test_discovery_follows_company_page_to_find_phonepe_not_in_sitemap(monkeypatch):
    base = "https://www.pict.live"
    company_url = f"{base}/companies/phonepe"
    experience_url = f"{base}/single/harsh-lembhes-experience-at-phonepe-intern-2027-qW7F7p"
    sitemap = """<?xml version="1.0" encoding="UTF-8"?>
    <urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"></urlset>"""
    company_directory = f"""
    <html><body>
      <a href="{company_url}">
        <h2>PhonePe</h2><span>7 Interviews</span><span>View Details</span>
      </a>
      <a href="{base}/companies/no-interviews">
        <h2>Other Company</h2><span>0 Interviews</span>
      </a>
    </body></html>
    """
    company_detail = f'<html><body><a href="{experience_url}">PhonePe Intern</a></body></html>'
    responses = {
        f"{base}/sitemap.xml": sitemap,
        f"{base}/": "<html><body>Home</body></html>",
        f"{base}/feed": "<html><body>Feed</body></html>",
        f"{base}/companies": company_directory,
        company_url: company_detail,
    }

    async def fetch(url):
        if url == experience_url:
            return PHONEPE_CURRENT_LAYOUT_HTML
        if url not in responses:
            raise AssertionError(f"Unexpected URL requested by crawler: {url}")
        return responses[url]

    cache = MemoryCache()
    client = PICTLiveClient()
    monkeypatch.setattr("app.services.live_client.cache_manager", cache)
    monkeypatch.setattr(client, "_fetch", AsyncMock(side_effect=fetch))
    monkeypatch.setattr(settings, "max_concurrent_tabs", 2)

    discovered = await client.discover_urls(force_refresh=True)
    interviews = await client.get_all_interviews()

    assert discovered == [experience_url]
    assert len(interviews) == 1
    assert interviews[0].company == "PhonePe"
    assert interviews[0].source_url == experience_url
    assert client.last_discovery_report["sitemap_experience_urls"] == 0
    assert client.last_discovery_report["company_pages_discovered"] == 1
    assert client.last_discovery_report["company_page_experience_urls"] == 1
    assert client.last_discovery_report["total_experience_urls"] == 1


@pytest.mark.asyncio
async def test_current_layout_flows_through_crawler_and_company_search(monkeypatch):
    url = "https://www.pict.live/single/phonepe-current-layout"
    cache = MemoryCache()
    client = build_client(monkeypatch, cache, {url: PHONEPE_CURRENT_LAYOUT_HTML})

    interviews = await client.get_all_interviews()
    matches = await client.find_interviews(company="PhonePe")
    company_check = SearchEngine(interviews).check_company_experience("PhonePe")

    assert len(interviews) == 1
    assert len(matches) == 1
    assert matches[0].company == "PhonePe"
    assert await client.find_interviews(company="Phone Pe") == matches
    assert company_check["exists"] is True
    assert company_check["total_experiences"] == 1


@pytest.mark.asyncio
async def test_discovery_parser_and_search_work_together_for_current_layout(monkeypatch):
    base = "https://www.pict.live"
    experience_url = f"{base}/single/phonepe-current-layout"
    sitemap = f"""<?xml version="1.0" encoding="UTF-8"?>
    <urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
      <url><loc>{experience_url}</loc></url>
    </urlset>"""
    responses = {
        f"{base}/sitemap.xml": sitemap,
        f"{base}/": (
            f'<a href="{experience_url}">PhonePe experience</a>'
            '<a href="https://evil.example/single/not-pict">External</a>'
        ),
        f"{base}/feed": f'<a href="{experience_url}">Duplicate story link</a>',
        f"{base}/companies": "<html><body>No experience links here</body></html>",
        experience_url: PHONEPE_CURRENT_LAYOUT_HTML,
    }

    async def fetch(url):
        if url not in responses:
            raise AssertionError(f"Unexpected URL requested by crawler: {url}")
        return responses[url]

    cache = MemoryCache()
    client = PICTLiveClient()
    monkeypatch.setattr("app.services.live_client.cache_manager", cache)
    monkeypatch.setattr(client, "_fetch", AsyncMock(side_effect=fetch))
    monkeypatch.setattr(settings, "max_concurrent_tabs", 2)

    interviews = await client.get_all_interviews()
    matches = await client.find_interviews(company="PhonePe")

    assert len(interviews) == 1
    assert interviews[0].company == "PhonePe"
    assert len(matches) == 1
    assert cache.values[client.urls_key] == [experience_url]


def test_interview_cache_key_is_versioned_after_parser_and_discovery_changes():
    client = PICTLiveClient()
    assert ":experience-urls:v3:" in client.urls_key
    assert ":experiences:v5:" in client.data_key


@pytest.mark.asyncio
async def test_refresh_report_identifies_failed_and_rejected_experience_urls(monkeypatch):
    good_url = "https://www.pict.live/single/phonepe"
    bad_fetch_url = "https://www.pict.live/single/fetch-failed"
    rejected_url = "https://www.pict.live/single/parse-rejected"
    pages = {
        good_url: PHONEPE_CURRENT_LAYOUT_HTML,
        bad_fetch_url: RuntimeError("simulated timeout"),
        rejected_url: INVALID_EXPERIENCE_HTML,
    }
    cache = MemoryCache()
    client = build_client(monkeypatch, cache, pages)

    results = await client.get_all_interviews(force_refresh=True)

    assert len(results) == 1
    report = client.last_crawl_report
    assert report["urls_discovered"] == 3
    assert report["fetch_failures"] == 1
    assert report["parse_failures"] == 1
    assert report["fetch_failed_urls"] == [bad_fetch_url]
    assert report["parse_rejected_urls"] == [rejected_url]
    assert report["records_parsed"] == 1
    assert report["records_returned"] == 1
    assert report["cache_action"] == "partial_initial_cached"


@pytest.mark.asyncio
async def test_partial_initial_crawl_caches_successful_records_for_short_ttl(monkeypatch):
    pages = {
        "https://www.pict.live/single/phonepe": PHONEPE_CURRENT_LAYOUT_HTML,
        "https://www.pict.live/single/siemens": LEGACY_SIEMENS_HTML,
        "https://www.pict.live/single/invalid": INVALID_EXPERIENCE_HTML,
    }
    cache = MemoryCache()
    client = build_client(monkeypatch, cache, pages)

    interviews = await client.get_all_interviews()

    assert {item.company for item in interviews} == {"PhonePe", "Siemens"}
    data_writes = [call for call in cache.set_calls if call[0] == client.data_key]
    assert len(data_writes) == 1
    key, records, ttl = data_writes[0]
    assert key == client.data_key
    assert len(records) == 2
    assert ttl == PARTIAL_CACHE_TTL_SECONDS == 180


@pytest.mark.asyncio
async def test_partial_refresh_never_overwrites_existing_valid_cache(monkeypatch):
    old_record = Interview(
        id="old-record",
        source_url="https://www.pict.live/single/old",
        company="Existing Company",
        role="SDE",
    ).model_dump()
    pages = {
        "https://www.pict.live/single/phonepe": PHONEPE_CURRENT_LAYOUT_HTML,
        "https://www.pict.live/single/invalid": INVALID_EXPERIENCE_HTML,
    }
    cache = MemoryCache(initial={})
    client = build_client(monkeypatch, cache, pages)
    cache.values[client.data_key] = [old_record]

    fresh = await client.get_all_interviews(force_refresh=True)

    assert len(fresh) == 1
    assert fresh[0].company == "Existing Company"
    assert cache.values[client.data_key] == [old_record]
    assert cache.set_calls == []


@pytest.mark.asyncio
async def test_refresh_with_no_discovered_urls_returns_existing_valid_cache(monkeypatch):
    old_record = Interview(
        id="old-record",
        source_url="https://www.pict.live/single/old",
        company="Existing Company",
        role="SDE",
    ).model_dump()
    cache = MemoryCache()
    client = PICTLiveClient()
    cache.values[client.data_key] = [old_record]
    monkeypatch.setattr("app.services.live_client.cache_manager", cache)
    monkeypatch.setattr(client, "discover_urls", AsyncMock(return_value=[]))

    result = await client.get_all_interviews(force_refresh=True)

    assert len(result) == 1
    assert result[0].company == "Existing Company"
    assert cache.values[client.data_key] == [old_record]
    assert cache.set_calls == []


@pytest.mark.asyncio
async def test_successful_crawl_uses_normal_configured_ttl(monkeypatch):
    pages = {
        "https://www.pict.live/single/phonepe": PHONEPE_CURRENT_LAYOUT_HTML,
        "https://www.pict.live/single/siemens": LEGACY_SIEMENS_HTML,
    }
    cache = MemoryCache()
    client = build_client(monkeypatch, cache, pages)

    interviews = await client.get_all_interviews()

    assert len(interviews) == 2
    data_writes = [call for call in cache.set_calls if call[0] == client.data_key]
    assert len(data_writes) == 1
    key, records, ttl = data_writes[0]
    assert key == client.data_key
    assert len(records) == 2
    assert ttl == settings.cache_ttl_seconds
    assert client.last_crawl_report["cache_action"] == "full_refresh_cached"
    assert client.last_crawl_report["fetch_failures"] == 0
    assert client.last_crawl_report["parse_failures"] == 0


@pytest.mark.asyncio
async def test_repeated_calls_reuse_cached_partial_results_without_recrawling(monkeypatch):
    pages = {
        "https://www.pict.live/single/phonepe": PHONEPE_CURRENT_LAYOUT_HTML,
        "https://www.pict.live/single/invalid": INVALID_EXPERIENCE_HTML,
    }
    cache = MemoryCache()
    client = build_client(monkeypatch, cache, pages)

    first = await client.get_all_interviews()
    second = await client.get_all_interviews()

    assert len(first) == len(second) == 1
    assert second[0].company == "PhonePe"
    assert client._fetch.await_count == 2
    assert client.discover_urls.await_count == 1
    data_writes = [call for call in cache.set_calls if call[0] == client.data_key]
    assert len(data_writes) == 1
    assert data_writes[0][2] == PARTIAL_CACHE_TTL_SECONDS


PICT_ARTICLE_TEMPLATE_HTML = """
<html>
  <head>
    <title>UPTIQ Experience | The Interview Room</title>
    <link rel="canonical" href="https://www.pict.live/single/mohit-patils-uptiq-experience">
  </head>
  <body>
    <header><nav>PICT Live</nav></header>
    <article>
      <div>Share</div>
      <div>MP</div>
      <div>Interview Experience</div>
      <a href="/profile/public/mohit-patil">Mohit Patil</a>
      <div>UPTIQ</div>
      <div>SDE</div>
      <div>Company page</div>
      <div>IT</div>
      <div>2027</div>
      <div>Saturday, September 26, 2026</div>
      <div>77 reads</div>
      <h3>Round 1: Online Assessment</h3>
      <p>The assessment consisted of core subjects and two DSA questions.</p>
      <ul><li>How would you generate all valid parentheses combinations?</li></ul>
      <h3>Round 2: Technical Interview</h3>
      <p>The interviewer discussed data structures and algorithms.</p>
    </article>
  </body>
</html>
"""


def test_parser_extracts_modern_pict_article_without_h1_or_llm():
    parsed = ExtractorEngine.parse_interview_page(
        PICT_ARTICLE_TEMPLATE_HTML,
        "https://www.pict.live/single/mohit-patils-uptiq-experience",
    )

    assert parsed is not None
    assert parsed.company == "UPTIQ"
    assert parsed.role == "SDE"
    assert parsed.author == "Mohit Patil"
    assert parsed.batch == "2027"
    assert parsed.date == "Saturday, September 26, 2026"
    assert parsed.reads == 77
    assert len(parsed.rounds) == 2
    assert "How would you generate all valid parentheses combinations?" in parsed.questions



@pytest.mark.asyncio
async def test_targeted_company_refresh_skips_fresh_sources(monkeypatch):
    from unittest.mock import AsyncMock

    from app.crawl_frontier import FrontierClaim

    base = "https://www.pict.live"
    company_url = f"{base}/companies/siemens"
    fresh_url = f"{base}/single/siemens-fresh"
    stale_url = f"{base}/single/siemens-stale"

    directory = """
    <html><body>
      <a href="/companies/siemens">
        <h2>Siemens</h2><span>2 Interviews</span><span>View Details</span>
      </a>
    </body></html>
    """
    company_page = f"""
    <html><body>
      <a href="{fresh_url}">Fresh Siemens experience</a>
      <a href="{stale_url}">Stale Siemens experience</a>
    </body></html>
    """
    pages = {
        f"{base}/companies": directory,
        company_url: company_page,
        stale_url: LEGACY_SIEMENS_HTML,
    }

    async def fetch_cached(url):
        if url not in pages:
            raise AssertionError(f"Unexpected targeted fetch: {url}")
        return pages[url]

    class FakeSourceIndex:
        def __init__(self):
            self.observed = []
            self.wait_calls = 0

        async def observe_urls(self, urls, **kwargs):
            self.observed.extend(urls)
            return len(urls)

        async def should_revisit(self, url):
            return (url == stale_url, "stale" if url == stale_url else "fresh")

        async def crawl_priority(self, url, requested_company=None):
            return 1100 if url == stale_url else 100

        async def index_interviews(self, interviews, **kwargs):
            return {"created": len(interviews), "updated": 0, "unchanged": 0}

        async def wait_for_search_indexing(self):
            self.wait_calls += 1
            return True

    class FakeFrontier:
        def __init__(self):
            self.enqueue = AsyncMock()
            self.claim_urls = AsyncMock(
                return_value=[FrontierClaim(url=stale_url, priority=1100)]
            )
            self.complete = AsyncMock()
            self.defer = AsyncMock()

    fake_index = FakeSourceIndex()
    fake_frontier = FakeFrontier()
    client = PICTLiveClient()
    monkeypatch.setattr(client, "_fetch_cached", AsyncMock(side_effect=fetch_cached))
    monkeypatch.setattr("app.services.live_client.source_index", fake_index)
    monkeypatch.setattr("app.crawl_frontier.crawl_frontier", fake_frontier)
    monkeypatch.setattr(settings, "max_concurrent_tabs", 2)

    result = await client.refresh_company_index("Siemens", max_pages=10)

    assert result["urls_discovered"] == 2
    assert result["urls_eligible"] == 1
    assert result["urls_skipped_fresh"] == 1
    assert result["pages_attempted"] == 1
    assert result["records_indexed"] == 1
    assert result["search_index_synchronized"] is True
    fake_frontier.enqueue.assert_awaited_once()
    assert fake_frontier.enqueue.await_args.args[0] == stale_url
    fake_frontier.claim_urls.assert_awaited_once_with([stale_url], 1)
    fake_frontier.complete.assert_awaited_once_with([stale_url])
    assert fake_index.wait_calls == 1
    assert stale_url in fake_index.observed and fresh_url in fake_index.observed


@pytest.mark.asyncio
async def test_indexed_projection_hydration_backfills_legacy_metadata(monkeypatch):
    from app.models.schemas import Interview

    url = "https://www.pict.live/single/phonepe-metadata-upgrade"
    legacy_interview = Interview(
        id="legacy-phonepe",
        source_url=url,
        company="PhonePe",
    )
    legacy_projection = projection_from_interview(
        legacy_interview,
        source_id="pict-live",
    ).model_copy(update={"schema_version": 1})

    class FakeSourceIndex:
        def __init__(self):
            self.indexed = []
            self.wait_calls = 0

        async def index_interviews(self, interviews, **kwargs):
            self.indexed.extend(interviews)
            return {"created": len(interviews), "updated": 0, "unchanged": 0}

        async def wait_for_search_indexing(self):
            self.wait_calls += 1
            return True

    fake_index = FakeSourceIndex()
    client = PICTLiveClient()
    monkeypatch.setattr(
        client,
        "_fetch_cached",
        AsyncMock(return_value=PHONEPE_CURRENT_LAYOUT_HTML),
    )
    monkeypatch.setattr("app.services.live_client.source_index", fake_index)

    loaded = await client.load_indexed_projections([legacy_projection])

    assert len(loaded) == 1
    assert loaded[0].company == "PhonePe"
    assert loaded[0].author == "Harsh Lembhe"
    assert loaded[0].date == "Saturday, September 5, 2026"
    assert fake_index.indexed == loaded
    assert fake_index.wait_calls == 1



@pytest.mark.asyncio
async def test_direct_experience_fetch_uses_and_updates_http_validators(monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    from app.services.live_client import PICTLiveClient

    url = "https://www.pict.live/single/conditional-experience"
    cached_html = "<html><body>Cached experience HTML</body></html>"
    registry = SimpleNamespace(etag='"v4"', last_modified="Sun, 08 Nov 2026 12:00:00 GMT")
    cache_set = AsyncMock()
    fetch_response = AsyncMock(
        return_value=SimpleNamespace(
            html=cached_html,
            headers={"etag": '"v4"', "last-modified": registry.last_modified},
            status_code=304,
            transport="http_304",
        )
    )
    get_registry = AsyncMock(return_value=registry)
    update_validators = AsyncMock()
    monkeypatch.setattr("app.services.live_client.cache_manager.get", AsyncMock(return_value=cached_html))
    monkeypatch.setattr("app.services.live_client.cache_manager.set", cache_set)
    monkeypatch.setattr("app.services.live_client.source_index.get_registry", get_registry)
    monkeypatch.setattr("app.services.live_client.source_index.update_http_validators", update_validators)
    monkeypatch.setattr("app.services.live_client.NavigationEngine.fetch_page_response", fetch_response)

    result = await PICTLiveClient()._fetch(url)

    assert result == cached_html
    fetch_response.assert_awaited_once_with(
        url,
        request_headers={
            "If-None-Match": '"v4"',
            "If-Modified-Since": registry.last_modified,
        },
        not_modified_html=cached_html,
    )
    update_validators.assert_awaited_once_with(
        url,
        etag='"v4"',
        last_modified=registry.last_modified,
    )
    cache_set.assert_awaited_once()


@pytest.mark.asyncio
async def test_non_experience_fetch_does_not_create_interview_registry_entries(monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    from app.services.live_client import PICTLiveClient

    url = "https://www.pict.live/companies"
    html = "<html><body>Company directory page</body></html>"
    get_registry = AsyncMock()
    update_validators = AsyncMock()
    monkeypatch.setattr("app.services.live_client.cache_manager.get", AsyncMock(return_value=None))
    monkeypatch.setattr("app.services.live_client.cache_manager.set", AsyncMock())
    monkeypatch.setattr(
        "app.services.live_client.NavigationEngine.fetch_page_response",
        AsyncMock(
            return_value=SimpleNamespace(
                html=html,
                headers={"etag": '"directory-v1"'},
                status_code=200,
                transport="http",
            )
        ),
    )
    monkeypatch.setattr("app.services.live_client.source_index.get_registry", get_registry)
    monkeypatch.setattr("app.services.live_client.source_index.update_http_validators", update_validators)

    result = await PICTLiveClient()._fetch(url)

    assert result == html
    get_registry.assert_not_awaited()
    update_validators.assert_not_awaited()
