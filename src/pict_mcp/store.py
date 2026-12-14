from __future__ import annotations

from .store_core import StoreCore
from .store_queries import StoreQueries
from .store_utils import (
    canonicalize_url, classify_role, employment_type, make_match, slugify, utc_now,
)


class Store(StoreQueries, StoreCore):
    """Public SQLite store combining persistence and read-side queries."""


def create_store(db_path: str = "data/pict.sqlite", database_url: str | None = None):
    """Select SQLite for local development or Postgres for shared Supabase ingestion."""
    if database_url:
        from .store_postgres import PostgresStore

        return PostgresStore(database_url)
    return Store(db_path)
