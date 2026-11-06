from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.browser.navigation import (
    NavigationEngine,
    NonRetryableNavigationError,
)


class FakePage:
    def __init__(self, url, status=200):
        self.url = url
        self.goto = AsyncMock(return_value=SimpleNamespace(status=status))
        self.wait_for_selector = AsyncMock()
        self.wait_for_timeout = AsyncMock()
        self.content = AsyncMock(return_value="<html><body>content</body></html>")


@pytest.mark.asyncio
async def test_detail_page_waits_for_h1_and_does_not_scroll(monkeypatch):
    url = "https://www.pict.live/single/example"
    page = FakePage(url)
    get_page = AsyncMock(return_value=page)
    close_page = AsyncMock()
    scroll = AsyncMock()

    monkeypatch.setattr("app.browser.navigation.browser_manager.get_page", get_page)
    monkeypatch.setattr("app.browser.navigation.browser_manager.close_page", close_page)
    monkeypatch.setattr(NavigationEngine, "scroll_to_bottom", scroll)

    html = await NavigationEngine.fetch_page_html(url)

    assert html == "<html><body>content</body></html>"
    page.goto.assert_awaited_once_with(
        url,
        wait_until="domcontentloaded",
        timeout=page.goto.await_args.kwargs["timeout"],
    )
    page.wait_for_selector.assert_awaited_once_with(
        "h1", state="attached", timeout=4000
    )
    scroll.assert_not_awaited()
    page.wait_for_timeout.assert_not_awaited()
    close_page.assert_awaited_once_with(page)


@pytest.mark.asyncio
async def test_listing_page_waits_for_story_links_then_scrolls(monkeypatch):
    url = "https://www.pict.live/feed"
    page = FakePage(url)
    get_page = AsyncMock(return_value=page)
    close_page = AsyncMock()
    scroll = AsyncMock()

    monkeypatch.setattr("app.browser.navigation.browser_manager.get_page", get_page)
    monkeypatch.setattr("app.browser.navigation.browser_manager.close_page", close_page)
    monkeypatch.setattr(NavigationEngine, "scroll_to_bottom", scroll)

    await NavigationEngine.fetch_page_html(url)

    page.wait_for_selector.assert_awaited_once_with(
        'a[href*="/single/"]', state="attached", timeout=4000
    )
    scroll.assert_awaited_once_with(page)
    page.wait_for_timeout.assert_awaited_once_with(150)
    close_page.assert_awaited_once_with(page)


@pytest.mark.asyncio
async def test_sitemap_skips_dom_wait_and_scrolling(monkeypatch):
    url = "https://www.pict.live/sitemap.xml"
    page = FakePage(url)
    get_page = AsyncMock(return_value=page)
    close_page = AsyncMock()
    scroll = AsyncMock()

    monkeypatch.setattr("app.browser.navigation.browser_manager.get_page", get_page)
    monkeypatch.setattr("app.browser.navigation.browser_manager.close_page", close_page)
    monkeypatch.setattr(NavigationEngine, "scroll_to_bottom", scroll)

    await NavigationEngine.fetch_page_html(url)

    page.wait_for_selector.assert_not_awaited()
    scroll.assert_not_awaited()
    page.wait_for_timeout.assert_not_awaited()
    close_page.assert_awaited_once_with(page)


@pytest.mark.asyncio
async def test_navigation_fails_fast_for_http_client_errors(monkeypatch):
    url = "https://www.pict.live/single/missing"
    page = FakePage(url, status=404)
    get_page = AsyncMock(return_value=page)
    close_page = AsyncMock()

    monkeypatch.setattr("app.browser.navigation.browser_manager.get_page", get_page)
    monkeypatch.setattr("app.browser.navigation.browser_manager.close_page", close_page)

    with pytest.raises(NonRetryableNavigationError, match="HTTP 404"):
        await NavigationEngine.fetch_page_html(url)

    get_page.assert_awaited_once()
    close_page.assert_awaited_once_with(page)
    page.wait_for_selector.assert_not_awaited()
