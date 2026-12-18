from __future__ import annotations

import asyncio
import logging
import time
from contextlib import aclosing

from .crawler import FetchError
from .models import Interview
from .parser_css import parse_css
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
    first_pass_parsed = retry_count = recovered = 0
    started = time.monotonic()
    rejection_reasons = {}
    comparison = {"pages": 0, "both_parsed": 0, "matches": 0, "css_only": 0, "parser_only": 0,
                  "both_rejected": 0, "errors": 0, "field_mismatches": {}}

    def parse(url, page):
        interview, reason = parser.parse_with_diagnostics(page.html, url)
        if interview is None:
            reason = reason or "Unknown parser rejection"
            rejection_reasons[reason] = rejection_reasons.get(reason, 0) + 1
        comparison["pages"] += 1
        try:
            candidate = parse_css(page.html, url)
            if candidate is None and interview is None:
                comparison["both_rejected"] += 1
            elif candidate is None:
                comparison["parser_only"] += 1
            elif interview is None:
                comparison["css_only"] += 1
            else:
                comparison["both_parsed"] += 1
                fields = [name for name in Interview.model_fields if getattr(candidate, name) != getattr(interview, name)]
                comparison["matches"] += int(not fields)
                for name in fields:
                    mismatches = comparison["field_mismatches"]
                    mismatches[name] = mismatches.get(name, 0) + 1
        except Exception as exc:
            comparison["errors"] += 1
            logger.warning("CSS interview comparison failed: %s", type(exc).__name__)
        return interview, f"{reason} ({page.diagnostics})"

    def persist(url, interview, detail, *, fetch_failed=False):
        nonlocal parsed, rejected, failed
        if fetch_failed:
            logger.warning("Could not fetch interview page %s: %s", url, detail)
            store.mark_failed(url, detail)
            failed += 1
        elif interview is None:
            logger.warning("Parser rejected interview page %s: %s", url, detail)
            store.mark_rejected(url, detail)
            rejected += 1
        else:
            store.upsert_experience(interview)
            parsed += 1
        current = store.get_page(url) or {}
        seen.put(PageState(**current))

    for offset in range(0, len(todo), 32):
        batch = todo[offset:offset + 32]
        pending = []
        completed = set()
        async with aclosing(crawler.fetch_pages(batch)) as pages:
            async for url, page in pages:
                if url not in batch or url in completed:
                    raise RuntimeError("Unexpected URL in crawler results")
                completed.add(url)
                if isinstance(page, FetchError):
                    if page.retryable:
                        pending.append((url, page))
                    else:
                        persist(url, None, str(page), fetch_failed=True)
                    continue
                interview, detail = parse(url, page)
                if interview is None:
                    pending.append((url, detail))
                else:
                    persist(url, interview, detail)
                    first_pass_parsed += 1
        if completed != set(batch):
            raise RuntimeError("Crawler stream ended before returning every requested page")

        # Retry only after the dispatcher has released its browser sessions.
        for url, initial in pending:
            if isinstance(initial, FetchError):
                await asyncio.sleep(0.5)
                try:
                    page = await crawler.fetch_page(url, retries=1, retry_offset=1)
                except FetchError as exc:
                    retry_count += exc.attempts
                    persist(url, None, str(exc), fetch_failed=True)
                    continue
                retry_count += page.attempts
                interview, detail = parse(url, page)
                if interview is not None:
                    persist(url, interview, detail)
                    recovered += 1
                    continue
            else:
                detail = initial
            # A successful fetch can capture the article before its content is ready.
            retry_count += 1
            try:
                retry_page = await crawler.fetch_page(url, retries=0)
            except FetchError as exc:
                detail = f"{detail}. Retry fetch failed: {exc}"
                interview = None
            else:
                interview, detail = parse(url, retry_page)
            persist(url, interview, detail)
            recovered += int(interview is not None)
    return {
        "discovered": len(clean_urls), "eligible": len(eligible), "attempted": len(todo),
        "parsed": parsed, "rejected": rejected, "failed": failed,
        "truncated": len(eligible) > len(todo), "complete": len(eligible) <= len(todo),
        "pages_by_status": store.page_counts(),
        "experience_count": store.data_status()["experience_count"],
        "duration_seconds": round(time.monotonic() - started, 3),
        "first_pass_parsed": first_pass_parsed, "retry_count": retry_count,
        "recovered_on_retry": recovered, "interview_css_comparison": comparison,
        "parser_rejection_reasons": rejection_reasons,
    }
