from __future__ import annotations

from typing import Any, TypedDict


class SiteCrawlState(TypedDict, total=False):
    start_url: str
    max_pages: int
    force_refresh: bool
    frontier: list[str]
    visited: list[str]
    documents: list[dict[str, Any]]
    failures: list[dict[str, str]]
    llm_candidate_urls: list[str]
    llm_enriched_pages: list[str]
    llm_status: str
    recovered_urls: list[str]
    recovery_attempts: int
    coverage_report: dict[str, Any]
    frontier_truncated: bool
