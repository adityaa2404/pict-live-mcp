"""Durable crawl frontier with atomic claims and visibility-timeout recovery."""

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
    """Priority queue whose claimed work is recovered after a lease timeout."""

    _CLAIM_LUA = """
local values = redis.call('ZPOPMIN', KEYS[1], tonumber(ARGV[1]))
local expiry = tonumber(ARGV[2])
for i = 1, #values, 2 do
  local url = values[i]
  local score = values[i + 1]
  redis.call('ZADD', KEYS[2], expiry, url)
  redis.call('SET', ARGV[3] .. url, score)
end
return values
"""
    _RECLAIM_LUA = """
local expired = redis.call('ZRANGEBYSCORE', KEYS[1], '-inf', ARGV[1], 'LIMIT', 0, tonumber(ARGV[2]))
for _, url in ipairs(expired) do
  local score = redis.call('GET', ARGV[3] .. url)
  redis.call('ZREM', KEYS[1], url)
  if score then
    redis.call('ZADD', KEYS[2], tonumber(score), url)
    redis.call('DEL', ARGV[3] .. url)
  end
end
return expired
"""
    _CLAIM_SELECTED_LUA = """
local candidates = {}
for i = 4, #ARGV do
  local url = ARGV[i]
  local score = redis.call('ZSCORE', KEYS[1], url)
  if score then table.insert(candidates, {url, tonumber(score)}) end
end
table.sort(candidates, function(a, b)
  if a[2] == b[2] then return a[1] < b[1] end
  return a[2] < b[2]
end)
local values = {}
local take = math.min(tonumber(ARGV[1]), #candidates)
for i = 1, take do
  local url = candidates[i][1]
  local score = candidates[i][2]
  if redis.call('ZREM', KEYS[1], url) == 1 then
    redis.call('ZADD', KEYS[2], tonumber(ARGV[2]), url)
    redis.call('SET', ARGV[3] .. url, score)
    table.insert(values, url)
    table.insert(values, tostring(score))
  end
end
return values
"""

    def __init__(self, redis_url: Optional[str] = None, prefix: Optional[str] = None) -> None:
        self._redis_url = redis_url if redis_url is not None else settings.crawl_redis_url
        self._prefix = (prefix if prefix is not None else settings.crawl_key_prefix).rstrip(":")
        self._redis: Optional[aioredis.Redis] = None
        self._retry_at = 0.0
        self._memory: dict[str, int] = {}
        self._leases: dict[str, tuple[int, float]] = {}

    def _key(self, suffix: str) -> str:
        return f"{self._prefix}:{suffix}"

    def _claim_prefix(self) -> str:
        return self._key("claim:")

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

    async def _reclaim_expired(self, client: aioredis.Redis) -> int:
        try:
            expired = await client.eval(
                self._RECLAIM_LUA,
                2,
                self._key("processing"),
                self._key("frontier"),
                int(time.time()),
                1000,
                self._claim_prefix(),
            )
            return len(expired or [])
        except Exception as exc:
            logger.warning("Crawl-frontier lease recovery failed ({}).", exc)
            return 0

    def _reclaim_memory(self) -> None:
        now = time.monotonic()
        for url, (priority, expiry) in list(self._leases.items()):
            if expiry <= now:
                self._memory[url] = max(priority, self._memory.get(url, 0))
                del self._leases[url]

    def _remember_claims(self, claims: list[FrontierClaim]) -> None:
        """Keep the process-local fallback mirror aligned with Redis claims."""
        expiry = time.monotonic() + max(1, settings.crawl_lease_seconds)
        for claim in claims:
            self._memory.pop(claim.url, None)
            self._leases[claim.url] = (claim.priority, expiry)

    async def enqueue(self, url: str, priority: int) -> None:
        canonical_url = canonicalize_url(url)
        priority = max(1, int(priority))
        self._memory[canonical_url] = max(priority, self._memory.get(canonical_url, 0))
        client = await self._client()
        if client is not None:
            try:
                # Lower scores are claimed first; a promotion must use LT.
                await client.zadd(self._key("frontier"), {canonical_url: -priority}, lt=True)
            except Exception as exc:
                # Async Redis clients are bound to an event loop.  Dropping a
                # stale client lets an embedding/test host reconnect on its
                # next request instead of silently losing newly queued work.
                self._redis = None
                self._retry_at = time.monotonic() + max(1, settings.redis_retry_seconds)
                logger.warning("Crawl-frontier enqueue failed ({}).", exc)

    async def claim(self, limit: int) -> list[FrontierClaim]:
        limit = max(0, limit)
        client = await self._client()
        if client is not None:
            await self._reclaim_expired(client)
            try:
                popped = await client.eval(
                    self._CLAIM_LUA,
                    2,
                    self._key("frontier"),
                    self._key("processing"),
                    limit,
                    int(time.time()) + max(1, settings.crawl_lease_seconds),
                    self._claim_prefix(),
                )
                claims = [
                    FrontierClaim(url=str(popped[index]), priority=max(1, int(-float(popped[index + 1]))))
                    for index in range(0, len(popped or []), 2)
                ]
                self._remember_claims(claims)
                return claims
            except Exception as exc:
                logger.warning("Crawl-frontier atomic claim failed ({}).", exc)
                return []

        self._reclaim_memory()
        claims: list[FrontierClaim] = []
        for url, priority in sorted(self._memory.items(), key=lambda item: (-item[1], item[0]))[:limit]:
            self._memory.pop(url, None)
            self._leases[url] = (priority, time.monotonic() + max(1, settings.crawl_lease_seconds))
            claims.append(FrontierClaim(url=url, priority=priority))
        return claims

    async def claim_urls(self, urls: list[str], limit: int) -> list[FrontierClaim]:
        """Atomically claim only URLs discovered by the current crawl run."""

        allowed = list(dict.fromkeys(canonicalize_url(url) for url in urls))
        if not allowed or limit <= 0:
            return []
        client = await self._client()
        if client is not None:
            await self._reclaim_expired(client)
            try:
                popped = await client.eval(
                    self._CLAIM_SELECTED_LUA,
                    2,
                    self._key("frontier"),
                    self._key("processing"),
                    max(0, limit),
                    int(time.time()) + max(1, settings.crawl_lease_seconds),
                    self._claim_prefix(),
                    *allowed,
                )
                claims = [
                    FrontierClaim(url=str(popped[index]), priority=max(1, int(-float(popped[index + 1]))))
                    for index in range(0, len(popped or []), 2)
                ]
                self._remember_claims(claims)
                return claims
            except Exception as exc:
                self._redis = None
                self._retry_at = time.monotonic() + max(1, settings.redis_retry_seconds)
                logger.warning("Crawl-frontier selected claim failed ({}).", exc)
                self._reclaim_memory()
                selected = sorted(
                    ((url, self._memory[url]) for url in allowed if url in self._memory),
                    key=lambda item: (-item[1], item[0]),
                )[:limit]
                claims = []
                for url, priority in selected:
                    self._memory.pop(url, None)
                    self._leases[url] = (priority, time.monotonic() + max(1, settings.crawl_lease_seconds))
                    claims.append(FrontierClaim(url=url, priority=priority))
                return claims

        self._reclaim_memory()
        selected = sorted(
            ((url, self._memory[url]) for url in allowed if url in self._memory),
            key=lambda item: (-item[1], item[0]),
        )[:limit]
        claims = []
        for url, priority in selected:
            self._memory.pop(url, None)
            self._leases[url] = (priority, time.monotonic() + max(1, settings.crawl_lease_seconds))
            claims.append(FrontierClaim(url=url, priority=priority))
        return claims

    async def complete(self, urls: list[str]) -> None:
        client = await self._client()
        for url in urls:
            canonical_url = canonicalize_url(url)
            self._leases.pop(canonical_url, None)
            self._memory.pop(canonical_url, None)
            if client is not None:
                try:
                    async with client.pipeline(transaction=True) as pipe:
                        pipe.zrem(self._key("processing"), canonical_url)
                        pipe.delete(self._claim_prefix() + canonical_url)
                        await pipe.execute()
                except Exception as exc:
                    logger.warning("Crawl-frontier completion failed ({}).", exc)

    async def defer(self, urls: list[str], priority: int = 300) -> None:
        await self.complete(urls)
        for url in urls:
            await self.enqueue(url, priority)

    async def status(self) -> dict[str, object]:
        client = await self._client()
        pending = len(self._memory)
        processing = len(self._leases)
        reclaimed = 0
        if client is not None:
            reclaimed = await self._reclaim_expired(client)
            try:
                pending = await client.zcard(self._key("frontier"))
                processing = await client.zcard(self._key("processing"))
            except Exception:
                pass
        return {
            "backend": "redis" if client is not None else "memory",
            "configured": bool(self._redis_url),
            "durability": "shared_redis" if client is not None else "process_local",
            "pending": pending,
            "processing": processing,
            "reclaimed_expired": reclaimed,
        }


crawl_frontier = CrawlFrontier()
