from __future__ import annotations

import asyncio
from typing import Optional
from urllib.parse import urlparse

from playwright.async_api import Page, TimeoutError as PlaywrightTimeoutError

from app.browser.manager import browser_manager
from app.config.settings import settings
from app.utils.logger import logger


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

        for attempt in range(1, retries + 2):
            page: Optional[Page] = None
            try:
                page = await browser_manager.get_page()
                logger.info(f"Navigating to {url} (Attempt {attempt}/{retries + 1})...")

                await page.goto(
                    url,
                    wait_until="domcontentloaded",
                    timeout=settings.browser_timeout_ms,
                )
                if not NavigationEngine._is_allowed_url(page.url):
                    raise ValueError("Navigation redirected outside the configured PICT Live host.")

                try:
                    await page.wait_for_load_state("networkidle", timeout=5000)
                except PlaywrightTimeoutError:
                    logger.debug("Network idle timeout reached; proceeding with current DOM.")

                await NavigationEngine.scroll_to_bottom(page)
                await page.wait_for_timeout(150)
                return await page.content()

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
