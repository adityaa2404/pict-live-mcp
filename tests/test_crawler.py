from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from pict_mcp.crawler import Crawler
from pict_mcp.ingest import crawl
from pict_mcp.parser import InterviewParser
from pict_mcp.store import Store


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


@pytest.mark.asyncio
async def test_ingestion_keeps_rejection_reason_and_sanitized_browser_diagnostics(tmp_path, caplog):
    url = "https://www.pict.live/single/test"
    crawler = Crawler("https://www.pict.live", "test", min_delay=0)
    crawler._crawler = SimpleNamespace(arun=AsyncMock(return_value=SimpleNamespace(
        success=True,
        status_code=200,
        redirected_url="https://www.pict.live/single/test?token=omit-this#private",
        html="<article><h2>Company report</h2><p>" + "Some page text. " * 10 + "</p></article>",
        console_messages=[{"type": "error", "text": "Do not log the browser message body"}],
    )))

    with Store(str(tmp_path / "diagnostics.sqlite")) as store:
        result = await crawl(store, crawler, InterviewParser(), [url])
        page = store.get_page(url)

    assert result["rejected"] == 1
    assert result["failed"] == 0
    assert page["last_error"] == (
        "Article was found without the expected page header "
        "(HTTP 200; final URL https://www.pict.live/single/test; browser errors 1)"
    )
    assert page["last_error"] in caplog.text
    assert "omit-this" not in caplog.text
    assert "Do not log" not in caplog.text
    assert crawler._crawler.arun.await_count == 2
    assert crawler._crawler.arun.await_args.kwargs["config"].capture_console_messages


@pytest.mark.asyncio
async def test_ingestion_recovers_rejected_page_when_refetch_contains_the_report(tmp_path):
    url = "https://www.pict.live/single/test"
    crawler = Crawler("https://www.pict.live", "test", min_delay=0)
    crawler._crawler = SimpleNamespace(arun=AsyncMock(side_effect=[
        SimpleNamespace(success=True, status_code=200, html="<article>Loading</article>"),
        SimpleNamespace(success=True, status_code=200, html="""
          <article><header><div>Interview Experience</div><a href="/profile/test">Candidate</a>
            <div>Energy Exemplar</div><div>SDE</div><div>IT 2027</div></header>
            <section><h2>Energy Exemplar Interview Experience</h2></section></article>
        """),
    ]))

    with Store(str(tmp_path / "retry.sqlite")) as store:
        store.mark_rejected(url, "Earlier incomplete response")
        result = await crawl(store, crawler, InterviewParser(), [url], company="Energy Exemplar")
        page = store.get_page(url)
        interview = store.get_experience(url=url)

    assert result["attempted"] == 1
    assert result["parsed"] == 1
    assert result["rejected"] == 0
    assert interview["company"] == "Energy Exemplar"
    assert page["status"] == "parsed"
    assert page["fail_count"] == 0
    assert page["last_error"] is None
    assert crawler._crawler.arun.await_count == 2
