import pytest

from pict_mcp.robots import RobotsPolicy


@pytest.mark.asyncio
async def test_robots_policy_honors_user_agent_rules():
    async def fetch(url):
        return "User-agent: PICTInterviewMCPBot\nDisallow: /private\nAllow: /private/public", 200

    policy = RobotsPolicy("https://www.pict.live", "PICTInterviewMCPBot/0.1")
    assert await policy.allowed("https://www.pict.live/single/one", fetch)
    assert not await policy.allowed("https://www.pict.live/private/interview", fetch)
    assert await policy.allowed("https://www.pict.live/private/public/info", fetch)


@pytest.mark.asyncio
async def test_explicitly_missing_robots_file_is_unavailable_not_unreachable():
    async def fetch(url):
        return "", 404

    policy = RobotsPolicy("https://www.pict.live", "PICTInterviewMCPBot/0.1")
    assert await policy.allowed("https://www.pict.live/single/one", fetch)


@pytest.mark.asyncio
async def test_unreachable_robots_file_fails_closed():
    async def fetch(url):
        raise OSError("connection timed out")

    policy = RobotsPolicy("https://www.pict.live", "PICTInterviewMCPBot/0.1")
    with pytest.raises(RuntimeError, match="refusing to crawl"):
        await policy.allowed("https://www.pict.live/single/one", fetch)
