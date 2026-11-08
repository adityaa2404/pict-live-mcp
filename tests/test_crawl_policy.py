from __future__ import annotations

from datetime import datetime, timedelta, timezone
from email.utils import format_datetime

import httpx
import pytest
from urllib.robotparser import RobotFileParser

from app.browser.policy import (
    CrawlDisallowedError,
    CrawlPolicy,
    parse_retry_after,
)
from app.config.settings import settings


@pytest.mark.asyncio
async def test_robots_disallow_is_checked_before_a_page_request(monkeypatch):
    calls = []

    async def handler(request):
        calls.append(request.url.path)
        if request.url.path == "/robots.txt":
            return httpx.Response(
                200,
                text="User-agent: *\nDisallow: /private",
            )
        return httpx.Response(200, text="<html>page</html>")

    policy = CrawlPolicy()
    monkeypatch.setattr(settings, "crawl_min_host_delay_seconds", 0)
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(CrawlDisallowedError):
            async with policy.request_slot("https://example.test/private/page", client):
                pytest.fail("Disallowed paths must never reach the request body.")

    assert calls == ["/robots.txt"]


@pytest.mark.asyncio
async def test_missing_robots_file_allows_fetch_and_is_cached(monkeypatch):
    calls = []

    async def handler(request):
        calls.append(request.url.path)
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        return httpx.Response(200)

    policy = CrawlPolicy()
    monkeypatch.setattr(settings, "crawl_min_host_delay_seconds", 0)
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        async with policy.request_slot("https://example.test/one", client):
            pass
        async with policy.request_slot("https://example.test/two", client):
            pass

    assert calls == ["/robots.txt"]


@pytest.mark.asyncio
async def test_robots_access_denied_fails_closed(monkeypatch):
    async def handler(request):
        return httpx.Response(403)

    policy = CrawlPolicy()
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(CrawlDisallowedError):
            async with policy.request_slot("https://example.test/public", client):
                pytest.fail("A forbidden robots.txt must be treated as disallow-all.")


@pytest.mark.asyncio
async def test_robots_crawl_delay_and_request_rate_are_respected(monkeypatch):
    parser = RobotFileParser("https://example.test/robots.txt")
    parser.parse(
        [
            "User-agent: *",
            "Crawl-delay: 2",
            "Request-rate: 3/6",
        ]
    )
    policy = CrawlPolicy()

    delay = await policy._request_delay(parser, "https://example.test/")

    assert delay == 2


def test_retry_after_accepts_delta_seconds_and_http_dates():
    now = datetime(2026, 11, 8, 12, 0, tzinfo=timezone.utc)
    retry_date = format_datetime(now + timedelta(seconds=45), usegmt=True)

    assert parse_retry_after("12") == 12
    assert parse_retry_after(retry_date, now=now) == 45
    assert parse_retry_after("not-a-date") is None



def test_retry_after_delay_is_not_shortened_to_local_backoff_max(monkeypatch):
    import time

    from app.browser.policy import CrawlPolicy

    policy = CrawlPolicy()
    monkeypatch.setattr(settings, "crawl_retry_max_delay_seconds", 10)
    started = time.monotonic()

    policy.defer_host("https://example.test/page", 120)

    assert policy._blocked_until["https://example.test"] - started >= 119



@pytest.mark.asyncio
async def test_host_start_spacing_does_not_hold_slot_for_full_fetch(monkeypatch):
    import asyncio

    policy = CrawlPolicy()
    monkeypatch.setattr(settings, "crawl_min_host_delay_seconds", 0)

    async def handler(request):
        return httpx.Response(404)

    first_inside = asyncio.Event()
    release_first = asyncio.Event()
    second_inside = asyncio.Event()

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        async def first_request():
            async with policy.request_slot("https://example.test/first", client):
                first_inside.set()
                await release_first.wait()

        async def second_request():
            await first_inside.wait()
            async with policy.request_slot("https://example.test/second", client):
                second_inside.set()

        first_task = asyncio.create_task(first_request())
        second_task = asyncio.create_task(second_request())
        await asyncio.wait_for(second_inside.wait(), timeout=0.25)
        release_first.set()
        await asyncio.gather(first_task, second_task)
