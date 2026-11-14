from __future__ import annotations

from typing import Any, TypedDict


class PrepState(TypedDict, total=False):
    company: str
    role: str | None
    focus: str | None
    queries: list[str]
    hits: list[dict[str, Any]]
    attempts: int
    crawled: bool
    allow_crawl: bool
    verdict: str
    trace: list[str]
    brief: dict[str, Any]
