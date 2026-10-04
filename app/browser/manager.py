from __future__ import annotations

import asyncio
from typing import Optional

from playwright.async_api import (
    async_playwright,
    Browser,
    BrowserContext,
    Page,
    Playwright,
)

from app.config.settings import settings
from app.utils.logger import logger


class BrowserManager:
    """Owns one Chromium instance and bounds concurrent Playwright pages."""

    _instance: Optional["BrowserManager"] = None

    def __init__(self) -> None:
        self._playwright: Optional[Playwright] = None
        self._browser: Optional[Browser] = None
        self._context: Optional[BrowserContext] = None
        self._page_slots: Optional[asyncio.Semaphore] = None
        self._leased_pages: set[int] = set()
        self._lock = asyncio.Lock()

    @classmethod
    def get_instance(cls) -> "BrowserManager":
        if cls._instance is None:
            cls._instance = BrowserManager()
        return cls._instance

    async def initialize(self) -> None:
        async with self._lock:
            if self._browser is not None and self._browser.is_connected():
                return

            logger.info("Initializing Playwright Chromium browser...")
            self._playwright = await async_playwright().start()
            self._browser = await self._playwright.chromium.launch(
                headless=settings.headless,
                args=[
                    "--no-sandbox",
                    "--disable-setuid-sandbox",
                    "--disable-dev-shm-usage",
                    "--disable-gpu",
                ],
            )
            self._context = await self._browser.new_context(
                viewport={"width": 1280, "height": 800},
                user_agent=(
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/120.0.0.0 Safari/537.36"
                ),
            )
            self._page_slots = asyncio.Semaphore(max(1, settings.max_concurrent_tabs))
            self._leased_pages.clear()
            logger.info("Playwright browser initialized successfully.")

    async def get_page(self) -> Page:
        await self.initialize()
        if not self._context or not self._page_slots:
            raise RuntimeError("Browser context is not initialized.")

        await self._page_slots.acquire()
        try:
            page = await self._context.new_page()
            page.set_default_timeout(settings.browser_timeout_ms)
            self._leased_pages.add(id(page))
            return page
        except Exception:
            self._page_slots.release()
            raise

    async def close_page(self, page: Optional[Page]) -> None:
        if page is None:
            return

        leased = id(page) in self._leased_pages
        try:
            if not page.is_closed():
                await page.close()
        except Exception as exc:
            logger.warning(f"Error closing page: {exc}")
        finally:
            if leased:
                self._leased_pages.discard(id(page))
                if self._page_slots is not None:
                    self._page_slots.release()

    async def close(self) -> None:
        async with self._lock:
            if self._context:
                await self._context.close()
                self._context = None
            if self._browser:
                await self._browser.close()
                self._browser = None
            if self._playwright:
                await self._playwright.stop()
                self._playwright = None
            self._leased_pages.clear()
            self._page_slots = None
            logger.info("Playwright browser manager shut down cleanly.")


browser_manager = BrowserManager.get_instance()
