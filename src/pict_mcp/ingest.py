from __future__ import annotations

import asyncio
import logging
from typing import Iterable

from pict_mcp.config import Settings
from pict_mcp.parser import Parser
from pict_mcp.seen import SeenStore, SqliteSeenStore
from pict_mcp.store import Store, canonicalize_url, should_crawl

logger = logging.getLogger(__name__)


async def crawl(
    store: Store,
    crawler,
    parser: Parser,
    urls: Iterable[str],
    max_pages: int = 100,
    company: str | None = None,
    settings: Settings | None = None,
    seen_store: SeenStore | None = None,
) -> dict:
    """Fetch concurrently within the crawler limit; persist each result immediately."""
    revisit = settings.revisit_hours if settings else 24
    seen = seen_store or SqliteSeenStore(store)
    unique = list(dict.fromkeys(canonicalize_url(url) for url in urls))
    for url in unique:
        store.ensure_discovered(url)

    requested_company = company is not None
    eligible = []
    for url in unique:
        state = seen.get(url) or store.get_page(url)
        if should_crawl(state, revisit_hours=revisit, requested_company=requested_company):
            eligible.append(url)
    todo = eligible[:max(0, min(max_pages, 1000))]
    counts = {"attempted": 0, "parsed": 0, "rejected": 0, "failed": 0}

    async def process(url: str) -> None:
        counts["attempted"] += 1
        try:
            html = await crawler.fetch(url)
        except Exception as exc:
            counts["failed"] += 1
            store.mark_failed(url, str(exc))
            seen.put(store.get_page(url) or {})
            logger.warning("Fetch failed for %s: %s", url, exc)
            return

        try:
            interview = parser.parse_interview_page(html, url)
        except Exception as exc:
            interview = None
            reason = f"Parser error: {exc}"
        else:
            reason = "Parser returned no interview"

        if interview is None:
            counts["rejected"] += 1
            store.mark_rejected(url, reason)
            seen.put(store.get_page(url) or {})
            logger.warning("Parser rejected %s: %s", url, reason)
            return

        store.upsert_experience(interview)
        seen.put(store.get_page(url) or {})
        counts["parsed"] += 1

    await asyncio.gather(*(process(url) for url in todo))
    report = store.summary()
    report.update({
        "company": company,
        "discovered_urls": len(unique),
        "eligible_urls": len(eligible),
        "pages_attempted": counts["attempted"],
        "records_extracted": counts["parsed"],
        "parser_rejections": counts["rejected"],
        "fetch_failures": counts["failed"],
        "pages_deferred_by_limit": max(0, len(eligible) - len(todo)),
        "complete": (
            len(eligible) <= len(todo)
            and counts["failed"] == 0
            and counts["rejected"] == 0
        ),
    })
    return report
