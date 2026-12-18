from __future__ import annotations

import asyncio
import time
from contextlib import aclosing
from dataclasses import dataclass
from urllib.parse import urlparse

from crawl4ai import AsyncWebCrawler, BrowserConfig, CacheMode, CrawlerRunConfig
from crawl4ai.async_dispatcher import MemoryAdaptiveDispatcher, RateLimiter
from bs4 import BeautifulSoup


INTERVIEW_SELECTOR = "css:article, h1"
INTERVIEW_READY = r"""() => {
    const article = document.querySelector('article');
    const articleText = article?.innerText?.trim() || '';
    if (articleText.length >= 40 && document.querySelector('header') &&
        /\bInterview\s+Experience\b/i.test(articleText)) return true;
    const body = document.body?.innerText || '';
    return Boolean(document.querySelector('h1') &&
        /\bCompany\s*:\s*\S/i.test(body) && /\bInterview\b/i.test(body));
}"""


@dataclass(frozen=True)
class FetchedPage:
    html: str
    diagnostics: str
    attempts: int = 1


class FetchError(RuntimeError):
    def __init__(self, message: str, retryable: bool = True, attempts: int = 1):
        super().__init__(message)
        self.retryable = retryable
        self.attempts = attempts


class PacedRateLimiter(RateLimiter):
    """Use the same serialized request gate for discovery, batches and retries."""

    def __init__(self, crawler):
        super().__init__()
        self.crawler = crawler

    async def wait_if_needed(self, url: str) -> None:
        await self.crawler._wait_turn()

    def update_delay(self, url: str, status_code: int) -> bool:
        # Fetch retries are managed by our crawler, including their backoff.
        return True


class StreamingDispatcher(MemoryAdaptiveDispatcher):
    """Retain the underlying stream so early consumer exit can close it explicitly."""

    stream = None

    def run_urls_stream(self, urls, crawler, config):
        self.stream = super().run_urls_stream(urls, crawler, config)
        return self.stream


def _diagnostics(result, requested_url: str) -> str:
    status = getattr(result, "redirected_status_code", None) or getattr(result, "status_code", None)
    final = urlparse(getattr(result, "redirected_url", None) or requested_url)
    final_url = f"{final.scheme}://{final.hostname}{final.path}"
    messages = getattr(result, "console_messages", None) or ()
    errors = sum(item.get("type") in {"error", "pageerror"} for item in messages)
    return f"HTTP {status or 'unknown'}; final URL {final_url}; browser errors {errors}"


class Crawler:
    """Shared Crawl4AI browser with same-host validation and polite request pacing."""

    def __init__(self, base_url: str, user_agent: str, concurrency: int = 2,
                 min_delay: float = 0.5, timeout_ms: int = 30_000):
        self.host = urlparse(base_url).netloc.casefold()
        self.user_agent, self.timeout_ms, self.min_delay = user_agent, timeout_ms, min_delay
        self.concurrency = max(1, concurrency)
        self._slots = asyncio.Semaphore(self.concurrency)
        self._gate = asyncio.Lock()
        self._last_request = 0.0
        self._navigation_gate = asyncio.Lock()
        self._last_navigation = 0.0
        self._crawler = None

    async def start(self):
        if self._crawler is None:
            config = BrowserConfig(browser_type="chromium", headless=True, user_agent=self.user_agent)
            self._crawler = AsyncWebCrawler(config=config)
            self._crawler.crawler_strategy.set_hook("before_goto", self._before_goto)
            self._crawler.crawler_strategy.set_hook("before_retrieve_html", self._before_retrieve_html)
            await self._crawler.start()

    async def close(self):
        if self._crawler is not None:
            await self._crawler.close()
            self._crawler = None

    async def __aenter__(self):
        await self.start()
        return self

    async def __aexit__(self, exc_type, exc, tb):
        await self.close()

    def allowed(self, url: str) -> bool:
        parsed = urlparse(url)
        return parsed.scheme in {"http", "https"} and parsed.netloc.casefold() == self.host

    async def _wait_turn(self):
        async with self._gate:
            wait = self._last_request + self.min_delay - time.monotonic()
            if wait > 0:
                await asyncio.sleep(wait)
            self._last_request = time.monotonic()

    async def _before_goto(self, page, **kwargs):
        # Browser/context setup can take different amounts of time per URL.
        # Pace navigation itself as well as the dispatcher admission times.
        async with self._navigation_gate:
            wait = self._last_navigation + self.min_delay - time.monotonic()
            if wait > 0:
                await asyncio.sleep(wait)
            self._last_navigation = time.monotonic()
        return page

    async def _before_retrieve_html(self, page, *, config, **kwargs):
        # A shell or temporarily rendered article can satisfy the first CSS wait.
        # Recheck for recognizable report content just before capturing the DOM.
        if config.wait_for == INTERVIEW_SELECTOR:
            try:
                await page.wait_for_function(INTERVIEW_READY, timeout=config.wait_for_timeout)
            except Exception as exc:
                raise RuntimeError("Interview content did not become ready before capture") from exc
        return page

    async def fetch(self, url: str, retries: int = 2) -> str:
        return (await self.fetch_page(url, retries)).html

    def _config(self, url: str, stream: bool = False) -> CrawlerRunConfig:
        is_interview = urlparse(url).path.startswith("/single/")
        article_timeout_ms = min(15_000, self.timeout_ms)
        return CrawlerRunConfig(
            cache_mode=CacheMode.BYPASS, wait_until="domcontentloaded",
            wait_for=INTERVIEW_SELECTOR if is_interview else None,
            wait_for_timeout=article_timeout_ms if is_interview else None,
            page_timeout=self.timeout_ms, check_robots_txt=True,
            user_agent=self.user_agent, exclude_external_links=True,
            capture_console_messages=True,
            stream=stream,
        )

    def _page(self, url: str, result) -> FetchedPage:
        status = getattr(result, "redirected_status_code", None) or getattr(result, "status_code", None)
        diagnostics = _diagnostics(result, url)
        if result.success and (status is None or status < 400):
            html = getattr(result, "html", None) or getattr(result, "cleaned_html", None)
            if html:
                # Hydration can replace the DOM between readiness and serialization.
                # Treat the missing structure as an incomplete fetch and retry it.
                if urlparse(url).path.startswith("/single/") and not BeautifulSoup(html, "lxml").select_one("article, h1"):
                    raise FetchError(f"Fetch failed for {url}: Interview snapshot had no article or h1 heading "
                                     f"({diagnostics}; HTML length {len(html)})")
                return FetchedPage(html, diagnostics)
            error = "Crawl4AI returned empty HTML"
        else:
            error = getattr(result, "error_message", None) or f"HTTP {status}"
        retryable = not (status and 400 <= status < 500 and status != 429)
        retryable = retryable and not any(marker in error.casefold() for marker in (
            "blocked by anti-bot protection", "denied by robots.txt", "disallowed by robots.txt",
        ))
        if urlparse(url).path.startswith("/single/") and "wait condition failed" in error.casefold():
            error = f"Interview article or heading did not appear within {min(15_000, self.timeout_ms) / 1000:g}s"
        raise FetchError(f"Fetch failed for {url}: {error} ({diagnostics})", retryable)

    async def fetch_page(self, url: str, retries: int = 2, *, retry_offset: int = 0) -> FetchedPage:
        if not self.allowed(url):
            raise ValueError(f"Refusing URL outside allowed host {self.host}: {url}")
        await self.start()
        config = self._config(url)
        for attempt in range(max(0, retries) + 1):
            try:
                async with self._slots:
                    await self._wait_turn()
                    result = await self._crawler.arun(url=url, config=config)
                page = self._page(url, result)
                return FetchedPage(page.html, page.diagnostics, attempt + 1)
            except FetchError as exc:
                error = exc
            except Exception as exc:
                error = FetchError(f"Fetch failed for {url}: {type(exc).__name__}: {exc}")
            error.attempts = attempt + 1
            if not error.retryable or attempt >= retries:
                raise error
            await asyncio.sleep(min(8.0, 0.5 * (2 ** (attempt + retry_offset))))

    async def fetch_pages(self, urls: list[str]):
        """Stream one initial attempt per URL. The consumer handles retries after the batch."""
        if any(not self.allowed(url) for url in urls):
            raise ValueError("Batch contains a URL outside the allowed host")
        if not urls:
            return
        if len(urls) == 1 or self.concurrency == 1:
            for url in urls:
                try:
                    page = await self.fetch_page(url, retries=0)
                except FetchError as exc:
                    yield url, exc
                else:
                    yield url, page
            return
        await self.start()
        dispatcher = StreamingDispatcher(
            max_session_permit=self.concurrency, rate_limiter=PacedRateLimiter(self),
        )
        stream = await self._crawler.arun_many(
            urls=urls, config=self._config(urls[0], stream=True), dispatcher=dispatcher,
        )
        try:
            async with aclosing(stream):
                async for result in stream:
                    try:
                        page = self._page(result.url, result)
                    except FetchError as exc:
                        yield result.url, exc
                    else:
                        yield result.url, page
        finally:
            if dispatcher.stream is not None:
                await dispatcher.stream.aclose()
