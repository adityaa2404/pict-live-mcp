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
