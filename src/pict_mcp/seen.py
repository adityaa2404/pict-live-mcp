from __future__ import annotations

import hashlib
import json
from typing import Any, Iterable, Protocol

from pict_mcp.store import Store


class SeenStore(Protocol):
    def get(self, url: str) -> dict[str, Any] | None: ...
    def put(self, state: dict[str, Any]) -> None: ...
    def all_urls(self) -> Iterable[str]: ...


class SqliteSeenStore:
    """Default seen-state adapter backed by the pages table in SQLite."""

    def __init__(self, store: Store):
        self.store = store

    def get(self, url: str) -> dict[str, Any] | None:
        return self.store.get_page(url)

    def put(self, state: dict[str, Any]) -> None:
        # Store status updates are written transactionally by Store itself.
        return None

    def all_urls(self) -> Iterable[str]:
        return self.store.all_page_urls()


class RedisSeenStore:
    """Optional Redis mirror: one hash per URL plus a set of URL hashes."""

    def __init__(self, redis_url: str, prefix: str = "pict:page"):
        try:
            from redis import Redis
        except ImportError as exc:
            raise RuntimeError("Install the optional Redis dependency: pip install -e .[redis]") from exc
        self.client = Redis.from_url(redis_url, decode_responses=True)
        self.client.ping()
        self.prefix = prefix

    def _key(self, url: str) -> str:
        digest = hashlib.sha256(url.encode("utf-8")).hexdigest()
        return f"{self.prefix}:{digest}"

    def get(self, url: str) -> dict[str, Any] | None:
        value = self.client.hget(self._key(url), "state")
        return json.loads(value) if value else None

    def put(self, state: dict[str, Any]) -> None:
        url = str(state.get("url") or "")
        if not url:
            return
        key = self._key(url)
        self.client.hset(key, mapping={"state": json.dumps(state)})
        self.client.sadd(f"{self.prefix}:urls", key)

    def all_urls(self) -> Iterable[str]:
        keys = self.client.smembers(f"{self.prefix}:urls")
        result = []
        for key in keys:
            value = self.client.hget(key, "state")
            if value:
                url = json.loads(value).get("url")
                if url:
                    result.append(url)
        return result


def create_seen_store(store: Store, redis_url: str | None = None) -> SeenStore:
    if redis_url:
        return RedisSeenStore(redis_url)
    return SqliteSeenStore(store)
