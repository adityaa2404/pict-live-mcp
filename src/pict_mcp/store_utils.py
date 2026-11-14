from __future__ import annotations

import hashlib
import re
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit, urlunsplit
from typing import Any


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def canonicalize_url(url: str) -> str:
    parts = urlsplit(url.strip())
    path = re.sub(r"/+", "/", parts.path or "/").rstrip("/")
    return urlunsplit((parts.scheme.casefold(), parts.netloc.casefold(), path, "", ""))


def slugify(value: str) -> str:
    return re.sub(r"-+", "-", re.sub(r"[^a-z0-9]+", "-", value.casefold())).strip("-")


def classify_role(role: str | None) -> str | None:
    value = (role or "").casefold()
    if any(term in value for term in ("software", "sde", "developer", "backend", "frontend", "full stack", "engineer")):
        return "sde"
    if any(term in value for term in ("data", "analyst", "machine learning", "ai")):
        return "data"
    if any(term in value for term in ("quality", "testing", "qa", "automation")):
        return "qa"
    if "product" in value:
        return "product"
    return None


def content_hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def make_match(query: str) -> str:
    """Turn arbitrary text into a safe FTS5 expression; all terms must match."""
    tokens = re.findall(r"\w+", (query or "").casefold(), flags=re.UNICODE)
    return " AND ".join(f'"{token}"' for token in tokens if token)


def should_crawl(
    page: dict[str, Any] | None,
    now: datetime | None = None,
    revisit_hours: int = 24,
    requested_company: bool = False,
) -> bool:
    if requested_company or page is None:
        return True
    status = page.get("status")
    if status == "discovered":
        return True
    if status in {"failed", "rejected"}:
        return int(page.get("fail_count") or 0) < 3
    checked = page.get("last_checked_at")
    if not checked:
        return True
    try:
        last_checked = datetime.fromisoformat(str(checked))
        if last_checked.tzinfo is None:
            last_checked = last_checked.replace(tzinfo=timezone.utc)
    except ValueError:
        return True
    return (now or utc_now()) - last_checked > timedelta(hours=revisit_hours)
