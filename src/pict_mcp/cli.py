from __future__ import annotations

import argparse
import asyncio
import json

from .config import settings
from .crawler import Crawler
from .discovery import discover, discover_company
from .ingest import crawl
from .parser import InterviewParser
from .store import create_store
from .seen import make_seen_store


def _crawler():
    return Crawler(
        settings.pict_base_url, settings.crawl_user_agent, settings.crawl_concurrency,
        settings.crawl_min_delay_seconds, settings.crawl_timeout_ms,
    )


async def run_crawl(max_pages: int, company: str | None = None) -> dict:
    with create_store(settings.db_path, settings.database_url) as store:
        async with _crawler() as crawler:
            found = await (
                discover_company(crawler, settings.pict_base_url, company)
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
            return result


def main():
    parser = argparse.ArgumentParser(prog="pict-mcp")
    commands = parser.add_subparsers(dest="command", required=True)
    full = commands.add_parser("crawl", help="Discover and crawl PICT interview pages.")
    full.add_argument("--max", type=int, default=100)
    by_company = commands.add_parser("crawl-company", help="Crawl one company's pages.")
    by_company.add_argument("company")
    commands.add_parser("stats", help="Show local crawl statistics.")
    args = parser.parse_args()
    if args.command == "stats":
        with create_store(settings.db_path, settings.database_url) as store:
            result = store.data_status()
    elif args.command == "crawl":
        result = asyncio.run(run_crawl(max(0, args.max)))
    else:
        result = asyncio.run(run_crawl(settings.agent_crawl_max_pages, args.company))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
