from __future__ import annotations

from unittest.mock import AsyncMock

import httpx
import pytest

from app.browser.crawl4ai_runtime import Crawl4AIRuntime, CrawlFetchResult
from app.browser.policy import crawl_policy
from app.config.settings import settings


STATIC_HTML = """<html><body><main><h1>Placement experiences</h1>
<p>This server-rendered page contains enough useful text to be parsed without a browser.
It includes company, interview, role, and other useful content for discovery.</p></main></body></html>"""


@pytest.fixture(autouse=True)
def reset_crawl_policy():
    crawl_policy.clear()
    yield
    crawl_policy.clear()


async def make_runtime_client(runtime, handler):
    runtime._http_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return runtime


@pytest.mark.asyncio
async def test_static_html_uses_http_without_starting_chromium(monkeypatch):
    calls = []

    async def handler(request):
        calls.append(request.url.path)
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\\nAllow: /")
        return httpx.Response(
            200,
            headers={"content-type": "text/html", "etag": '"v1"'},
            text=STATIC_HTML,
        )

    runtime = await make_runtime_client(Crawl4AIRuntime(), handler)
    browser = AsyncMock()
    monkeypatch.setattr(runtime, "_browser_fetch", browser)
    monkeypatch.setattr(settings, "crawl_min_host_delay_seconds", 0)

    result = await runtime.fetch_page_response("https://example.test/static")

    assert result.transport == "http"
    assert result.status_code == 200
    assert result.headers["etag"] == '"v1"'
    assert result.html == STATIC_HTML
    browser.assert_not_awaited()
    assert calls == ["/robots.txt", "/static"]
    await runtime.close()


@pytest.mark.asyncio
async def test_javascript_shell_falls_back_to_chromium(monkeypatch):
    async def handler(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\\nAllow: /")
        return httpx.Response(
            200,
            headers={"content-type": "text/html"},
            text='<html><body><div id="root"></div><script>app.start()</script></body></html>',
        )

    runtime = await make_runtime_client(Crawl4AIRuntime(), handler)
    browser_result = CrawlFetchResult(
        html=STATIC_HTML,
        markdown="Placement experiences",
        status_code=200,
        headers={},
        final_url="https://example.test/app",
        transport="chromium",
    )
    browser = AsyncMock(return_value=browser_result)
    monkeypatch.setattr(runtime, "_browser_fetch", browser)
    monkeypatch.setattr(settings, "crawl_min_host_delay_seconds", 0)

    result = await runtime.fetch_page_response("https://example.test/app")

    assert result.transport == "chromium"
    assert result.html == STATIC_HTML
    browser.assert_awaited_once()
    await runtime.close()


@pytest.mark.asyncio
async def test_retry_after_is_honoured_for_http_503(monkeypatch):
    page_calls = 0

    async def handler(request):
        nonlocal page_calls
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\\nAllow: /")
        page_calls += 1
        if page_calls == 1:
            return httpx.Response(503, headers={"Retry-After": "0"})
        return httpx.Response(
            200,
            headers={"content-type": "text/html"},
            text=STATIC_HTML,
        )

    runtime = await make_runtime_client(Crawl4AIRuntime(), handler)
    monkeypatch.setattr(settings, "crawl_min_host_delay_seconds", 0)
    monkeypatch.setattr(settings, "crawl_max_retries", 1)
    monkeypatch.setattr(settings, "crawl_retry_backoff_seconds", 0)
    monkeypatch.setattr(settings, "crawl_retry_max_delay_seconds", 1)

    result = await runtime.fetch_page_response("https://example.test/retry")

    assert result.transport == "http"
    assert page_calls == 2
    await runtime.close()


@pytest.mark.asyncio
async def test_conditional_304_returns_cached_html(monkeypatch):
    seen_headers = []

    async def handler(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\\nAllow: /")
        seen_headers.append(request.headers.get("if-none-match"))
        return httpx.Response(304, headers={"etag": '"v1"'})

    runtime = await make_runtime_client(Crawl4AIRuntime(), handler)
    monkeypatch.setattr(settings, "crawl_min_host_delay_seconds", 0)
    cached_html = "<html><body>Previously fetched page with enough content</body></html>"

    result = await runtime.fetch_page_response(
        "https://example.test/conditional",
        request_headers={"If-None-Match": '"v1"'},
        not_modified_html=cached_html,
    )

    assert result.status_code == 304
    assert result.transport == "http_304"
    assert result.html == cached_html
    assert seen_headers == ['"v1"']
    await runtime.close()


@pytest.mark.asyncio
async def test_http_redirect_cannot_escape_source_origin(monkeypatch):
    async def handler(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\\nAllow: /")
        return httpx.Response(302, headers={"Location": "https://evil.example/collect"})

    runtime = await make_runtime_client(Crawl4AIRuntime(), handler)
    monkeypatch.setattr(settings, "crawl_min_host_delay_seconds", 0)

    with pytest.raises(ValueError, match="outside"):
        await runtime.fetch_page_response("https://example.test/redirect")

    await runtime.close()


@pytest.mark.asyncio
async def test_http_static_detection_ignores_scripts_and_requires_visible_content():
    useful = Crawl4AIRuntime._static_html_is_useful(
        "https://example.test/page",
        STATIC_HTML,
        "text/html",
    )
    shell = Crawl4AIRuntime._static_html_is_useful(
        "https://example.test/page",
        '<html><body><div id="root"></div><script>app.start()</script></body></html>',
        "text/html",
    )

    assert useful is True
    assert shell is False



@pytest.mark.asyncio
async def test_same_origin_redirect_checks_robots_before_following(monkeypatch):
    calls = []

    async def handler(request):
        calls.append(request.url.path)
        if request.url.path == "/robots.txt":
            return httpx.Response(
                200,
                text="User-agent: *\\nDisallow: /private",
            )
        if request.url.path == "/entry":
            return httpx.Response(
                302,
                headers={"Location": "/private/target"},
            )
        return httpx.Response(200, text=STATIC_HTML)

    runtime = await make_runtime_client(Crawl4AIRuntime(), handler)
    monkeypatch.setattr(settings, "crawl_min_host_delay_seconds", 0)

    with pytest.raises(ValueError, match="robots.txt disallows"):
        await runtime.fetch_page_response("https://example.test/entry")

    assert calls == ["/robots.txt", "/entry"]
    await runtime.close()


@pytest.mark.asyncio
async def test_browser_fallback_uses_http_checked_redirect_target(monkeypatch):
    async def handler(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\\nAllow: /")
        if request.url.path == "/entry":
            return httpx.Response(302, headers={"Location": "/app"})
        return httpx.Response(
            200,
            headers={"content-type": "text/html"},
            text='<html><body><div id="root"></div><script>app.start()</script></body></html>',
        )

    runtime = await make_runtime_client(Crawl4AIRuntime(), handler)
    browser_result = CrawlFetchResult(
        html=STATIC_HTML,
        markdown="Placement experiences",
        status_code=200,
        headers={},
        final_url="https://example.test/app",
        transport="chromium",
    )
    browser = AsyncMock(return_value=browser_result)
    monkeypatch.setattr(runtime, "_browser_fetch", browser)
    monkeypatch.setattr(settings, "crawl_min_host_delay_seconds", 0)

    result = await runtime.fetch_page_response("https://example.test/entry")

    assert result.transport == "chromium"
    assert browser.await_args.args[0] == "https://example.test/app"
    await runtime.close()
