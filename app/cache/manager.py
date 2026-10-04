from __future__ import annotations

import json
import time
from typing import Any, Dict, Optional, Tuple

import redis.asyncio as aioredis

from app.config.settings import settings
from app.utils.logger import logger


class CacheManager:
    """Redis-first TTL cache with recoverable in-memory fallback."""

    def __init__(self) -> None:
        self._redis_client: Optional[aioredis.Redis] = None
        self._memory_cache: Dict[str, Tuple[str, float]] = {}
        self._redis_retry_at = 0.0

    async def _drop_redis(self) -> None:
        client, self._redis_client = self._redis_client, None
        if client is not None:
            try:
                await client.aclose()
            except Exception:
                pass
        self._redis_retry_at = time.monotonic() + max(1, settings.redis_retry_seconds)

    async def _get_redis(self) -> Optional[aioredis.Redis]:
        if self._redis_client is not None:
            return self._redis_client

        if time.monotonic() < self._redis_retry_at:
            return None

        try:
            client = aioredis.Redis(
                host=settings.redis_host,
                port=settings.redis_port,
                db=settings.redis_db,
                socket_timeout=1.5,
                decode_responses=True,
            )
            await client.ping()
            self._redis_client = client
            self._redis_retry_at = 0.0
            logger.info(
                f"Connected to Redis cache at {settings.redis_host}:{settings.redis_port}"
            )
            return client
        except Exception as exc:
            await self._drop_redis()
            logger.warning(f"Redis unavailable ({exc}); using in-memory cache.")
            return None

    async def get(self, key: str) -> Optional[Any]:
        client = await self._get_redis()
        if client is not None:
            try:
                value = await client.get(key)
                if value is not None:
                    return json.loads(value)
            except Exception as exc:
                logger.warning(f"Redis get failed ({exc}); falling back to memory.")
                await self._drop_redis()

        cached = self._memory_cache.get(key)
        if cached is None:
            return None

        value, expires_at = cached
        if time.monotonic() >= expires_at:
            self._memory_cache.pop(key, None)
            return None

        try:
            return json.loads(value)
        except json.JSONDecodeError:
            self._memory_cache.pop(key, None)
            return None

    async def set(self, key: str, value: Any, ttl: Optional[int] = None) -> None:
        ttl_seconds = max(1, ttl if ttl is not None else settings.cache_ttl_seconds)
        encoded = json.dumps(value, default=str)

        client = await self._get_redis()
        if client is not None:
            try:
                await client.setex(key, ttl_seconds, encoded)
            except Exception as exc:
                logger.warning(f"Redis set failed ({exc}); falling back to memory.")
                await self._drop_redis()

        # Always keep a local copy so a later Redis outage does not force a fresh crawl.
        self._memory_cache[key] = (
            encoded,
            time.monotonic() + ttl_seconds,
        )

    async def delete(self, key: str) -> None:
        client = await self._get_redis()
        if client is not None:
            try:
                await client.delete(key)
            except Exception:
                await self._drop_redis()
        self._memory_cache.pop(key, None)


cache_manager = CacheManager()
