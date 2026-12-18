from __future__ import annotations

import logging

from .seen import PageState, SeenStore, make_seen_store
from .store import Store, canonicalize_url
from .parser import InterviewParser

logger = logging.getLogger(__name__)


async def crawl(store: Store, crawler, parser: InterviewParser, urls: set[str] | list[str],
                max_pages: int = 100, company: str | None = None,
                revisit_hours: int = 24, seen_store: SeenStore | None = None) -> dict:
    """Fetch, parse, and persist each page immediately for resumable runs."""
    seen = seen_store or make_seen_store(store)
    clean_urls = {canonicalize_url(url) for url in urls}
    eligible = store.urls_to_crawl(clean_urls, company, len(clean_urls), revisit_hours, seen_store=seen)
    todo = eligible[:max(0, max_pages)]
    parsed = rejected = failed = 0
    for url in todo:
        try:
            page = await crawler.fetch_page(url)
        except Exception as exc:
            logger.warning("Could not fetch interview page %s: %s", url, exc)
            store.mark_failed(url, str(exc))
            current = store.get_page(url) or {}
            seen.put(PageState(**current))
            failed += 1
            continue
        interview, reason = parser.parse_with_diagnostics(page.html, url)
        if interview is None:
            detail = f"{reason} ({page.diagnostics})"
            # A successful fetch can capture the article before its content is ready.
            try:
                retry_page = await crawler.fetch_page(url, retries=0)
            except Exception as exc:
                detail = f"{detail}. Retry fetch failed: {exc}"
            else:
                interview, reason = parser.parse_with_diagnostics(retry_page.html, url)
                detail = f"{reason} ({retry_page.diagnostics})"
        if interview is None:
            logger.warning("Parser rejected interview page %s: %s", url, detail)
            store.mark_rejected(url, detail)
            current = store.get_page(url) or {}
            seen.put(PageState(**current))
            rejected += 1
            continue
        store.upsert_experience(interview)
        current = store.get_page(url) or {}
        seen.put(PageState(**current))
        parsed += 1
    return {
        "discovered": len(clean_urls), "eligible": len(eligible), "attempted": len(todo),
        "parsed": parsed, "rejected": rejected, "failed": failed,
        "truncated": len(eligible) > len(todo), "complete": len(eligible) <= len(todo),
        "pages_by_status": store.page_counts(),
        "experience_count": store.data_status()["experience_count"],
    }
