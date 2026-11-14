from __future__ import annotations

import argparse
import asyncio
import json
import logging
import sys

from pict_mcp.config import Settings
from pict_mcp.crawler import Crawler
from pict_mcp.discovery import discover, discover_company
from pict_mcp.ingest import crawl
from pict_mcp.parser import Parser
from pict_mcp.seen import create_seen_store
from pict_mcp.store import Store

logging.basicConfig(level=logging.INFO, stream=sys.stderr, format="%(levelname)s %(message)s")


async def _crawl(settings: Settings, max_pages: int, company: str | None = None) -> dict:
    store = Store(settings.db_path)
    try:
        seen = create_seen_store(store, settings.redis_url)
        async with Crawler(settings) as crawler:
            if company:
                found = await discover_company(crawler, settings.pict_base_url, company)
                if not found["urls"]:
                    return {
                        "error": found.get("error") or f"No experience URLs found for {company!r}.",
                        "known_companies": found["known_companies"],
                        "discovery_errors": found["errors"],
                    }
                report = await crawl(
                    store, crawler, Parser(), found["urls"], max_pages=max_pages,
                    company=found["company"], settings=settings, seen_store=seen,
                )
                report["company_coverage"] = {
                    "company": found["company"], "expected": found["expected"],
                    "found": len(found["urls"]),
                    "gap": max(0, found["expected"] - len(found["urls"])),
                }
                report["discovery_errors"] = found["errors"]
                return report

            found = await discover(crawler, settings.pict_base_url)
            report = await crawl(
                store, crawler, Parser(), found.urls, max_pages=max_pages,
                settings=settings, seen_store=seen,
            )
            report["company_coverage"] = {
                key: {
                    "company": found.company_names[key],
                    "expected": expected,
                    "found": len(found.company_urls.get(key, [])),
                    "gap": max(0, expected - len(found.company_urls.get(key, []))),
                }
                for key, expected in found.expected_by_company.items()
            }
            report["company_pages_total"] = found.company_pages_total
            report["company_pages_processed"] = len(found.company_names)
            report["discovery_truncated"] = found.company_pages_truncated
            report["discovery_errors"] = found.errors
            if found.company_pages_truncated:
                report["complete"] = False
            return report
    finally:
        store.close()


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="pict-mcp", description="Crawl and inspect PICT interview experiences."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    all_pages = commands.add_parser("crawl", help="Discover and crawl PICT experience pages.")
    all_pages.add_argument("--max", dest="max_pages", type=int, default=100)
    company = commands.add_parser("crawl-company", help="Refresh one company's experiences.")
    company.add_argument("company")
    company.add_argument("--max", dest="max_pages", type=int, default=100)
    commands.add_parser("stats", help="Show local SQLite crawl and extraction counts.")
    args = parser.parse_args()
    settings = Settings.from_env()
    if args.command == "stats":
        store = Store(settings.db_path)
        try:
            result = store.summary()
        finally:
            store.close()
    else:
        result = asyncio.run(
            _crawl(settings, args.max_pages, getattr(args, "company", None))
        )
    print(json.dumps(result, indent=2, ensure_ascii=False))
    raise SystemExit(1 if result.get("error") else 0)


if __name__ == "__main__":
    main()
