from __future__ import annotations

import asyncio
from urllib.parse import urlparse

from app.browser.crawl4ai_runtime import (
    Crawl4AIHTTPError,
    CrawlFetchResult,
    crawl4ai_runtime,
)
from app.config.settings import settings
from app.utils.logger import logger


class NonRetryableNavigationError(RuntimeError):
    """An HTTP client error that will not succeed by retrying the same URL."""


class NavigationEngine:
    """Crawl4AI-backed navigation restricted to the configured PICT Live host."""

    @staticmethod
    def _is_allowed_url(url: str) -> bool:
        target = urlparse(url)
        base = urlparse(settings.pict_live_base_url)
        return (
            target.scheme in {"http", "https"}
            and bool(target.netloc)
            and target.netloc.casefold() == base.netloc.casefold()
        )

    @staticmethod
    async def fetch_page_response(
        url: str,
        *,
        request_headers: dict[str, str] | None = None,
        not_modified_html: str | None = None,
    ) -> CrawlFetchResult:
        if not NavigationEngine._is_allowed_url(url):
            raise ValueError("Refusing to navigate outside the configured PICT Live host.")
        path = urlparse(url).path.rstrip("/")
        is_sitemap = path.lower().endswith(".xml")
        return await crawl4ai_runtime.fetch_page_response(
            url,
            wait_for=None,
            bypass_cache=True,
            scan_full_page=not is_sitemap and not path.startswith("/single/"),
            request_headers=request_headers,
            not_modified_html=not_modified_html,
        )

    @staticmethod
    async def fetch_page_html(url: str, retries: int = 1) -> str:
        if not NavigationEngine._is_allowed_url(url):
            raise ValueError("Refusing to navigate outside the configured PICT Live host.")

        path = urlparse(url).path.rstrip("/")
        is_sitemap = path.lower().endswith(".xml")
        # Do not block navigation on selectors such as h1 or listing links.
        # Some valid pages render these late or use a different layout. The
        # deterministic parser decides whether the returned HTML is useful.
        for attempt in range(1, retries + 2):
            try:
                return await crawl4ai_runtime.fetch_html(
                    url,
                    wait_for=None,
                    bypass_cache=True,
                    scan_full_page=not is_sitemap and not path.startswith("/single/"),
                )
            except Crawl4AIHTTPError as exc:
                raise NonRetryableNavigationError(str(exc)) from exc
            except ValueError:
                raise
            except Exception as exc:
                logger.warning(
                    "Navigation error for {} (attempt {}/{}): {}",
                    url,
                    attempt,
                    retries + 1,
                    exc,
                )
                if attempt > retries:
                    raise RuntimeError(
                        f"Failed to navigate to {url} after {retries + 1} attempts: {exc}"
                    ) from exc
                await asyncio.sleep(min(attempt, 2))

        return ""
