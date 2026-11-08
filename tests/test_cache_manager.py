from __future__ import annotations

import pytest

from app.cache.manager import CacheManager
from app.config.settings import settings


@pytest.mark.asyncio
async def test_cache_manager_does_not_reuse_frontier_redis_when_cache_url_is_missing(monkeypatch):
    calls = {}

    class FakeRedis:
        async def ping(self):
            return True

    def fake_redis(**kwargs):
        calls.update(kwargs)
        return FakeRedis()

    monkeypatch.setattr(settings, "cache_redis_url", None)
    monkeypatch.setattr(settings, "crawl_redis_url", "rediss://frontier-only")
    monkeypatch.setattr("app.cache.manager.aioredis.Redis", fake_redis)

    cache = CacheManager()
    client = await cache._get_redis()

    assert client is not None
    assert calls["host"] == settings.redis_host
    assert calls["port"] == settings.redis_port
    assert "frontier-only" not in str(calls)
