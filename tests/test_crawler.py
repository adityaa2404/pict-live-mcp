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



@pytest.mark.asyncio
async def test_fetch_retries_exceptions_and_enforces_robots_check():
    from types import SimpleNamespace

    captured = {"calls": 0, "robots": False}

    class FlakyCrawler:
        async def arun(self, url, config):
            captured["calls"] += 1
            if captured["calls"] == 1:
                raise TimeoutError("transient timeout")
            captured["robots"] = config.check_robots_txt
            return SimpleNamespace(success=True, status_code=200, html="<html>ok</html>")

    crawler = Crawler("https://www.pict.live", "test", min_delay=0)
    crawler._crawler = FlakyCrawler()
    html = await crawler.fetch("https://www.pict.live/single/a", retries=1)
    assert html == "<html>ok</html>"
    assert captured == {"calls": 2, "robots": True}
