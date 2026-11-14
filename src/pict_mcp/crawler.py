from __future__ import annotations

import asyncio
import time
from urllib.parse import urlparse

from pict_mcp.config import Settings
from pict_mcp.robots import RobotsPolicy


class Crawler:
    """One shared Crawl4AI browser, host guard, robots check and polite request gate."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self.host = urlparse(settings.pict_base_url).netloc.casefold()
        self._crawler = None
        self._slots = asyncio.Semaphore(settings.crawl_concurrency)
        self._gate = asyncio.Lock()
        self._last_request = 0.0
        self._robots = RobotsPolicy(settings.pict_base_url, settings.crawl_user_agent)

    def _allowed(self, url: str) -> bool:
        parsed = urlparse(url)
        return parsed.scheme in {"http", "https"} and parsed.netloc.casefold() == self.host

    async def start(self) -> None:
        if self._crawler is not None:
            return
        from crawl4ai import AsyncWebCrawler, BrowserConfig

        config = BrowserConfig(
            browser_type="chromium", headless=True, text_mode=True,
            user_agent=self.settings.crawl_user_agent,
        )
        self._crawler = AsyncWebCrawler(config=config)
        await self._crawler.start()

    async def close(self) -> None:
        if self._crawler is not None:
            crawler, self._crawler = self._crawler, None
            await crawler.close()

    async def __aenter__(self) -> "Crawler":
        await self.start()
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        await self.close()

    async def _wait_turn(self) -> None:
        async with self._gate:
            delay = self.settings.crawl_min_delay_seconds - (time.monotonic() - self._last_request)
            if delay > 0:
                await asyncio.sleep(delay)
            self._last_request = time.monotonic()

    async def _run_once(self, url: str, check_robots: bool):
        from crawl4ai import CacheMode, CrawlerRunConfig

        config = CrawlerRunConfig(
            cache_mode=CacheMode.BYPASS, wait_until="domcontentloaded",
            page_timeout=self.settings.crawl_timeout_ms,
            check_robots_txt=check_robots,
            user_agent=self.settings.crawl_user_agent,
            exclude_external_links=True,
        )
        async with self._slots:
            await self._wait_turn()
            return await self._crawler.arun(url=url, config=config)

    async def _fetch_robots(self, robots_url: str) -> tuple[str, int | None]:
        if not self._allowed(robots_url):
            raise ValueError("Robots URL is outside the configured source host.")
        result = await self._run_once(robots_url, check_robots=False)
        status = getattr(result, "status_code", None)
        html = getattr(result, "html", None) or ""
        success = bool(getattr(result, "success", False))
        if not success and (status is None or status < 400):
            raise RuntimeError(getattr(result, "error_message", None) or "robots.txt fetch failed")
        return html, status or (200 if success else None)

    async def fetch(self, url: str, retries: int = 2) -> str:
        if not self._allowed(url):
            raise ValueError(f"Refusing URL outside {self.host}: {url}")
        if self._crawler is None:
            raise RuntimeError("Crawler is not started; use 'async with Crawler(settings)'.")

        if not await self._robots.allowed(url, self._fetch_robots):
            raise PermissionError(f"robots.txt disallows this URL: {url}")

        last_error = "unknown fetch error"
        for attempt in range(max(0, retries) + 1):
            try:
                result = await self._run_once(url, check_robots=True)
                status = getattr(result, "status_code", None) or 200
                final_url = getattr(result, "url", None) or url
                if not self._allowed(final_url):
                    raise ValueError(f"Refusing cross-host redirect to {final_url}")
                if getattr(result, "success", False) and status < 400:
                    html = getattr(result, "html", None)
                    if html:
                        return html
                    last_error = "Crawl4AI returned an empty HTML document"
                else:
                    last_error = getattr(result, "error_message", None) or f"HTTP {status}"
                    if 400 <= status < 500 and status != 429:
                        break
            except PermissionError:
                raise
            except Exception as exc:
                last_error = str(exc)
            if attempt < retries:
                await asyncio.sleep(0.5 * (2 ** attempt))
        raise RuntimeError(f"Fetch failed for {url}: {last_error}")
