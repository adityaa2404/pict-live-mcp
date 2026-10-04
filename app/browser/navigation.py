import asyncio
from typing import Optional
from playwright.async_api import Page, TimeoutError as PlaywrightTimeoutError
from app.browser.manager import browser_manager
from app.config.settings import settings
from app.utils.logger import logger


class NavigationEngine:
    """
    Handles robust browser navigation, scrolling lazy content, and network idle waits.
    """

    @staticmethod
    async def fetch_page_html(url: str, retries: int = 2) -> str:
        """
        Navigates to URL, waits for network idle, scrolls to load lazy components, and returns full rendered HTML.
        """
        for attempt in range(1, retries + 2):
            page: Optional[Page] = None
            try:
                page = await browser_manager.get_page()
                logger.info(f"Navigating to {url} (Attempt {attempt}/{retries + 1})...")
                
                await page.goto(url, wait_until="domcontentloaded", timeout=settings.browser_timeout_ms)
                
                # Wait briefly for dynamic React hydration
                try:
                    await page.wait_for_load_state("networkidle", timeout=5000)
                except PlaywrightTimeoutError:
                    logger.debug("Network idle timeout reached, proceeding with current DOM state.")

                # Scroll down to trigger lazy loading if applicable
                await NavigationEngine.scroll_to_bottom(page)
                
                content = await page.content()
                await browser_manager.close_page(page)
                return content

            except Exception as e:
                logger.warning(f"Navigation error for {url}: {e}")
                if page:
                    await browser_manager.close_page(page)
                if attempt > retries:
                    raise RuntimeError(f"Failed to navigate to {url} after {retries + 1} attempts: {e}")
                await asyncio.sleep(1)
        
        return ""

    @staticmethod
    async def scroll_to_bottom(page: Page, step: int = 300, delay: float = 0.1) -> None:
        try:
            await page.evaluate(f"""
                async () => {{
                    await new Promise((resolve) => {{
                        let totalHeight = 0;
                        const distance = {step};
                        const timer = setInterval(() => {{
                            const scrollHeight = document.body.scrollHeight;
                            window.scrollBy(0, distance);
                            totalHeight += distance;

                            if(totalHeight >= scrollHeight || totalHeight > 3000){{
                                clearInterval(timer);
                                resolve();
                            }}
                        }}, {int(delay * 1000)});
                    }});
                }}
            """)
        except Exception as e:
            logger.debug(f"Scroll evaluate error: {e}")
