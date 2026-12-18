import asyncio
import time
from contextlib import aclosing
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from pict_mcp.crawler import Crawler, FetchedPage, INTERVIEW_READY, INTERVIEW_SELECTOR
from pict_mcp.ingest import crawl
from pict_mcp.parser import InterviewParser
from pict_mcp.store import Store
from crawl4ai.models import CrawlResult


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
        assert call.kwargs["config"].wait_for == INTERVIEW_SELECTOR
        assert call.kwargs["config"].wait_for_timeout == 15_000


@pytest.mark.asyncio
async def test_dispatcher_streams_with_pacing_and_preserves_retry_budget(tmp_path, monkeypatch):
    monkeypatch.setattr("crawl4ai.async_dispatcher.get_true_memory_usage_percent", lambda: 20.0)
    urls = [f"https://www.pict.live/single/{name}" for name in ("a", "b", "c")]
    crawler = Crawler("https://www.pict.live", "test", concurrency=2, min_delay=0.02)
    starts, active, peak, attempts = [], 0, 0, {}
    html = "<html><body><h1>Example SDE interview</h1><p>Company: Example</p><p>Role: SDE</p><p>Batch: 2027</p></body></html>"

    async def arun(url, config, **kwargs):
        nonlocal active, peak
        starts.append(time.monotonic())
        active += 1
        peak = max(peak, active)
        attempts[url] = attempts.get(url, 0) + 1
        try:
            await asyncio.sleep(0.10)
            if url == urls[1] and attempts[url] == 1:
                return CrawlResult(url=url, html="", success=False, status_code=503, error_message="Unavailable")
            return CrawlResult(url=url, html=html, success=True, status_code=200)
        finally:
            active -= 1

    async def arun_many(urls, config, dispatcher):
        assert config.stream
        assert dispatcher.max_session_permit == 2

        async def results():
            async with aclosing(dispatcher.run_urls_stream(urls, crawler._crawler, config)) as stream:
                async for item in stream:
                    yield item.result
        return results()

    crawler._crawler = SimpleNamespace(arun=arun, arun_many=arun_many)
    with Store(str(tmp_path / "batch.sqlite")) as store:
        result = await crawl(store, crawler, InterviewParser(), urls)
        assert store.data_status()["experience_count"] == 3
        resumed = await crawl(store, crawler, InterviewParser(), urls)
        assert resumed["attempted"] == 0
    assert peak == 2
    assert all(b - a >= 0.019 for a, b in zip(starts, starts[1:]))
    assert attempts == {urls[0]: 1, urls[1]: 2, urls[2]: 1}
    assert result["first_pass_parsed"] == 2
    assert result["retry_count"] == 1
    assert result["recovered_on_retry"] == 1
    assert result["interview_css_comparison"]["matches"] == 3


@pytest.mark.asyncio
async def test_closing_batch_cancels_outstanding_dispatcher_tasks(monkeypatch):
    monkeypatch.setattr("crawl4ai.async_dispatcher.get_true_memory_usage_percent", lambda: 20.0)
    crawler = Crawler("https://www.pict.live", "test", concurrency=2, min_delay=0)
    urls = [f"https://www.pict.live/single/{name}" for name in ("fast", "slow")]
    slow_started = asyncio.Event()
    slow_finished = asyncio.Event()

    async def arun(url, config, **kwargs):
        if url == urls[1]:
            slow_started.set()
            try:
                await asyncio.sleep(60)
            finally:
                slow_finished.set()
        await slow_started.wait()
        return CrawlResult(url=url, html="<article>OK</article>", success=True, status_code=200)

    async def arun_many(urls, config, dispatcher):
        async def results():
            # Match Crawl4AI's transformer, which wraps the dispatcher iterator.
            async for item in dispatcher.run_urls_stream(urls, crawler._crawler, config):
                yield item.result
        return results()

    crawler._crawler = SimpleNamespace(arun=arun, arun_many=arun_many)
    async with aclosing(crawler.fetch_pages(urls)) as stream:
        url, _ = await asyncio.wait_for(anext(stream), timeout=5)
        assert url == urls[0]
    assert slow_finished.is_set()


@pytest.mark.asyncio
async def test_interrupted_batch_resumes_from_saved_records(tmp_path):
    urls = [f"https://www.pict.live/single/{name}" for name in ("a", "b")]
    html = "<html><body><h1>Example interview</h1><p>Company: Example</p><p>Role: SDE</p><p>Batch: 2027</p></body></html>"
    page = FetchedPage(html, "HTTP 200")
    completed = []

    async def interrupted(batch):
        completed.append(batch[0])
        yield batch[0], page
        raise RuntimeError("Interrupted batch")

    async def resumed(batch):
        assert len(batch) == 1 and batch[0] not in completed
        yield batch[0], page

    with Store(str(tmp_path / "interrupted.sqlite")) as store:
        with pytest.raises(RuntimeError, match="Interrupted batch"):
            await crawl(store, SimpleNamespace(fetch_pages=interrupted), InterviewParser(), urls)
        assert store.data_status()["experience_count"] == 1
        result = await crawl(store, SimpleNamespace(fetch_pages=resumed), InterviewParser(), urls)
        assert result["parsed"] == 1
        assert store.data_status()["experience_count"] == 2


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

    with pytest.raises(RuntimeError, match="Interview article or heading did not appear within 3s"):
        await crawler.fetch("https://www.pict.live/single/a", retries=0)


@pytest.mark.asyncio
async def test_snapshot_hook_checks_content_only_for_interviews():
    crawler = Crawler("https://www.pict.live", "test", timeout_ms=3000)
    page = SimpleNamespace(wait_for_function=AsyncMock())
    await crawler._before_retrieve_html(page, config=crawler._config("https://www.pict.live/companies"))
    page.wait_for_function.assert_not_awaited()
    await crawler._before_retrieve_html(page, config=crawler._config("https://www.pict.live/single/test"))
    page.wait_for_function.assert_awaited_once_with(INTERVIEW_READY, timeout=3000)
    page.wait_for_function.side_effect = TimeoutError("incomplete article")
    with pytest.raises(RuntimeError, match="Interview content did not become ready before capture"):
        await crawler._before_retrieve_html(page, config=crawler._config("https://www.pict.live/single/test"))


@pytest.mark.asyncio
async def test_incomplete_successful_browser_snapshot_is_retried(tmp_path):
    url = "https://www.pict.live/single/test"
    crawler = Crawler("https://www.pict.live", "test", min_delay=0)
    crawler._crawler = SimpleNamespace(arun=AsyncMock(side_effect=[
        SimpleNamespace(success=True, status_code=200, html="<main>Loading interview</main>"),
        SimpleNamespace(success=True, status_code=200, html="<main>Loading interview</main>"),
        SimpleNamespace(success=True, status_code=200, html="""
            <article><header><div>Interview Experience</div><div>Candidate</div>
            <div>Siemens</div><div>Intern</div><div>CS 2027</div></header>
            <h2>Siemens Interview Experience</h2><p>A candidate described an online assessment.</p></article>
        """),
    ]))
    with Store(str(tmp_path / "snapshot.sqlite")) as store:
        result = await crawl(store, crawler, InterviewParser(), [url], company="Siemens")
        assert store.get_page(url)["status"] == "parsed"
        assert store.get_experience(url=url)["company"] == "Siemens"
    assert result["parsed"] == 1
    assert result["rejected"] == 0
    assert result["retry_count"] == 2
    assert result["recovered_on_retry"] == 1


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
    assert result["parser_rejection_reasons"] == {"Article was found without the expected page header": 2}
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
    assert result["first_pass_parsed"] == 0
    assert result["retry_count"] == 1
    assert result["recovered_on_retry"] == 1
    assert interview["company"] == "Energy Exemplar"
    assert page["status"] == "parsed"
    assert page["fail_count"] == 0
    assert page["last_error"] is None
    assert crawler._crawler.arun.await_count == 2
