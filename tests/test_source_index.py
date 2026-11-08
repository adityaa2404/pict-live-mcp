from __future__ import annotations

import hashlib

import pytest

from app.config.settings import settings

from app.models.schemas import Interview, RoundDetail
from app.source_index import (
    SourceIndex,
    SourceIndexQuery,
    canonicalize_url,
    normalize_retrieval_query,
    projection_from_interview,
)


def make_interview(*, question: str = "Explain deadlock and its prevention.") -> Interview:
    return Interview(
        id="siemens-1",
        source_url="https://www.pict.live/single/siemens-sde-intern/?utm_source=test#rounds",
        company="Siemens",
        role="SDE Intern",
        author="Harsh Lembhe",
        date="Saturday, September 5, 2026",
        batch="2027",
        technologies=["Python", "SQL"],
        questions=[question],
        rounds=[RoundDetail(round_number=1, round_name="Technical", description="Discussed DSA")],
    )


def test_projection_is_canonical_and_keeps_searchable_fields():
    projection = projection_from_interview(
        make_interview(),
        source_id="pict-live",
        observed_at="2026-11-07T00:00:00+00:00",
    )

    assert projection.canonical_url == "https://www.pict.live/single/siemens-sde-intern"
    assert canonicalize_url(projection.source_url) == projection.canonical_url
    assert projection.company_slug == "siemens"
    assert projection.role_family == "sde"
    assert projection.employment_type == "intern"
    assert projection.interview_id == "siemens-1"
    assert projection.author == "Harsh Lembhe"
    assert projection.date == "Saturday, September 5, 2026"
    assert projection.round_count == 1
    assert "Harsh Lembhe" in projection.searchable_text
    assert "deadlock" in projection.searchable_text
    assert "deadlock" in projection.technology_search_text
    assert "Siemens" not in projection.technology_search_text


@pytest.mark.asyncio
async def test_registry_tracks_new_unchanged_and_updated_source_projections():
    index = SourceIndex(redis_url="", prefix="test-index")
    first = projection_from_interview(
        make_interview(), source_id="pict-live", observed_at="2026-11-07T00:00:00+00:00"
    )
    created = await index.upsert(first)
    assert created.status == "created"

    unchanged_projection = projection_from_interview(
        make_interview(), source_id="pict-live", observed_at="2026-11-07T01:00:00+00:00"
    )
    unchanged = await index.upsert(unchanged_projection)
    assert unchanged.status == "unchanged"
    assert unchanged.projection.last_changed_at == "2026-11-07T00:00:00+00:00"

    changed_projection = projection_from_interview(
        make_interview(question="Explain a wait-for graph."),
        source_id="pict-live",
        observed_at="2026-11-07T02:00:00+00:00",
    )
    updated = await index.upsert(changed_projection)
    assert updated.status == "updated"
    assert updated.projection.last_changed_at == "2026-11-07T02:00:00+00:00"
    assert (await index.get(first.canonical_url)).content_hash == changed_projection.content_hash


@pytest.mark.asyncio
async def test_registry_keeps_discovered_url_without_retaining_page_content():
    index = SourceIndex(redis_url="", prefix="test-index")
    url = "https://www.pict.live/single/unparseable-post/?ref=feed"

    observed = await index.observe_urls(
        [url], source_id="pict-live", observed_at="2026-11-07T00:00:00+00:00"
    )
    entry = await index.get_registry(url)

    assert observed == 1
    assert entry is not None
    assert entry.canonical_url == "https://www.pict.live/single/unparseable-post"
    assert entry.extraction_status == "discovered"
    assert entry.content_hash is None


@pytest.mark.asyncio
async def test_persistent_projection_search_filters_company_and_canonical_role():
    index = SourceIndex(redis_url="", prefix="test-index")
    await index.upsert(projection_from_interview(make_interview(), source_id="pict-live"))
    await index.upsert(
        projection_from_interview(
            Interview(
                id="other-1",
                source_url="https://www.pict.live/single/other",
                company="Other",
                role="SDE",
                questions=["Explain deadlock."],
            ),
            source_id="pict-live",
        )
    )

    matches = await index.search(
        SourceIndexQuery(
            query="deadlock",
            company_slug="Siemens",
            role_family="sde",
            employment_type="intern",
        )
    )

    assert [item.company for item in matches] == ["Siemens"]


@pytest.mark.asyncio
async def test_company_listing_ignores_generic_interview_experience_label():
    index = SourceIndex(redis_url="", prefix="test-index")
    await index.upsert(projection_from_interview(make_interview(), source_id="pict-live"))

    matches = await index.search(
        SourceIndexQuery(query="interview experience", company_slug="Siemens")
    )

    assert normalize_retrieval_query("interview experience") == ""
    assert [item.company for item in matches] == ["Siemens"]


@pytest.mark.asyncio
async def test_upstash_query_response_is_decoded_without_a_projection_scan():
    index = SourceIndex(redis_url="", prefix="test-index")
    projection = projection_from_interview(make_interview(), source_id="pict-live")
    raw_response = [
        [
            "test-index:page:abc",
            "1.0",
            [["$", projection.model_dump_json()]],
        ]
    ]

    assert index._upstash_result_projections(raw_response) == [projection]


@pytest.mark.asyncio
async def test_crawl_priority_prefers_unchecked_and_requested_company_urls():
    index = SourceIndex(redis_url="", prefix="test-index")
    unknown = "https://www.pict.live/single/new"
    assert await index.crawl_priority(unknown) == 1000

    projection = projection_from_interview(make_interview(), source_id="pict-live")
    await index.upsert(projection)
    assert await index.crawl_priority(projection.canonical_url) == 100
    assert await index.crawl_priority(projection.canonical_url, requested_company="Siemens") == 1100



@pytest.mark.asyncio
async def test_empty_search_results_are_not_reused_from_or_written_to_query_cache(monkeypatch):
    from unittest.mock import AsyncMock

    class EmptyCache:
        def __init__(self):
            self.set_calls = []

        async def get(self, key):
            # Simulate an empty result written by an older implementation.
            return []

        async def set(self, key, value, ttl=None):
            self.set_calls.append((key, value, ttl))

    cache = EmptyCache()
    index = SourceIndex(redis_url="", prefix="test-index")
    monkeypatch.setattr(index, "_redis", AsyncMock(return_value=None))
    monkeypatch.setattr(index, "_all_projections", AsyncMock(return_value=[]))
    monkeypatch.setattr("app.source_index.cache_manager", cache)

    results = await index.search(SourceIndexQuery(query="not-present"))

    assert results == []
    assert cache.set_calls == []


@pytest.mark.asyncio
async def test_wait_for_search_indexing_calls_upstash_once_when_enabled(monkeypatch):
    from unittest.mock import AsyncMock

    class FakeRedis:
        def __init__(self):
            self.commands = []

        async def execute_command(self, *args):
            self.commands.append(args)
            return 1

    client = FakeRedis()
    index = SourceIndex(redis_url="rediss://unused", prefix="test-index")
    index._upstash_search_initialized = True
    index._upstash_search_available = True
    monkeypatch.setattr(settings, "index_search_enabled", True)
    monkeypatch.setattr(index, "_redis", AsyncMock(return_value=client))

    assert await index.wait_for_search_indexing() is True
    assert client.commands == [("SEARCH.WAITINDEXING", settings.index_search_name)]


@pytest.mark.asyncio
async def test_wait_for_search_indexing_is_skipped_when_upstash_search_is_disabled(monkeypatch):
    from unittest.mock import AsyncMock

    index = SourceIndex(redis_url="", prefix="test-index")
    monkeypatch.setattr(settings, "index_search_enabled", False)
    redis_get = AsyncMock()
    monkeypatch.setattr(index, "_redis", redis_get)

    assert await index.wait_for_search_indexing() is None
    redis_get.assert_not_awaited()


@pytest.mark.asyncio
async def test_projection_search_can_find_candidate_author():
    index = SourceIndex(redis_url="", prefix="test-author-search")
    await index.upsert(
        projection_from_interview(make_interview(), source_id="pict-live")
    )

    matches = await index.search(SourceIndexQuery(query="Harsh Lembhe"))

    assert [item.author for item in matches] == ["Harsh Lembhe"]


@pytest.mark.asyncio
async def test_interview_id_reverse_lookup_uses_persisted_mapping():
    index = SourceIndex(redis_url="", prefix="test-interview-id")
    interview = make_interview()
    await index.upsert(projection_from_interview(interview, source_id="pict-live"))

    result = await index.get_by_interview_id(interview.id)

    assert result is not None
    assert result.source_url == interview.source_url
    assert result.interview_id == interview.id


@pytest.mark.asyncio
async def test_interview_id_lookup_reads_legacy_projection_without_reverse_mapping():
    index = SourceIndex(redis_url="", prefix="test-legacy-interview-id")
    interview = make_interview()
    stable_id = f"pict-{hashlib.sha1(interview.source_url.encode('utf-8')).hexdigest()[:16]}"
    interview = interview.model_copy(update={"id": stable_id})
    legacy = projection_from_interview(
        interview, source_id="pict-live"
    ).model_copy(update={"schema_version": 1, "interview_id": None})
    await index.upsert(legacy)

    result = await index.get_by_interview_id(stable_id)

    assert result is not None
    assert result.source_url == interview.source_url



@pytest.mark.asyncio
async def test_registry_http_validators_are_preserved_when_source_is_reobserved():
    index = SourceIndex(redis_url="", prefix="test-http-validators")
    url = "https://www.pict.live/single/etag-test"

    await index.observe_urls([url], source_id="pict-live")
    await index.update_http_validators(
        url,
        etag='"etag-1"',
        last_modified="Sun, 08 Nov 2026 12:00:00 GMT",
    )
    before = await index.get_registry(url)
    assert before is not None
    assert before.etag == '"etag-1"'
    assert before.last_modified == "Sun, 08 Nov 2026 12:00:00 GMT"

    await index.observe_urls([url], source_id="pict-live")
    after = await index.get_registry(url)

    assert after is not None
    assert after.etag == before.etag
    assert after.last_modified == before.last_modified
