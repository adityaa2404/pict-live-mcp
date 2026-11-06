from unittest.mock import AsyncMock

import pytest

from app.browser.crawl4ai_runtime import Crawl4AIHTTPError
from app.browser.navigation import NavigationEngine, NonRetryableNavigationError


@pytest.mark.asyncio
async def test_detail_page_uses_crawl4ai_readiness_selector(monkeypatch):
    url = "https://www.pict.live/single/example"
    fetch = AsyncMock(return_value="<html><body>detail</body></html>")
    monkeypatch.setattr("app.browser.navigation.crawl4ai_runtime.fetch_html", fetch)

    html = await NavigationEngine.fetch_page_html(url)

    assert html == "<html><body>detail</body></html>"
    fetch.assert_awaited_once_with(
        url,
        wait_for="css:h1",
        bypass_cache=True,
        scan_full_page=False,
    )


@pytest.mark.asyncio
async def test_listing_page_uses_crawl4ai_and_full_page_scan(monkeypatch):
    url = "https://www.pict.live/feed"
    fetch = AsyncMock(return_value="<html><body>feed</body></html>")
    monkeypatch.setattr("app.browser.navigation.crawl4ai_runtime.fetch_html", fetch)

    await NavigationEngine.fetch_page_html(url)

    fetch.assert_awaited_once_with(
        url,
        wait_for='css:a[href*="/single/"]',
        bypass_cache=True,
        scan_full_page=True,
    )


@pytest.mark.asyncio
async def test_sitemap_skips_dom_wait_and_full_page_scan(monkeypatch):
    url = "https://www.pict.live/sitemap.xml"
    fetch = AsyncMock(return_value="<urlset />")
    monkeypatch.setattr("app.browser.navigation.crawl4ai_runtime.fetch_html", fetch)

    await NavigationEngine.fetch_page_html(url)

    fetch.assert_awaited_once_with(
        url,
        wait_for=None,
        bypass_cache=True,
        scan_full_page=False,
    )


@pytest.mark.asyncio
async def test_navigation_fails_fast_for_http_client_errors(monkeypatch):
    url = "https://www.pict.live/single/missing"
    fetch = AsyncMock(side_effect=Crawl4AIHTTPError(404, url))
    monkeypatch.setattr("app.browser.navigation.crawl4ai_runtime.fetch_html", fetch)

    with pytest.raises(NonRetryableNavigationError, match="HTTP 404"):
        await NavigationEngine.fetch_page_html(url)

    fetch.assert_awaited_once()


@pytest.mark.asyncio
async def test_navigation_rejects_external_hosts_before_fetching(monkeypatch):
    fetch = AsyncMock()
    monkeypatch.setattr("app.browser.navigation.crawl4ai_runtime.fetch_html", fetch)

    with pytest.raises(ValueError, match="outside"):
        await NavigationEngine.fetch_page_html("https://example.com/not-pict")

    fetch.assert_not_awaited()
