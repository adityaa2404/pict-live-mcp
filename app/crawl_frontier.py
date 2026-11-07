"""Durable, leased crawl frontier with an in-process development fallback."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Optional

import redis.asyncio as aioredis

from app.config.settings import settings
from app.source_index import canonicalize_url
from app.utils.logger import logger


@dataclass(frozen=True)
class FrontierClaim:
    url: str
    priority: int


class CrawlFrontier:
    def __init__(self, redis_url: Optional[str] = None, prefix: Optional[str] = None) -> None:
        self._redis_url = redis_url if redis_url is not None else settings.crawl_redis_url
        self._prefix = (prefix if prefix is not None else settings.crawl_key_prefix).rstrip(":")
        self._redis: Optional[aioredis.Redis] = None
        self._retry_at = 0.0
        self._memory: dict[str, int] = {}
        self._leases: set[str] = set()

    def _key(self, suffix: str) -> str:
        return f"{self._prefix}:{suffix}"

    async def _client(self) -> Optional[aioredis.Redis]:
        if not self._redis_url:
            return None
        if self._redis is not None:
            return self._redis
        if time.monotonic() < self._retry_at:
            return None
        try:
            client = aioredis.from_url(
                self._redis_url,
                decode_responses=True,
                socket_connect_timeout=1.5,
                socket_timeout=1.5,
            )
            await client.ping()
            self._redis = client
            return client
        except Exception as exc:
            self._retry_at = time.monotonic() + max(1, settings.redis_retry_seconds)
            logger.warning("Crawl frontier unavailable ({}); using local fallback.", exc)
            return None

    async def enqueue(self, url: str, priority: int) -> None:
        canonical_url = canonicalize_url(url)
        priority = max(1, int(priority))
        self._memory[canonical_url] = max(priority, self._memory.get(canonical_url, 0))
        client = await self._client()
        if client is not None:
            try:
                # Lower sorted-set scores are claimed first.
                # Scores are negative priorities and ZPOPMIN claims first, so
                # a promotion is numerically smaller and must use LT.
                await client.zadd(self._key("frontier"), {canonical_url: -priority}, lt=True)
            except Exception as exc:
                logger.warning("Crawl-frontier enqueue failed ({}).", exc)

    async def claim(self, limit: int) -> list[FrontierClaim]:
        limit = max(0, limit)
        client = await self._client()
        claimed: list[FrontierClaim] = []
        if client is not None:
            for _ in range(limit):
                try:
                    popped = await client.zpopmin(self._key("frontier"), count=1)
                except Exception as exc:
                    logger.warning("Crawl-frontier claim failed ({}).", exc)
                    break
                if not popped:
                    break
                url, score = popped[0]
                lease_key = self._key(f"lease:{url}")
                try:
                    leased = await client.set(lease_key, "1", nx=True, ex=max(1, settings.crawl_lease_seconds))
                except Exception:
                    leased = False
                priority = max(1, int(-float(score)))
                if leased:
                    claimed.append(FrontierClaim(url=url, priority=priority))
                else:
                    await client.zadd(self._key("frontier"), {url: score})
            return claimed

        for url, priority in sorted(self._memory.items(), key=lambda item: (-item[1], item[0]))[:limit]:
            if url in self._leases:
                continue
            self._memory.pop(url, None)
            self._leases.add(url)
            claimed.append(FrontierClaim(url=url, priority=priority))
        return claimed

    async def complete(self, urls: list[str]) -> None:
        client = await self._client()
        for url in urls:
            canonical_url = canonicalize_url(url)
            self._leases.discard(canonical_url)
            if client is not None:
                try:
                    await client.delete(self._key(f"lease:{canonical_url}"))
                except Exception as exc:
                    logger.warning("Crawl-frontier completion failed ({}).", exc)

    async def defer(self, urls: list[str], priority: int = 300) -> None:
        await self.complete(urls)
        for url in urls:
            await self.enqueue(url, priority)

    async def status(self) -> dict[str, object]:
        client = await self._client()
        pending = len(self._memory)
        if client is not None:
            try:
                pending = await client.zcard(self._key("frontier"))
            except Exception:
                pass
        return {"backend": "redis" if client is not None else "memory", "pending": pending}


crawl_frontier = CrawlFrontier()
