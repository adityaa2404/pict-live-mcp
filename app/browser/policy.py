from __future__ import annotations

import asyncio
import email.utils
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import AsyncIterator
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import httpx

from app.config.settings import settings


class CrawlDisallowedError(PermissionError):
    """Raised when robots.txt does not permit this crawler to fetch a URL."""


class CrawlPolicyError(RuntimeError):
    """Raised when crawl policy cannot safely be evaluated."""


def parse_retry_after(value: str | None, *, now: datetime | None = None) -> float | None:
    """Parse Retry-After as delta-seconds or an HTTP date."""
    if not value:
        return None
    try:
        return max(0.0, float(value.strip()))
    except (TypeError, ValueError):
        pass
    try:
        retry_at = email.utils.parsedate_to_datetime(value)
        if retry_at.tzinfo is None:
            retry_at = retry_at.replace(tzinfo=timezone.utc)
        current = now or datetime.now(timezone.utc)
        if current.tzinfo is None:
            current = current.replace(tzinfo=timezone.utc)
        return max(0.0, (retry_at - current).total_seconds())
    except (TypeError, ValueError, OverflowError):
        return None


def _deny_all_parser(robots_url: str) -> RobotFileParser:
    parser = RobotFileParser(robots_url)
    parser.parse(["User-agent: *", "Disallow: /"])
    return parser


def _allow_all_parser(robots_url: str) -> RobotFileParser:
    parser = RobotFileParser(robots_url)
    parser.parse(["User-agent: *", "Allow: /"])
    return parser


class CrawlPolicy:
    """Per-host robots enforcement, request spacing, and Retry-After backoff.

    The limiter is process-local. Deployments running multiple MCP processes
    should keep their total replica count and per-process concurrency modest.
    """

    MAX_ROBOTS_BYTES = 512 * 1024
    MAX_ROBOTS_REDIRECTS = 3

    def __init__(self) -> None:
        self._robots_cache: dict[str, tuple[RobotFileParser, float]] = {}
        self._robots_locks: dict[str, asyncio.Lock] = {}
        self._host_locks: dict[str, asyncio.Lock] = {}
        self._last_started: dict[str, float] = {}
        self._blocked_until: dict[str, float] = {}

    @staticmethod
    def _origin(url: str) -> str:
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            raise ValueError("Crawler only accepts absolute HTTP(S) URLs.")
        if parsed.username or parsed.password:
            raise ValueError("Crawler URLs must not contain embedded credentials.")
        return f"{parsed.scheme.casefold()}://{parsed.netloc.casefold()}"

    async def _load_robots(
        self,
        origin: str,
        client: httpx.AsyncClient,
    ) -> RobotFileParser:
        robots_url = f"{origin}/robots.txt"
        current_url = robots_url
        try:
            for _ in range(self.MAX_ROBOTS_REDIRECTS + 1):
                response = await client.get(
                    current_url,
                    headers={"User-Agent": settings.crawl_user_agent},
                    follow_redirects=False,
                )
                if response.is_redirect:
                    location = response.headers.get("location")
                    if not location:
                        return _deny_all_parser(robots_url)
                    redirected = urljoin(current_url, location)
                    if self._origin(redirected) != origin:
                        return _deny_all_parser(robots_url)
                    current_url = redirected
                    continue

                if response.status_code in {404, 410}:
                    return _allow_all_parser(robots_url)
                if response.status_code in {401, 403, 429} or response.status_code >= 500:
                    return _deny_all_parser(robots_url)
                if not 200 <= response.status_code < 300:
                    return _deny_all_parser(robots_url)

                payload = response.content[: self.MAX_ROBOTS_BYTES]
                parser = RobotFileParser(robots_url)
                parser.parse(payload.decode(response.encoding or "utf-8", errors="replace").splitlines())
                return parser
            return _deny_all_parser(robots_url)
        except (httpx.HTTPError, OSError, UnicodeError, ValueError):
            # Fail closed when robots.txt could not be read safely. A transient
            # outage should not turn into permission to crawl every path.
            return _deny_all_parser(robots_url)

    async def _robots(
        self,
        origin: str,
        client: httpx.AsyncClient,
    ) -> RobotFileParser:
        now = time.monotonic()
        cached = self._robots_cache.get(origin)
        if cached and cached[1] > now:
            return cached[0]

        lock = self._robots_locks.setdefault(origin, asyncio.Lock())
        async with lock:
            now = time.monotonic()
            cached = self._robots_cache.get(origin)
            if cached and cached[1] > now:
                return cached[0]
            parser = await self._load_robots(origin, client)
            ttl = max(60, int(settings.crawl_robots_cache_seconds))
            self._robots_cache[origin] = (parser, now + ttl)
            return parser

    async def _request_delay(
        self,
        parser: RobotFileParser,
        url: str,
    ) -> float:
        delay = max(0.0, float(settings.crawl_min_host_delay_seconds))
        crawl_delay = parser.crawl_delay(settings.crawl_user_agent)
        if crawl_delay is None:
            crawl_delay = parser.crawl_delay("*")
        if crawl_delay is not None:
            delay = max(delay, float(crawl_delay))

        request_rate = parser.request_rate(settings.crawl_user_agent)
        if request_rate is None:
            request_rate = parser.request_rate("*")
        if request_rate is not None and request_rate.requests > 0:
            delay = max(delay, float(request_rate.seconds) / float(request_rate.requests))
        return delay

    async def _schedule_request_start(
        self,
        origin: str,
        parser: RobotFileParser,
        url: str,
    ) -> None:
        """Reserve a per-host start time without serializing the whole fetch."""
        host_lock = self._host_locks.setdefault(origin, asyncio.Lock())
        async with host_lock:
            delay = await self._request_delay(parser, url)
            now = time.monotonic()
            earliest = max(
                self._last_started.get(origin, 0.0) + delay,
                self._blocked_until.get(origin, 0.0),
            )
            if earliest > now:
                await asyncio.sleep(earliest - now)
            self._last_started[origin] = time.monotonic()

    async def wait_for_redirect(
        self,
        origin: str,
        parser: RobotFileParser,
        url: str,
    ) -> None:
        """Apply normal host spacing to a redirect request within an active slot."""
        await self._schedule_request_start(origin, parser, url)

    @asynccontextmanager
    async def request_slot(
        self,
        url: str,
        client: httpx.AsyncClient,
    ) -> AsyncIterator[None]:
        origin = self._origin(url)
        parser = await self._robots(origin, client)
        if not parser.can_fetch(settings.crawl_user_agent, url):
            raise CrawlDisallowedError(f"robots.txt disallows this crawler from fetching {url}")

        # Reserve only the request start, not the whole response lifetime. This
        # lets bounded in-flight requests overlap while preserving spacing.
        await self._schedule_request_start(origin, parser, url)
        yield

    def defer_host(self, url: str, seconds: float) -> None:
        origin = self._origin(url)
        # Do not shorten an origin's explicit Retry-After instruction.
        # The configured maximum applies to our own exponential backoff, not
        # to the upstream server's requested delay.
        delay = max(0.0, float(seconds))
        self._blocked_until[origin] = max(
            self._blocked_until.get(origin, 0.0),
            time.monotonic() + delay,
        )

    def clear(self) -> None:
        """Clear cached robots decisions and timing state; primarily for tests."""
        self._robots_cache.clear()
        self._robots_locks.clear()
        self._host_locks.clear()
        self._last_started.clear()
        self._blocked_until.clear()


crawl_policy = CrawlPolicy()
