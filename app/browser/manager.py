import asyncio
from typing import Optional
from playwright.async_api import async_playwright, Playwright, Browser, BrowserContext, Page
from app.config.settings import settings
from app.utils.logger import logger


class BrowserManager:
    """
    Manages Playwright browser instance lifecycle.
    Reuses a single browser instance with multiple pages/tabs to optimize memory and response speed.
    """
    _instance: Optional["BrowserManager"] = None

    def __init__(self):
        self._playwright: Optional[Playwright] = None
        self._browser: Optional[Browser] = None
        self._context: Optional[BrowserContext] = None
        self._lock = asyncio.Lock()

    @classmethod
    def get_instance(cls) -> "BrowserManager":
        if cls._instance is None:
            cls._instance = BrowserManager()
        return cls._instance

    async def initialize(self) -> None:
        async with self._lock:
            if self._browser is None or not self._browser.is_connected():
                logger.info("Initializing Playwright Chromium browser...")
                self._playwright = await async_playwright().start()
                self._browser = await self._playwright.chromium.launch(
                    headless=settings.headless,
                    args=[
                        "--no-sandbox",
                        "--disable-setuid-sandbox",
                        "--disable-dev-shm-usage",
                        "--disable-gpu",
                    ]
                )
                self._context = await self._browser.new_context(
                    viewport={"width": 1280, "height": 800},
                    user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
                )
                logger.info("Playwright browser initialized successfully.")

    async def get_page(self) -> Page:
        await self.initialize()
        if not self._context:
            raise RuntimeError("BrowserContext is not initialized.")
        
        # Check tab limit
        pages = self._context.pages
        if len(pages) >= settings.max_concurrent_tabs:
            logger.warning(f"Max tabs ({settings.max_concurrent_tabs}) reached, closing oldest idle tab.")
            await pages[0].close()

        page = await self._context.new_page()
        page.set_default_timeout(settings.browser_timeout_ms)
        return page

    async def close_page(self, page: Page) -> None:
        try:
            if page and not page.is_closed():
                await page.close()
        except Exception as e:
            logger.warning(f"Error closing page: {e}")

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
            logger.info("Playwright browser manager shut down cleanly.")


browser_manager = BrowserManager.get_instance()
