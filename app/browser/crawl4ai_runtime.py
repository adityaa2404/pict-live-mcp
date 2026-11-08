from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass
from typing import Mapping, Optional
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup
from crawl4ai import (
    AsyncWebCrawler,
    BrowserConfig,
    CacheMode,
    CrawlerRunConfig,
)

from app.browser.policy import crawl_policy, parse_retry_after
from app.config.settings import settings
from app.utils.logger import logger


class Crawl4AIHTTPError(RuntimeError):
    def __init__(
        self,
        status_code: int,
        url: str,
        headers: Mapping[str, str] | None = None,
    ) -> None:
        self.status_code = status_code
        self.url = url
        self.headers = dict(headers or {})
        super().__init__(f"HTTP {status_code} returned for {url}.")


@dataclass(frozen=True)
class CrawlFetchResult:
    html: str
    markdown: str
    status_code: int | None
    headers: dict[str, str]
    final_url: str
    transport: str


class Crawl4AIRuntime:
    """Polite HTTP-first fetcher with a shared Chromium fallback."""

    MAX_REDIRECTS = 3
    REDIRECT_STATUS_CODES = {301, 302, 303, 307, 308}
    RETRYABLE_STATUS_CODES = {408, 425, 429, 500, 502, 503, 504}

    def __init__(self) -> None:
        self._crawler: Optional[AsyncWebCrawler] = None
        self._start_lock = asyncio.Lock()
        self._close_lock = asyncio.Lock()
        self._slots = asyncio.Semaphore(max(1, settings.crawl_concurrency))
        self._http_client: Optional[httpx.AsyncClient] = None

    def _client(self) -> httpx.AsyncClient:
        if self._http_client is None:
            timeout = httpx.Timeout(
                connect=5.0,
                read=max(5.0, settings.browser_timeout_ms / 1000),
                write=10.0,
                pool=5.0,
            )
            limits = httpx.Limits(
                max_connections=max(2, settings.crawl_concurrency),
                max_keepalive_connections=max(1, settings.crawl_concurrency),
            )
            self._http_client = httpx.AsyncClient(
                timeout=timeout,
                limits=limits,
                follow_redirects=False,
                headers={
                    "User-Agent": settings.crawl_user_agent,
                    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.5",
                },
            )
        return self._http_client

    @staticmethod
    def _same_origin(left: str, right: str) -> bool:
        a, b = urlparse(left), urlparse(right)
        return (
            a.scheme.casefold() == b.scheme.casefold()
            and a.netloc.casefold() == b.netloc.casefold()
        )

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
                user_agent=settings.crawl_user_agent,
                headers={"User-Agent": settings.crawl_user_agent},
                extra_args=[
                    "--disable-gpu",
                    "--disable-extensions",
                    "--disable-background-networking",
                ],
            )
            crawler = AsyncWebCrawler(config=browser_config)
            await crawler.start()
            self._crawler = crawler
            logger.info("Crawl4AI browser started (headless={}).", settings.headless)

    async def _http_get(self, url: str, headers: Mapping[str, str] | None = None) -> httpx.Response:
        client = self._client()
        origin = crawl_policy._origin(url)
        current_url = url
        request_headers = dict(headers or {})
        for _ in range(self.MAX_REDIRECTS + 1):
            response = await client.get(
                current_url,
                headers=request_headers,
                follow_redirects=False,
            )
            if response.status_code not in self.REDIRECT_STATUS_CODES:
                if not self._same_origin(current_url, url):
                    raise ValueError("HTTP redirect changed the source origin.")
                return response
            location = response.headers.get("location")
            if not location:
                raise RuntimeError(f"Redirect from {current_url} did not include a Location header.")
            redirected = urljoin(current_url, location)
            if not self._same_origin(redirected, url):
                raise ValueError("Refusing to follow a redirect outside the requested source origin.")
            robots = await crawl_policy._robots(origin, client)
            if not robots.can_fetch(settings.crawl_user_agent, redirected):
                raise ValueError(
                    f"robots.txt disallows this crawler from following redirect to {redirected}"
                )
            await crawl_policy.wait_for_redirect(origin, robots, redirected)
            current_url = redirected
        raise RuntimeError(f"Too many redirects while fetching {url}.")

    @staticmethod
    def _static_html_is_useful(url: str, html: str, content_type: str) -> bool:
        path = urlparse(url).path.casefold()
        if path.endswith(".xml") or "xml" in content_type:
            return bool(html.strip())
        if "html" not in content_type and "<html" not in html[:500].casefold():
            return False
        soup = BeautifulSoup(html, "lxml")
        has_structured_data = bool(soup.select_one('script[type="application/ld+json"]'))
        for node in soup(["script", "style", "noscript", "svg"]):
            node.decompose()
        visible_text = soup.get_text(" ", strip=True)
        has_content_container = bool(soup.select_one("article, main"))
        minimum = max(20, int(settings.crawl_static_min_text_chars))
        return len(visible_text) >= minimum or has_structured_data or (
            has_content_container and len(visible_text) >= 20
        )

    @staticmethod
    def _markdown_from_browser(result: object) -> str:
        value = getattr(result, "markdown", "")
        if isinstance(value, str):
            return value
        return (
            getattr(value, "raw_markdown", None)
            or getattr(value, "fit_markdown", None)
            or ""
        )

    async def _browser_fetch(
        self,
        url: str,
        *,
        wait_for: Optional[str],
        bypass_cache: bool,
        scan_full_page: bool,
    ) -> CrawlFetchResult:
        await self.start()
        if self._crawler is None:
            raise RuntimeError("Crawl4AI failed to initialize.")

        run_config = CrawlerRunConfig(
            cache_mode=CacheMode.BYPASS if bypass_cache else CacheMode.ENABLED,
            wait_until="domcontentloaded",
            page_timeout=settings.browser_timeout_ms,
            wait_for=wait_for,
            check_robots_txt=True,
            user_agent=settings.crawl_user_agent,
            scan_full_page=scan_full_page,
            scroll_delay=0.1,
            exclude_external_links=True,
        )

        async with self._slots:
            started = time.perf_counter()
            logger.info("Chromium fallback started: {}", url)
            try:
                result = await self._crawler.arun(url=url, config=run_config)
            except Exception:
                logger.exception("Chromium fallback crashed: {}", url)
                raise
            elapsed_ms = round((time.perf_counter() - started) * 1000, 1)

        status_code = getattr(result, "status_code", None)
        response_headers = getattr(result, "response_headers", None) or {}
        if status_code is not None and 400 <= status_code < 600:
            logger.warning("Chromium fallback returned HTTP {} for {}.", status_code, url)
            raise Crawl4AIHTTPError(int(status_code), url, response_headers)

        if not getattr(result, "success", False):
            detail = getattr(result, "error_message", None) or "Unknown Crawl4AI error"
            logger.warning("Chromium fallback failed for {} after {} ms: {}", url, elapsed_ms, detail)
            raise RuntimeError(f"Crawl4AI failed for {url}: {detail}")

        final_url = getattr(result, "url", url)
        if not self._same_origin(final_url, url):
            raise ValueError("Crawl redirected outside the requested source origin.")

        html = getattr(result, "html", None) or getattr(result, "cleaned_html", None)
        if not html:
            raise RuntimeError(f"Crawl4AI returned no HTML for {url}.")

        markdown = self._markdown_from_browser(result)
        logger.info(
            "Chromium fallback succeeded: {} ({} ms, {} HTML chars).",
            url,
            elapsed_ms,
            len(html),
        )
        return CrawlFetchResult(
            html=html,
            markdown=markdown,
            status_code=int(status_code) if status_code is not None else None,
            headers={str(k).casefold(): str(v) for k, v in dict(response_headers).items()},
            final_url=final_url,
            transport="chromium",
        )

    def _retry_delay(self, url: str, headers: Mapping[str, str], attempt: int) -> float:
        retry_after = parse_retry_after(
            next((value for key, value in headers.items() if key.casefold() == "retry-after"), None)
        )
        backoff = min(
            max(0.0, float(settings.crawl_retry_backoff_seconds)) * (2 ** attempt),
            max(1.0, float(settings.crawl_retry_max_delay_seconds)),
        )
        # Retry-After is an upstream instruction and must not be shortened
        # to our local exponential-backoff ceiling.
        delay = max(backoff, retry_after or 0.0)
        crawl_policy.defer_host(url, delay)
        return delay

    async def fetch_page_response(
        self,
        url: str,
        *,
        wait_for: Optional[str] = None,
        bypass_cache: bool = True,
        scan_full_page: bool = False,
        request_headers: Mapping[str, str] | None = None,
        not_modified_html: str | None = None,
    ) -> CrawlFetchResult:
        """Try an ordinary HTTP response first and fall back to Chromium for JS shells.

        The response includes validators so callers can persist ETag and
        Last-Modified values alongside their source-index records.
        """
        headers = dict(request_headers or {})
        headers.setdefault("User-Agent", settings.crawl_user_agent)
        headers.setdefault("Accept", "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.5")
        retries = max(0, min(int(settings.crawl_max_retries), 5))
        last_transport_error: Exception | None = None

        for attempt in range(retries + 1):
            async with crawl_policy.request_slot(url, self._client()):
                browser_target = url
                if settings.crawl_http_first_enabled:
                    try:
                        started = time.perf_counter()
                        response = await self._http_get(url, headers)
                        # The manual HTTP redirect chain has already checked
                        # same-origin and robots rules for each redirect target.
                        browser_target = str(response.url)
                        status = response.status_code
                        response_headers = {
                            str(key).casefold(): str(value)
                            for key, value in response.headers.items()
                        }

                        if status == 304:
                            if not_modified_html:
                                return CrawlFetchResult(
                                    html=not_modified_html,
                                    markdown="",
                                    status_code=304,
                                    headers=response_headers,
                                    final_url=str(response.url),
                                    transport="http_304",
                                )
                            # A conditional response without a body cache is not
                            # usable. Retry once without validators.
                            headers.pop("If-None-Match", None)
                            headers.pop("If-Modified-Since", None)
                            response = await self._http_get(url, headers)
                            status = response.status_code
                            response_headers = {
                                str(key).casefold(): str(value)
                                for key, value in response.headers.items()
                            }

                        if status in self.RETRYABLE_STATUS_CODES:
                            delay = self._retry_delay(url, response_headers, attempt)
                            logger.warning(
                                "HTTP {} while fetching {} (attempt {}/{}); retrying after {:.1f}s.",
                                status,
                                url,
                                attempt + 1,
                                retries + 1,
                                delay,
                            )
                            if attempt < retries:
                                continue
                            raise Crawl4AIHTTPError(status, url, response_headers)

                        if 400 <= status < 500:
                            raise Crawl4AIHTTPError(status, url, response_headers)
                        if status >= 500:
                            raise Crawl4AIHTTPError(status, url, response_headers)

                        if 200 <= status < 300:
                            content_type = response.headers.get("content-type", "").casefold()
                            html = response.text
                            if self._static_html_is_useful(url, html, content_type):
                                elapsed_ms = round((time.perf_counter() - started) * 1000, 1)
                                logger.info(
                                    "HTTP fetch succeeded: {} ({} ms, {} chars).",
                                    url,
                                    elapsed_ms,
                                    len(html),
                                )
                                return CrawlFetchResult(
                                    html=html,
                                    markdown="",
                                    status_code=status,
                                    headers=response_headers,
                                    final_url=str(response.url),
                                    transport="http",
                                )
                    except Crawl4AIHTTPError:
                        raise
                    except (httpx.HTTPError, OSError) as exc:
                        last_transport_error = exc
                        logger.info("HTTP-first fetch unavailable for {}: {}; trying Chromium.", url, exc)

                try:
                    return await self._browser_fetch(
                        browser_target,
                        wait_for=wait_for,
                        bypass_cache=bypass_cache,
                        scan_full_page=scan_full_page,
                    )
                except Crawl4AIHTTPError as exc:
                    if exc.status_code not in self.RETRYABLE_STATUS_CODES or attempt >= retries:
                        raise
                    self._retry_delay(url, exc.headers, attempt)
                    continue

        if last_transport_error is not None:
            raise RuntimeError(f"Could not fetch {url} over HTTP or Chromium: {last_transport_error}")
        raise RuntimeError(f"Could not fetch {url}.")

    async def fetch_page(
        self,
        url: str,
        *,
        wait_for: Optional[str] = None,
        bypass_cache: bool = True,
        scan_full_page: bool = False,
    ) -> tuple[str, str]:
        response = await self.fetch_page_response(
            url,
            wait_for=wait_for,
            bypass_cache=bypass_cache,
            scan_full_page=scan_full_page,
        )
        return response.html, response.markdown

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
                logger.info("Crawl4AI browser closed.")
            client, self._http_client = self._http_client, None
            if client is not None:
                await client.aclose()


crawl4ai_runtime = Crawl4AIRuntime()
