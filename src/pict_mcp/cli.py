from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time

from .config import settings
from .crawler import Crawler
from .discovery import discover, discover_company
from .ingest import crawl
from .parser import InterviewParser
from .store import create_store
from .seen import make_seen_store
from .ingest_export import import_jsonl


def _crawler():
    return Crawler(
        settings.pict_base_url, settings.crawl_user_agent, settings.crawl_concurrency,
        settings.crawl_min_delay_seconds, settings.crawl_timeout_ms,
    )


async def run_crawl(
    max_pages: int,
    company: str | None = None,
    *,
    require_authorization: bool = True,
    require_unique_match: bool = False,
) -> dict:
    """Run the existing crawler.

    Manual CLI ingestion remains opt-in by default. The approved, bounded
    company-scoped MCP refresh can explicitly skip that separate CLI opt-in.
    """
    if require_authorization and os.getenv("PICT_CRAWL_AUTHORIZED", "").casefold() != "true":
        raise RuntimeError("Manual CLI crawling requires PICT_CRAWL_AUTHORIZED=true after source-owner approval.")
    started = time.monotonic()
    with create_store(settings.db_path, settings.database_url) as store:
        run_id = store.start_crawl_run("manual") if hasattr(store, "start_crawl_run") else None
        try:
            async with _crawler() as crawler:
                found = await (
                    discover_company(crawler, settings.pict_base_url, company, require_unique_match=require_unique_match)
                    if company else discover(crawler, settings.pict_base_url)
                )
                result = await crawl(
                    store, crawler, InterviewParser(), found.urls, max_pages=max_pages,
                    company=company, revisit_hours=settings.revisit_hours,
                    seen_store=make_seen_store(store, settings.redis_url),
                )
                result["expected_by_company"] = found.expected_by_company
                result["discovered_by_company"] = {
                    name: len(urls) for name, urls in found.urls_by_company.items()
                }
                result["coverage"] = {
                    name: {"expected": expected, "found": len(found.urls_by_company.get(name, set()))}
                    for name, expected in found.expected_by_company.items()
                }
                result["css_comparison"] = found.css_comparison
            result["total_duration_seconds"] = round(time.monotonic() - started, 3)
            if run_id is not None:
                store.finish_crawl_run(run_id, result=result)
            return result
        except Exception as exc:
            if run_id is not None:
                store.finish_crawl_run(run_id, error=str(exc))
            raise


def main():
    parser = argparse.ArgumentParser(prog="pict-mcp")
    commands = parser.add_subparsers(dest="command", required=True)
    full = commands.add_parser("crawl", help="Discover and crawl PICT interview pages.")
    full.add_argument("--max", type=int, default=100)
    by_company = commands.add_parser("crawl-company", help="Crawl one company's pages.")
    by_company.add_argument("company")
    by_company.add_argument("--require-unique-match", action="store_true", help="Skip ambiguous company directory matches.")
    commands.add_parser("stats", help="Show local crawl statistics.")
    export = commands.add_parser("import-jsonl", help="Import an owner-provided JSONL export.")
    export.add_argument("path", help="Path to one Interview JSON object per line.")
    args = parser.parse_args()
    if args.command == "import-jsonl":
        with create_store(settings.db_path, settings.database_url) as store:
            run_id = store.start_crawl_run("manual") if hasattr(store, "start_crawl_run") else None
            try:
                result = import_jsonl(store, args.path)
                if run_id is not None:
                    store.finish_crawl_run(run_id, result=result)
            except Exception as exc:
                if run_id is not None:
                    store.finish_crawl_run(run_id, error=str(exc))
                raise
    elif args.command == "stats":
        with create_store(settings.db_path, settings.database_url) as store:
            result = store.data_status()
    elif args.command == "crawl":
        result = asyncio.run(run_crawl(max(0, args.max)))
    else:
        result = asyncio.run(run_crawl(
            settings.agent_crawl_max_pages, args.company, require_unique_match=args.require_unique_match,
        ))
    print(json.dumps(result, indent=2))
    if result.get("failed", 0) or result.get("truncated", False):
        sys.exit(2)


if __name__ == "__main__":
    main()
