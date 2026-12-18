from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass
from urllib.parse import urlparse

from crawl4ai import AsyncWebCrawler, BrowserConfig, CacheMode, CrawlerRunConfig


@dataclass(frozen=True)
class FetchedPage:
    html: str
    diagnostics: str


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
        self._slots = asyncio.Semaphore(max(1, concurrency))
        self._gate = asyncio.Lock()
        self._last_request = 0.0
        self._crawler = None

    async def start(self):
        if self._crawler is None:
            config = BrowserConfig(browser_type="chromium", headless=True, user_agent=self.user_agent)
            self._crawler = AsyncWebCrawler(config=config)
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

    async def fetch(self, url: str, retries: int = 2) -> str:
        return (await self.fetch_page(url, retries)).html

    async def fetch_page(self, url: str, retries: int = 2) -> FetchedPage:
        if not self.allowed(url):
            raise ValueError(f"Refusing URL outside allowed host {self.host}: {url}")
        await self.start()
        is_interview = urlparse(url).path.startswith("/single/")
        article_timeout_ms = min(10_000, self.timeout_ms)
        config = CrawlerRunConfig(
            cache_mode=CacheMode.BYPASS, wait_until="domcontentloaded",
            wait_for="css:article" if is_interview else None,
            wait_for_timeout=article_timeout_ms if is_interview else None,
            page_timeout=self.timeout_ms, check_robots_txt=True,
            user_agent=self.user_agent, exclude_external_links=True,
            capture_console_messages=True,
        )
        last_error = "unknown crawler error"
        diagnostics = None
        for attempt in range(max(0, retries) + 1):
            try:
                async with self._slots:
                    await self._wait_turn()
                    result = await self._crawler.arun(url=url, config=config)
            except Exception as exc:
                last_error = f"{type(exc).__name__}: {exc}"
                diagnostics = None
            else:
                status = getattr(result, "redirected_status_code", None) or getattr(result, "status_code", None)
                diagnostics = _diagnostics(result, url)
                if result.success and (status is None or status < 400):
                    html = getattr(result, "html", None) or getattr(result, "cleaned_html", None)
                    if html:
                        return FetchedPage(html, diagnostics)
                    last_error = "Crawl4AI returned empty HTML"
                else:
                    last_error = getattr(result, "error_message", None) or f"HTTP {status}"
                    if status and 400 <= status < 500 and status != 429:
                        break
                    if "blocked by anti-bot protection" in last_error.casefold():
                        break

            if is_interview and "wait condition failed" in last_error.casefold():
                last_error = f"Interview article did not appear within {article_timeout_ms / 1000:g}s"
            if attempt < retries:
                await asyncio.sleep(min(8.0, 0.5 * (2 ** attempt)))
        context = f" ({diagnostics})" if diagnostics else ""
        raise RuntimeError(f"Fetch failed for {url}: {last_error}{context}")
