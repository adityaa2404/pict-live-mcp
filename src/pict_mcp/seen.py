from __future__ import annotations

import hashlib
import json
import os
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from typing import Iterable, Protocol

from .store import Store, canonicalize_url


@dataclass
class PageState:
    url: str
    status: str
    content_hash: str | None = None
    fail_count: int = 0
    last_error: str | None = None
    first_seen_at: str | None = None
    last_checked_at: str | None = None
    last_changed_at: str | None = None


class SeenStore(Protocol):
    def get(self, url: str) -> PageState | None: ...
    def put(self, state: PageState) -> None: ...
    def all_urls(self) -> Iterable[str]: ...


class SqliteSeenStore:
    def __init__(self, store: Store):
        self.store = store

    def get(self, url: str) -> PageState | None:
        row = self.store.get_page(url)
        return PageState(**row) if row else None

    def put(self, state: PageState) -> None:
        self.store.mark_discovered(state.url)
        self.store.conn.execute(
            """UPDATE pages SET status=?,content_hash=?,fail_count=?,last_error=?,
               last_checked_at=?,last_changed_at=? WHERE url=?""",
            (state.status, state.content_hash, state.fail_count, state.last_error,
             state.last_checked_at, state.last_changed_at, canonicalize_url(state.url)),
        )
        self.store.conn.commit()

    def all_urls(self) -> Iterable[str]:
        return [row[0] for row in self.store.conn.execute("SELECT url FROM pages")]


class PostgresSeenStore:
    """Seen-state adapter for the Postgres ingestion store."""

    def __init__(self, store):
        self.store = store

    def get(self, url: str) -> PageState | None:
        row = self.store.get_page(url)
        if not row:
            return None
        for field in ("first_seen_at", "last_checked_at", "last_changed_at"):
            value = row.get(field)
            if isinstance(value, datetime):
                row[field] = value.isoformat()
        return PageState(**row)

    def put(self, state: PageState) -> None:
        self.store.put_page_state(state)

    def all_urls(self) -> Iterable[str]:
        return self.store.all_page_urls()


class RedisSeenStore:
    """Optional Redis mirror: a hash per URL and one set of URL hashes."""

    def __init__(self, redis_url: str, prefix: str = "pict:page"):
        try:
            from redis import Redis
        except ImportError as exc:
            raise RuntimeError("Install the optional extra: pip install -e '.[redis]'.") from exc
        self.client = Redis.from_url(redis_url, decode_responses=True)
        self.prefix = prefix

    def _key(self, url: str) -> str:
        digest = hashlib.sha256(canonicalize_url(url).encode()).hexdigest()
        return f"{self.prefix}:{digest}"

    def get(self, url: str) -> PageState | None:
        raw = self.client.hget(self._key(url), "state")
        return PageState(**json.loads(raw)) if raw else None

    def put(self, state: PageState) -> None:
        key = self._key(state.url)
        self.client.hset(key, mapping={"state": json.dumps(asdict(state))})
        self.client.sadd(f"{self.prefix}:urls", key)

    def all_urls(self) -> Iterable[str]:
        values = []
        for key in self.client.smembers(f"{self.prefix}:urls"):
            raw = self.client.hget(key, "state")
            if raw:
                values.append(json.loads(raw)["url"])
        return values


def make_seen_store(store, redis_url: str | None = None) -> SeenStore:
    selected_url = redis_url if redis_url is not None else (os.getenv("REDIS_URL") or None)
    if selected_url:
        return RedisSeenStore(selected_url)
    if hasattr(store, "put_page_state"):
        return PostgresSeenStore(store)
    return SqliteSeenStore(store)


def should_crawl(page: PageState | None, now: datetime | None = None,
                 requested_company: bool = False, revisit_hours: int = 24) -> bool:
    if requested_company or page is None or page.status == "discovered":
        return True
    if page.status in {"failed", "rejected"}:
        return page.fail_count < 3
    if page.status != "parsed":
        return True
    try:
        checked = datetime.fromisoformat(page.last_checked_at or "")
        if checked.tzinfo is None:
            checked = checked.replace(tzinfo=timezone.utc)
    except ValueError:
        return True
    return checked < (now or datetime.now(timezone.utc)) - timedelta(hours=revisit_hours)
