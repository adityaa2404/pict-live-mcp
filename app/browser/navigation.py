from __future__ import annotations

import asyncio
from typing import Optional
from urllib.parse import urlparse

from playwright.async_api import Page, TimeoutError as PlaywrightTimeoutError

from app.browser.manager import browser_manager
from app.config.settings import settings
from app.utils.logger import logger


class NonRetryableNavigationError(RuntimeError):
    """An HTTP client error that will not succeed by retrying the same URL."""


class NavigationEngine:
    """Fetches only public pages belonging to the configured PICT Live host."""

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
    async def fetch_page_html(url: str, retries: int = 2) -> str:
        if not NavigationEngine._is_allowed_url(url):
            raise ValueError("Refusing to navigate outside the configured PICT Live host.")

        path = urlparse(url).path.rstrip("/")
        is_sitemap = path.lower().endswith(".xml")
        is_experience = path.startswith("/single/")

        for attempt in range(1, retries + 2):
            page: Optional[Page] = None
            try:
                page = await browser_manager.get_page()
                logger.info(f"Navigating to {url} (Attempt {attempt}/{retries + 1})...")

                response = await page.goto(
                    url,
                    wait_until="domcontentloaded",
                    timeout=settings.browser_timeout_ms,
                )
                if response is not None and 400 <= response.status < 500:
                    raise NonRetryableNavigationError(
                        f"HTTP {response.status} returned for {url}."
                    )

                if not NavigationEngine._is_allowed_url(page.url):
                    raise ValueError("Navigation redirected outside the configured PICT Live host.")

                # Wait for the content needed by the caller instead of networkidle,
                # which can time out on pages with analytics or persistent requests.
                # Detail pages are server-rendered around an h1; listing pages need
                # experience links to be present before lazy-load scrolling begins.
                selector = "h1" if is_experience else 'a[href*="/single/"]'
                if not is_sitemap:
                    readiness_timeout = min(settings.browser_timeout_ms, 4000)
                    try:
                        await page.wait_for_selector(
                            selector,
                            state="attached",
                            timeout=readiness_timeout,
                        )
                    except PlaywrightTimeoutError:
                        logger.debug(
                            f"Expected content selector {selector!r} not found for {url}; "
                            "proceeding with the available DOM."
                        )

                # Scrolling is useful on discovery pages, but detail pages already
                # contain the experience body and do not need a full-page scroll.
                if not is_sitemap and not is_experience:
                    await NavigationEngine.scroll_to_bottom(page)
                    await page.wait_for_timeout(150)

                return await page.content()

            except NonRetryableNavigationError:
                raise
            except Exception as exc:
                logger.warning(f"Navigation error for {url}: {exc}")
                if attempt > retries:
                    raise RuntimeError(
                        f"Failed to navigate to {url} after {retries + 1} attempts: {exc}"
                    ) from exc
                await asyncio.sleep(1)
            finally:
                await browser_manager.close_page(page)

        return ""

    @staticmethod
    async def scroll_to_bottom(page: Page, step: int = 300, delay: float = 0.1) -> None:
        try:
            await page.evaluate(
                """async ({ step, delay }) => {
                    await new Promise((resolve) => {
                        let totalHeight = 0;
                        const timer = setInterval(() => {
                            const scrollHeight = document.body.scrollHeight;
                            window.scrollBy(0, step);
                            totalHeight += step;

                            if (totalHeight >= scrollHeight || totalHeight > 5000) {
                                clearInterval(timer);
                                resolve();
                            }
                        }, delay);
                    });
                }""",
                {"step": step, "delay": int(delay * 1000)},
            )
        except Exception as exc:
            logger.debug(f"Scroll evaluate error: {exc}")
