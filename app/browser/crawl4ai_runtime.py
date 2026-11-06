from __future__ import annotations

import asyncio
from typing import Optional
from urllib.parse import urlparse

from crawl4ai import (
    AsyncWebCrawler,
    BrowserConfig,
    CacheMode,
    CrawlerRunConfig,
)

from app.config.settings import settings


class Crawl4AIHTTPError(RuntimeError):
    def __init__(self, status_code: int, url: str) -> None:
        self.status_code = status_code
        self.url = url
        super().__init__(f"HTTP {status_code} returned for {url}.")


class Crawl4AIRuntime:
    """One shared, low-overhead Crawl4AI browser for every configured source."""

    def __init__(self) -> None:
        self._crawler: Optional[AsyncWebCrawler] = None
        self._start_lock = asyncio.Lock()
        self._close_lock = asyncio.Lock()
        self._slots = asyncio.Semaphore(max(1, settings.crawl_concurrency))

    async def start(self) -> None:
        async with self._start_lock:
            if self._crawler is not None:
                return

            browser_config = BrowserConfig(
                browser_type="chromium",
                headless=settings.headless,
                verbose=False,
                text_mode=True,
                light_mode=True,
                extra_args=[
                    "--disable-gpu",
                    "--disable-extensions",
                    "--disable-background-networking",
                ],
            )
            crawler = AsyncWebCrawler(config=browser_config)
            await crawler.start()
            self._crawler = crawler

    async def fetch_page(
        self,
        url: str,
        *,
        wait_for: Optional[str] = None,
        bypass_cache: bool = True,
        scan_full_page: bool = False,
    ) -> tuple[str, str]:
        await self.start()
        if self._crawler is None:
            raise RuntimeError("Crawl4AI failed to initialize.")

        run_config = CrawlerRunConfig(
            cache_mode=CacheMode.BYPASS if bypass_cache else CacheMode.ENABLED,
            wait_until="domcontentloaded",
            page_timeout=settings.browser_timeout_ms,
            wait_for=wait_for,
            scan_full_page=scan_full_page,
            scroll_delay=0.1,
            exclude_external_links=True,
        )

        async with self._slots:
            result = await self._crawler.arun(url=url, config=run_config)

        status_code = getattr(result, "status_code", None)
        if status_code is not None and 400 <= status_code < 500:
            raise Crawl4AIHTTPError(status_code, url)

        if not getattr(result, "success", False):
            detail = getattr(result, "error_message", None) or "Unknown Crawl4AI error"
            raise RuntimeError(f"Crawl4AI failed for {url}: {detail}")

        final_url = getattr(result, "url", url)
        if urlparse(final_url).netloc.casefold() != urlparse(url).netloc.casefold():
            raise ValueError("Crawl redirected outside the requested host.")

        html = getattr(result, "html", None) or getattr(result, "cleaned_html", None)
        if not html:
            raise RuntimeError(f"Crawl4AI returned no HTML for {url}.")

        markdown_result = getattr(result, "markdown", "")
        if isinstance(markdown_result, str):
            markdown = markdown_result
        else:
            markdown = (
                getattr(markdown_result, "raw_markdown", None)
                or getattr(markdown_result, "fit_markdown", None)
                or ""
            )
        return html, markdown

    async def fetch_html(
        self,
        url: str,
        *,
        wait_for: Optional[str] = None,
        bypass_cache: bool = True,
        scan_full_page: bool = False,
    ) -> str:
        html, _ = await self.fetch_page(
            url,
            wait_for=wait_for,
            bypass_cache=bypass_cache,
            scan_full_page=scan_full_page,
        )
        return html

    async def close(self) -> None:
        async with self._close_lock:
            crawler, self._crawler = self._crawler, None
            if crawler is not None:
                await crawler.close()


crawl4ai_runtime = Crawl4AIRuntime()
