from types import SimpleNamespace
from unittest.mock import AsyncMock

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
    crawler = Crawler("https://www.pict.live", "test", min_delay=0)
    crawler._crawler = SimpleNamespace(arun=AsyncMock(side_effect=[
        TimeoutError("transient timeout"),
        SimpleNamespace(success=True, status_code=200, html="<article>ok</article>"),
    ]))

    html = await crawler.fetch("https://www.pict.live/single/a", retries=1)

    assert html == "<article>ok</article>"
    assert crawler._crawler.arun.await_count == 2
    for call in crawler._crawler.arun.await_args_list:
        assert call.kwargs["config"].check_robots_txt
        assert call.kwargs["config"].wait_for == "css:article"
        assert call.kwargs["config"].wait_for_timeout == 10_000


@pytest.mark.asyncio
async def test_directory_fetch_does_not_wait_for_an_interview_article():
    crawler = Crawler("https://www.pict.live", "test", min_delay=0)
    crawler._crawler = SimpleNamespace(arun=AsyncMock(return_value=SimpleNamespace(
        success=True, status_code=200, html="<main>Companies</main>",
    )))

    assert await crawler.fetch("https://www.pict.live/companies") == "<main>Companies</main>"
    assert crawler._crawler.arun.await_args.kwargs["config"].wait_for is None


@pytest.mark.asyncio
async def test_fetch_reports_article_readiness_timeout():
    crawler = Crawler("https://www.pict.live", "test", min_delay=0, timeout_ms=3000)
    crawler._crawler = SimpleNamespace(arun=AsyncMock(return_value=SimpleNamespace(
        success=False, status_code=None, error_message="Wait condition failed: selector timed out",
    )))

    with pytest.raises(RuntimeError, match="Interview article did not appear within 3s"):
        await crawler.fetch("https://www.pict.live/single/a", retries=0)


@pytest.mark.parametrize(("status", "message"), [
    (403, "Access denied by robots.txt"),
    (200, "Blocked by anti-bot protection: challenge page"),
])
@pytest.mark.asyncio
async def test_explicit_blocks_are_not_retried(status, message):
    crawler = Crawler("https://www.pict.live", "test", min_delay=0)
    crawler._crawler = SimpleNamespace(arun=AsyncMock(return_value=SimpleNamespace(
        success=False, status_code=status, error_message=message,
    )))

    with pytest.raises(RuntimeError, match=message):
        await crawler.fetch("https://www.pict.live/single/a")

    assert crawler._crawler.arun.await_count == 1
