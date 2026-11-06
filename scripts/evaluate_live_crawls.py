from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.agent.local_llm import local_llm
from app.browser.navigation import NavigationEngine
from app.config.settings import settings
from app.parser.extractor import ExtractorEngine
from app.parser.site_extractor import SiteExtractor
from app.services.live_client import live_client
from app.services.placed27_client import placed27_client


# Public PICT Live pages confirmed by the live site during roadmap implementation.
PICT_SAMPLE_URLS = [
    "https://www.pict.live/single/abhirams-experience-at-aci-worldwide-intern-2027-QKzCWl",
    "https://www.pict.live/single/mohit-patils-experience-at-uptiq-sde-2027-sZHU_Q",
    "https://www.pict.live/single/humanshu-ises-experience-at-mastercard-sde-2027-bjVpqF",
]


async def evaluate_pict_samples() -> dict[str, Any]:
    results = []
    for url in PICT_SAMPLE_URLS:
        started = time.perf_counter()
        try:
            html = await NavigationEngine.fetch_page_html(url)
            elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
            interview = ExtractorEngine.parse_interview_page(html, url)
            fallback_status = "not_needed"
            if interview is None and settings.local_llm_enabled:
                page = SiteExtractor.extract(url, html, base_url=live_client.base_url)
                if await local_llm.is_available():
                    fallback = await local_llm.extract_interview_metadata(page)
                    if fallback is not None:
                        interview = fallback
                        fallback_status = "recovered"
                    else:
                        fallback_status = "no_grounded_record"
                else:
                    fallback_status = "ollama_unavailable"
            elif interview is None:
                fallback_status = "disabled"

            results.append(
                {
                    "url": url,
                    "fetch_and_parse_ms": elapsed_ms,
                    "record_extracted": interview is not None,
                    "company": interview.company if interview else None,
                    "role": interview.role if interview else None,
                    "rounds": len(interview.rounds) if interview else 0,
                    "questions": len(interview.questions) if interview else 0,
                    "fallback": fallback_status,
                }
            )
        except Exception as exc:
            results.append(
                {
                    "url": url,
                    "record_extracted": False,
                    "error": str(exc)[:500],
                }
            )
    successful = sum(1 for item in results if item.get("record_extracted"))
    return {
        "source": "pict.live",
        "sample_pages": len(PICT_SAMPLE_URLS),
        "records_extracted": successful,
        "sample_parse_rate": round(successful / len(PICT_SAMPLE_URLS), 3),
        "results": results,
    }


async def evaluate_pict_graph(max_pages: int) -> dict[str, Any]:
    started = time.perf_counter()
    records = await live_client.agentic_refresh(max_pages=max_pages)
    elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
    return {
        "source": "pict.live",
        "elapsed_ms": elapsed_ms,
        "experiences_returned": len(records),
        "crawl_report": live_client.last_crawl_report,
    }


async def evaluate_placed27(max_pages: int) -> dict[str, Any]:
    started = time.perf_counter()
    refresh = await placed27_client.refresh(force=True, max_pages=max_pages)
    inventory = await placed27_client.inventory(refresh_first=False)
    elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
    return {
        "source": settings.placed27_base_url,
        "elapsed_ms": elapsed_ms,
        "refresh": refresh,
        "inventory": inventory,
    }


async def main() -> None:
    parser = argparse.ArgumentParser(
        description="Evaluate the PICT Live and Placed-27 crawlers against their live websites."
    )
    parser.add_argument("--source", choices=("all", "pict", "placed27"), default="all")
    parser.add_argument("--pict-max-pages", type=int, default=100)
    parser.add_argument("--placed-max-pages", type=int, default=25)
    parser.add_argument("--skip-pict-samples", action="store_true")
    parser.add_argument("--output", default="")
    args = parser.parse_args()

    report: dict[str, Any] = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "local_llm_enabled": settings.local_llm_enabled,
        "ollama_model": settings.ollama_model if settings.local_llm_enabled else None,
        "results": {},
    }

    if args.source in {"all", "pict"}:
        if not args.skip_pict_samples:
            report["results"]["pict_samples"] = await evaluate_pict_samples()
        report["results"]["pict_agentic_crawl"] = await evaluate_pict_graph(
            max(1, min(args.pict_max_pages, settings.pict_agent_max_pages))
        )

    if args.source in {"all", "placed27"}:
        try:
            report["results"]["placed27"] = await evaluate_placed27(
                max(1, min(args.placed_max_pages, settings.agent_max_pages))
            )
        except Exception as exc:
            report["results"]["placed27"] = {
                "source": settings.placed27_base_url,
                "error": str(exc)[:1000],
            }

    output = Path(args.output) if args.output else (
        Path("reports") / f"live-crawl-evaluation-{datetime.now().strftime('%Y%m%d-%H%M%S')}.json"
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({"report_path": str(output), "results": report["results"]}, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
