import pytest

from pict_mcp.config import Settings
from pict_mcp.crawler import Crawler


@pytest.mark.asyncio
async def test_crawler_refuses_non_pict_hosts_before_starting_browser():
    crawler = Crawler(Settings(pict_base_url="https://www.pict.live"))
    with pytest.raises(ValueError, match="outside"):
        await crawler.fetch("https://example.com/single/interview")
