from __future__ import annotations

import asyncio
import os
import uuid

import pytest
import pytest_asyncio
import redis.asyncio as aioredis

from app.config.settings import settings
from app.crawl_frontier import CrawlFrontier
from app.models.schemas import Interview
from app.source_index import SourceIndex, projection_from_interview


REDIS_URL = os.getenv("TEST_REDIS_URL")


@pytest_asyncio.fixture
async def redis_namespace():
    if not REDIS_URL:
        pytest.skip("Set TEST_REDIS_URL to run real Redis integration tests.")
    client = aioredis.from_url(REDIS_URL, decode_responses=True)
    await client.ping()
    prefix = f"pict-live-integration:{uuid.uuid4().hex}"
    try:
        yield client, prefix
    finally:
        keys = [key async for key in client.scan_iter(match=f"{prefix}:*")]
        if keys:
            await client.delete(*keys)
        await client.aclose()


@pytest.mark.asyncio
async def test_source_index_survives_new_client_and_reconciles_derived_indexes(redis_namespace):
    client, prefix = redis_namespace
    first = SourceIndex(redis_url=REDIS_URL, prefix=f"{prefix}:source")
    interview = Interview(
        id="integration-interview-1",
        source_url="https://www.pict.live/single/integration-one",
        company="Siemens",
        role="SDE Intern",
        author="Integration Candidate",
        date="Saturday, September 5, 2026",
        questions=["Explain a distributed lock."],
    )
    projection = projection_from_interview(interview, source_id="pict-live")
    await first.upsert(projection)

    # A second index object represents a new MCP process: it must read only
    # durable Redis state, not the first object's in-process dictionaries.
    second = SourceIndex(redis_url=REDIS_URL, prefix=f"{prefix}:source")
    loaded = await second.get(projection.canonical_url)
    by_id = await second.get_by_interview_id(interview.id)
    assert loaded is not None
    assert loaded.author == "Integration Candidate"
    assert by_id is not None
    assert by_id.canonical_url == projection.canonical_url

    # Simulate partial writes to the derived maps. Reconciliation should rebuild
    # them from the durable page projection and its page-keys membership.
    await client.delete(second._key("url", second._url_hash(projection.canonical_url)))
    await client.delete(second._interview_id_key(interview.id))
    await client.srem(second._key("company", "siemens"), projection.canonical_url)

    report = await second.reconcile()

    assert report["reconciled"] is True
    assert report["url_mappings_repaired"] >= 1
    assert report["interview_id_mappings_added_or_repaired"] >= 1
    assert report["company_memberships_added"] >= 1
    assert (await second.get(projection.canonical_url)) is not None
    assert (await second.get_by_interview_id(interview.id)) is not None
    assert projection.canonical_url in await client.smembers(second._key("company", "siemens"))

    await first._redis_client.aclose()
    await second._redis_client.aclose()


@pytest.mark.asyncio
async def test_source_index_upsert_removes_old_company_and_interview_id_memberships(redis_namespace):
    client, prefix = redis_namespace
    index = SourceIndex(redis_url=REDIS_URL, prefix=f"{prefix}:source")
    original = Interview(
        id="integration-interview-old",
        source_url="https://www.pict.live/single/company-changed",
        company="Old Company",
        role="SDE",
    )
    await index.index_interviews([original], source_id="pict-live")
    changed = original.model_copy(
        update={"id": "integration-interview-new", "company": "New Company"}
    )
    await index.index_interviews([changed], source_id="pict-live")

    canonical_url = original.source_url
    assert canonical_url not in await client.smembers(index._key("company", "old-company"))
    assert canonical_url in await client.smembers(index._key("company", "new-company"))
    assert await client.get(index._interview_id_key(original.id)) is None
    assert await client.get(index._interview_id_key(changed.id)) == canonical_url

    await index._redis_client.aclose()


@pytest.mark.asyncio
async def test_crawl_frontier_claim_lease_and_reclaim_work_across_clients(
    redis_namespace,
    monkeypatch,
):
    _, prefix = redis_namespace
    monkeypatch.setattr(settings, "crawl_lease_seconds", 1)
    first = CrawlFrontier(redis_url=REDIS_URL, prefix=f"{prefix}:frontier")
    second = CrawlFrontier(redis_url=REDIS_URL, prefix=f"{prefix}:frontier")
    url = "https://www.pict.live/single/lease-recovery"

    await first.enqueue(url, priority=900)
    claim = await first.claim_urls([url], limit=1)
    assert [item.url for item in claim] == [url]

    in_flight = await second.status()
    assert in_flight["backend"] == "redis"
    assert in_flight["processing"] == 1

    # Redis stores the lease deadline in epoch seconds. Let it expire, then
    # claim from a fresh frontier instance to exercise Lua reclaim semantics.
    await asyncio.sleep(1.1)
    reclaimed = await second.claim_urls([url], limit=1)
    assert [item.url for item in reclaimed] == [url]

    await second.complete([url])
    finished = await first.status()
    assert finished["pending"] == 0
    assert finished["processing"] == 0

    await first._redis.aclose()
    await second._redis.aclose()
