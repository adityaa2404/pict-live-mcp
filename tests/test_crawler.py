import pytest

from pict_mcp.crawler import Crawler


def test_host_guard():
    crawler = Crawler("https://www.pict.live", "test")
    assert crawler.allowed("https://www.pict.live/single/a")
    assert not crawler.allowed("https://example.com/single/a")


@pytest.mark.asyncio
async def test_external_url_is_refused_before_browser_start():
    crawler = Crawler("https://www.pict.live", "test")
    with pytest.raises(ValueError, match="outside allowed host"):
        await crawler.fetch("https://example.com")
