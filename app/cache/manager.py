import json
import time
from typing import Optional, Any, Dict, Tuple
import redis.asyncio as aioredis
from app.config.settings import settings
from app.utils.logger import logger


class CacheManager:
    """
    Hybrid Cache Layer:
    Tries Redis first. If Redis is not running or fails to connect, automatically falls back
    to an async in-memory cache dictionary with TTL expiration. Zero runtime failures!
    """

    def __init__(self):
        self._redis_client: Optional[aioredis.Redis] = None
        self._memory_cache: Dict[str, Tuple[str, float]] = {}  # key -> (json_str, expire_timestamp)
        self._use_redis: bool = True

    async def _get_redis(self) -> Optional[aioredis.Redis]:
        if not self._use_redis:
            return None

        if self._redis_client is None:
            try:
                client = aioredis.Redis(
                    host=settings.redis_host,
                    port=settings.redis_port,
                    db=settings.redis_db,
                    socket_timeout=1.5,
                    decode_responses=True
                )
                await client.ping()
                self._redis_client = client
                logger.info(f"Connected to Redis cache at {settings.redis_host}:{settings.redis_port}")
            except Exception as e:
                logger.warning(f"Redis unavailable ({e}). Falling back to async in-memory cache.")
                self._use_redis = False
                self._redis_client = None

        return self._redis_client

    async def get(self, key: str) -> Optional[Any]:
        r = await self._get_redis()
        if r:
            try:
                val = await r.get(key)
                if val:
                    logger.debug(f"Cache HIT (Redis) for key: {key}")
                    return json.loads(val)
            except Exception as e:
                logger.warning(f"Redis get error ({e}), reading from memory cache fallback.")

        # In-Memory Fallback
        if key in self._memory_cache:
            val_str, expire_at = self._memory_cache[key]
            if time.time() < expire_at:
                logger.debug(f"Cache HIT (In-Memory) for key: {key}")
                return json.loads(val_str)
            else:
                del self._memory_cache[key]

        logger.debug(f"Cache MISS for key: {key}")
        return None

    async def set(self, key: str, value: Any, ttl: int = settings.cache_ttl_seconds) -> None:
        json_str = json.dumps(value, default=str)
        r = await self._get_redis()
        if r:
            try:
                await r.setex(key, ttl, json_str)
                logger.debug(f"Cache SET (Redis) for key: {key} (TTL={ttl}s)")
                return
            except Exception as e:
                logger.warning(f"Redis set error ({e}), caching in memory.")

        # In-Memory Fallback
        expire_at = time.time() + ttl
        self._memory_cache[key] = (json_str, expire_at)
        logger.debug(f"Cache SET (In-Memory) for key: {key} (TTL={ttl}s)")

    async def delete(self, key: str) -> None:
        r = await self._get_redis()
        if r:
            try:
                await r.delete(key)
            except Exception:
                pass
        self._memory_cache.pop(key, None)


cache_manager = CacheManager()
