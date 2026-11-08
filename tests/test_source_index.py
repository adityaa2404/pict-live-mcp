from __future__ import annotations

import pytest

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
    assert "deadlock" in projection.searchable_text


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
