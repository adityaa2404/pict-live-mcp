from .store_core import StoreCore
from .store_queries import StoreQueries
from .store_utils import (
    canonicalize_url, classify_role, employment_type, make_match, slugify, utc_now,
)


class Store(StoreQueries, StoreCore):
    """Public SQLite store combining persistence and read-side queries."""
