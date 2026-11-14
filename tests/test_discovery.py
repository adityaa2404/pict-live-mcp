import pytest

from pict_mcp.discovery import discover, discover_company


class FakeCrawler:
    async def fetch(self, url):
        if url.endswith("/sitemap.xml"):
            return """<?xml version="1.0"?><urlset>
              <url><loc>https://www.pict.live/single/from-sitemap</loc></url>
            </urlset>"""
        if url.endswith("/companies"):
            return """
              <a href="/companies/zensar"><h2>Zensar Technologies</h2>7 interviews</a>
            """
        if url.endswith("/companies/zensar"):
            return '<a href="/single/zensar-one">Read experience</a>'
        raise AssertionError(url)


class TargetedFakeCrawler:
    def __init__(self):
        self.visited = []

    async def fetch(self, url):
        self.visited.append(url)
        if url.endswith("/companies"):
            return """
              <a href="/companies/zensar"><h2>Zensar Technologies</h2>7 interviews</a>
              <a href="/companies/other"><h2>Other Corp</h2>3 interviews</a>
            """
        if url.endswith("/companies/zensar"):
            return '<a href="/single/zensar-one">Read experience</a>'
        raise AssertionError(f"Targeted discovery fetched an unrelated page: {url}")


@pytest.mark.asyncio
async def test_full_discovery_combines_sitemap_and_company_pages():
    result = await discover(FakeCrawler(), "https://www.pict.live")
    assert "https://www.pict.live/single/from-sitemap" in result.urls
    assert "https://www.pict.live/single/zensar-one" in result.urls
    assert result.expected_by_company["zensar-technologies"] == 7
    assert result.company_urls["zensar-technologies"] == [
        "https://www.pict.live/single/zensar-one"
    ]
    assert result.company_pages_total == 1
    assert result.company_pages_truncated is False


@pytest.mark.asyncio
async def test_targeted_discovery_fetches_only_selected_company_page():
    crawler = TargetedFakeCrawler()
    result = await discover_company(crawler, "https://www.pict.live", "Zensar")
    assert result["company"] == "Zensar Technologies"
    assert result["expected"] == 7
    assert result["urls"] == ["https://www.pict.live/single/zensar-one"]
    assert crawler.visited == [
        "https://www.pict.live/companies",
        "https://www.pict.live/companies/zensar",
    ]
