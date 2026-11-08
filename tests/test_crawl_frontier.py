from __future__ import annotations

import pytest

from app.crawl_frontier import CrawlFrontier


@pytest.mark.asyncio
async def test_frontier_claims_highest_priority_and_requeues_unfinished_urls():
    frontier = CrawlFrontier(redis_url="", prefix="test-frontier")
    low = "https://www.pict.live/single/low"
    high = "https://www.pict.live/single/high"
    await frontier.enqueue(low, 100)
    await frontier.enqueue(high, 1000)

    claims = await frontier.claim(1)
    assert [claim.url for claim in claims] == [high]
    await frontier.defer([high], priority=300)

    claims = await frontier.claim(2)
    assert [claim.url for claim in claims] == [high, low]
    await frontier.complete([claim.url for claim in claims])
    assert (await frontier.status())["pending"] == 0


@pytest.mark.asyncio
async def test_frontier_claim_urls_does_not_consume_another_runs_backlog():
    frontier = CrawlFrontier(redis_url="", prefix="test-frontier")
    mine = "https://www.pict.live/single/mine"
    other = "https://www.pict.live/single/other"
    await frontier.enqueue(mine, 100)
    await frontier.enqueue(other, 1000)

    claims = await frontier.claim_urls([mine], limit=1)

    assert [claim.url for claim in claims] == [mine]
    assert (await frontier.status())["pending"] == 1



@pytest.mark.asyncio
async def test_redis_claims_and_completion_reconcile_process_local_shadow(monkeypatch):
    from unittest.mock import AsyncMock

    url = "https://www.pict.live/single/redis-claim"
    selected_url = "https://www.pict.live/single/redis-selected"

    class FakeRedis:
        async def eval(self, script, *args):
            if "ZPOPMIN" in script:
                return [url, "-1100"]
            if "local candidates" in script:
                return [selected_url, "-900"]
            return []

    frontier = CrawlFrontier(redis_url="redis://fake", prefix="test-frontier")
    frontier._memory[url] = 1100
    frontier._memory[selected_url] = 900
    monkeypatch.setattr(frontier, "_client", AsyncMock(return_value=FakeRedis()))

    first = await frontier.claim(1)
    second = await frontier.claim_urls([selected_url], limit=1)

    assert [claim.url for claim in first] == [url]
    assert [claim.url for claim in second] == [selected_url]
    assert url not in frontier._memory
    assert selected_url not in frontier._memory
    assert url in frontier._leases
    assert selected_url in frontier._leases

    monkeypatch.setattr(frontier, "_client", AsyncMock(return_value=None))
    await frontier.complete([url, selected_url])

    assert url not in frontier._memory
    assert selected_url not in frontier._memory
    assert url not in frontier._leases
    assert selected_url not in frontier._leases


@pytest.mark.asyncio
async def test_frontier_status_exposes_process_local_fallback(monkeypatch):
    from unittest.mock import AsyncMock

    frontier = CrawlFrontier(redis_url="", prefix="test-frontier")
    monkeypatch.setattr(frontier, "_client", AsyncMock(return_value=None))

    status = await frontier.status()

    assert status["backend"] == "memory"
    assert status["configured"] is False
    assert status["durability"] == "process_local"
