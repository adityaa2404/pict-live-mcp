from __future__ import annotations

import asyncio
import time
from typing import Any, TypedDict
from urllib.parse import urlparse

from langgraph.graph import END, START, StateGraph
from langgraph.types import RetryPolicy

from app.agent.local_llm import local_llm
from app.config.settings import settings
from app.parser.extractor import ExtractorEngine
from app.parser.site_extractor import SiteExtractor


class PICTLiveCrawlState(TypedDict, total=False):
    max_pages: int
    urls: list[str]
    cursor: int
    records: list[dict[str, Any]]
    fetch_failed_urls: list[str]
    fetch_failures: list[dict[str, str]]
    parse_failure_details: list[dict[str, str]]
    fetch_recovery_attempts: int
    parse_rejected_urls: list[str]
    fallback_attempted_urls: list[str]
    fallback_succeeded_urls: list[str]
    fallback_failed_urls: list[str]
    fallback_failure_details: list[dict[str, str]]
    company_coverage: list[dict[str, Any]]
    coverage_retry_count: int
    discovery_truncated: bool
    coverage_report: dict[str, Any]
    page_latencies_ms: list[float]
    discovery_report: dict[str, Any]
    frontier_claimed_urls: list[str]
    priority_company: str | None


def _same_host(url: str, base_url: str) -> bool:
    target, base = urlparse(url), urlparse(base_url)
    return (
        target.scheme in {"http", "https"}
        and target.netloc.casefold() == base.netloc.casefold()
    )


async def discover(state: PICTLiveCrawlState) -> dict[str, Any]:
    from app.crawl_frontier import crawl_frontier
    from app.services.live_client import live_client
    from app.source_index import source_index

    urls = await live_client.discover_urls(force_refresh=True)
    max_pages = max(1, min(int(state.get("max_pages", 1000)), settings.pict_agent_max_pages))
    allowed = []
    seen = set()
    for url in urls:
        if not _same_host(url, live_client.base_url) or url in seen:
            continue
        seen.add(url)
        allowed.append(url)

    requested_company = state.get("priority_company")
    scheduled = []
    for url in allowed:
        revisit, _reason = await source_index.should_revisit(url, requested_company=requested_company)
        if not revisit:
            continue
        scheduled.append(url)
        await crawl_frontier.enqueue(
            url,
            await source_index.crawl_priority(url, requested_company=requested_company),
        )
    claims = await crawl_frontier.claim_urls(scheduled, max_pages)
    selected_urls = [claim.url for claim in claims]

    return {
        "urls": selected_urls,
        "cursor": 0,
        "records": [],
        "fetch_failed_urls": [],
        "fetch_failures": [],
        "parse_failure_details": [],
        "fetch_recovery_attempts": 0,
        "parse_rejected_urls": [],
        "fallback_attempted_urls": [],
        "fallback_succeeded_urls": [],
        "fallback_failed_urls": [],
        "fallback_failure_details": [],
        "company_coverage": live_client.last_discovery_report.get("company_coverage", []),
        "coverage_retry_count": 0,
        "discovery_truncated": len(scheduled) > len(selected_urls),
        "discovery_report": live_client.last_discovery_report,
        "page_latencies_ms": [],
        "max_pages": max_pages,
        "frontier_claimed_urls": selected_urls,
        "priority_company": requested_company,
    }


async def crawl_batch(state: PICTLiveCrawlState) -> dict[str, Any]:
    from app.services.live_client import live_client

    urls = state.get("urls", [])
    cursor = state.get("cursor", 0)
    batch_size = max(1, min(settings.crawl_batch_size, 50))
    batch = urls[cursor : cursor + batch_size]
    semaphore = asyncio.Semaphore(max(1, min(settings.crawl_concurrency, 3)))

    records = list(state.get("records", []))
    fetch_failed_urls = list(state.get("fetch_failed_urls", []))
    fetch_failures = list(state.get("fetch_failures", []))
    parse_rejected = list(state.get("parse_rejected_urls", []))
    latencies = list(state.get("page_latencies_ms", []))

    async def load(
        url: str,
    ) -> tuple[str, dict[str, Any] | None, dict[str, str] | None, dict[str, str] | None, float]:
        async with semaphore:
            started = time.perf_counter()
            html = None
            last_error = None
            for attempt in range(1, 3):
                try:
                    html = await live_client._fetch(url)
                    last_error = None
                    break
                except Exception as exc:
                    last_error = exc
                    if attempt < 2:
                        await asyncio.sleep(0.25 * attempt)
            elapsed = (time.perf_counter() - started) * 1000
            if last_error is not None or not html:
                return (
                    url,
                    None,
                    {"url": url, "error": str(last_error or "Fetch returned empty HTML")[:500]},
                    None,
                    elapsed,
                )

            try:
                interview = ExtractorEngine.parse_interview_page(html, url)
            except Exception as exc:
                return (
                    url,
                    None,
                    None,
                    {"url": url, "error": str(exc)[:500]},
                    elapsed,
                )

            if interview is None:
                return url, None, None, None, elapsed
            return url, interview.model_dump(), None, None, elapsed

    results = await asyncio.gather(*(load(url) for url in batch))
    record_map = {item["source_url"]: item for item in records}

    parse_failure_details = list(state.get("parse_failure_details", []))
    for url, record, fetch_failure, parse_failure, elapsed in results:
        latencies.append(round(elapsed, 2))
        if fetch_failure is not None:
            fetch_failed_urls.append(url)
            fetch_failures.append(fetch_failure)
        elif record is None:
            parse_rejected.append(url)
            if parse_failure is not None:
                parse_failure_details.append(parse_failure)
        else:
            record_map[record["source_url"]] = record

    return {
        "cursor": cursor + len(batch),
        "records": list(record_map.values()),
        "fetch_failed_urls": list(dict.fromkeys(fetch_failed_urls)),
        "fetch_failures": fetch_failures,
        "parse_rejected_urls": list(dict.fromkeys(parse_rejected)),
        "parse_failure_details": parse_failure_details,
        "page_latencies_ms": latencies,
    }


def route_after_crawl_batch(state: PICTLiveCrawlState) -> str:
    if state.get("cursor", 0) < len(state.get("urls", [])):
        return "crawl"
    return "fallback"


async def recover_fetch_failures(state: PICTLiveCrawlState) -> dict[str, Any]:
    """Retry transient PICT fetch failures once before declaring the crawl partial."""
    from app.services.live_client import live_client

    if state.get("fetch_recovery_attempts", 0) >= 1:
        return {}

    failed_urls = list(state.get("fetch_failed_urls", []))
    if not failed_urls:
        return {"fetch_recovery_attempts": 1}

    semaphore = asyncio.Semaphore(max(1, min(settings.crawl_concurrency, 2)))
    records = {item["source_url"]: item for item in state.get("records", [])}
    parse_rejected = list(state.get("parse_rejected_urls", []))
    parse_failure_details = list(state.get("parse_failure_details", []))
    remaining_failures = []
    failure_details = []

    async def retry(url: str):
        async with semaphore:
            try:
                html = await live_client._fetch(url)
                return url, html, None
            except Exception as exc:
                return url, None, str(exc)[:500]

    results = await asyncio.gather(*(retry(url) for url in failed_urls))
    for url, html, error in results:
        if error is not None or html is None:
            remaining_failures.append(url)
            failure_details.append({"url": url, "error": error or "No HTML returned"})
            continue
        try:
            item = ExtractorEngine.parse_interview_page(html, url)
        except Exception as exc:
            item = None
            parse_failure_details.append({"url": url, "error": str(exc)[:500]})
        if item is None:
            parse_rejected.append(url)
        else:
            records[item.source_url] = item.model_dump()

    return {
        "records": list(records.values()),
        "fetch_failed_urls": remaining_failures,
        "fetch_failures": failure_details,
        "fetch_recovery_attempts": 1,
        "parse_rejected_urls": list(dict.fromkeys(parse_rejected)),
        "parse_failure_details": parse_failure_details,
    }


async def llm_fallback(state: PICTLiveCrawlState) -> dict[str, Any]:
    from app.services.live_client import live_client

    pending = [
        url for url in state.get("parse_rejected_urls", [])
        if url not in set(state.get("fallback_attempted_urls", []))
    ]
    budget = max(0, min(settings.llm_fallback_max_pages, 50))
    targets = pending[:budget]
    attempted = list(state.get("fallback_attempted_urls", []))
    succeeded = list(state.get("fallback_succeeded_urls", []))
    failed = list(state.get("fallback_failed_urls", []))
    failure_details = list(state.get("fallback_failure_details", []))
    records = {item["source_url"]: item for item in state.get("records", [])}

    if not settings.local_llm_enabled or not targets:
        return {
            "fallback_attempted_urls": attempted,
            "fallback_succeeded_urls": succeeded,
            "fallback_failed_urls": failed,
        }
    if not await local_llm.is_available():
        return {
            "fallback_attempted_urls": attempted,
            "fallback_succeeded_urls": succeeded,
            "fallback_failed_urls": failed,
        }

    for url in targets:
        attempted.append(url)
        try:
            html = await live_client._fetch(url)
            page = SiteExtractor.extract(url, html, base_url=live_client.base_url)
            item = await local_llm.extract_interview_metadata(page)
            if item is None:
                failed.append(url)
                failure_details.append({"url": url, "error": "Fallback returned no grounded interview metadata"})
                continue
            records[item.source_url] = item.model_dump()
            succeeded.append(url)
        except Exception as exc:
            failed.append(url)
            failure_details.append({"url": url, "error": str(exc)[:500]})

    return {
        "records": list(records.values()),
        "fallback_attempted_urls": attempted,
        "fallback_succeeded_urls": succeeded,
        "fallback_failed_urls": list(dict.fromkeys(failed)),
        "fallback_failure_details": failure_details,
    }


async def check_coverage(state: PICTLiveCrawlState) -> dict[str, Any]:
    from app.source_index import source_index

    records = state.get("records", [])
    record_sources = {
        str(record.get("source_url", "")).rstrip("/")
        for record in records
        if record.get("source_url")
    }
    record_companies: dict[str, int] = {}
    for record in records:
        company = (record.get("company") or "").casefold().strip()
        if company:
            record_companies[company] = record_companies.get(company, 0) + 1

    company_rows = []
    all_discovered_urls: set[str] = set()
    all_parsed_company_urls: set[str] = set()
    for entry in state.get("company_coverage", []):
        company = (entry.get("company") or "").casefold().strip()
        matching_count = record_companies.get(company, 0)
        expected = int(entry.get("expected_interviews", 0))
        discovered_urls = {
            str(url).rstrip("/")
            for url in entry.get("discovered_urls", [])
            if url
        }
        all_discovered_urls.update(discovered_urls)
        # A bounded refresh processes only a frontier slice.  Previously
        # parsed, still-fresh sources are coverage too; otherwise each small
        # run incorrectly reports the rest of the persistent index as gaps.
        indexed_urls = set()
        for url in discovered_urls - record_sources:
            registry = await source_index.get_registry(url)
            if registry and registry.extraction_status in {"parsed", "recovered"}:
                indexed_urls.add(url)
        parsed_urls = (discovered_urls & record_sources) | indexed_urls
        all_parsed_company_urls.update(parsed_urls)

        discovered = len(discovered_urls) if discovered_urls else int(
            entry.get("discovered_count", 0)
        )
        parsed = len(parsed_urls) if discovered_urls else min(matching_count, discovered)
        unparsed = max(0, discovered - parsed)
        missing_parse_urls = sorted(discovered_urls - parsed_urls)
        missing_discovery = max(0, expected - discovered)

        company_rows.append(
            {
                "company": entry.get("company"),
                "company_url": entry.get("url"),
                "expected_interviews": expected,
                "discovered_interviews": discovered,
                "parsed_records_exact_name": matching_count,
                "parsed_discovered_interviews": parsed,
                "unparsed_discovered_interviews": unparsed,
                "missing_parse_urls": missing_parse_urls,
                "missing_discovery_links": missing_discovery,
                "discovery_coverage_ratio": (
                    round(min(1.0, discovered / expected), 3) if expected else 1.0
                ),
                "parse_coverage_ratio": (
                    round(parsed / discovered, 3) if discovered else 1.0
                ),
                "coverage_attempts": int(entry.get("coverage_attempts", 0)),
            }
        )

    urls_count = len(state.get("urls", []))
    records_count = len(records)
    fetch_failures = len(state.get("fetch_failed_urls", []))
    unresolved_parse = [
        url for url in state.get("parse_rejected_urls", [])
        if url not in set(state.get("fallback_succeeded_urls", []))
    ]
    discovery_gaps = [
        row for row in company_rows if row["missing_discovery_links"] > 0
    ]
    parse_gaps = [
        row for row in company_rows if row["unparsed_discovered_interviews"] > 0
    ]
    gaps = [
        row for row in company_rows
        if row["missing_discovery_links"] > 0
        or row["unparsed_discovered_interviews"] > 0
    ]
    report = {
        "urls_discovered": urls_count,
        "pages_attempted": state.get("cursor", 0),
        "records_parsed_or_recovered": records_count,
        "parse_yield": round(records_count / urls_count, 4) if urls_count else 0.0,
        "fetch_failures": fetch_failures,
        "parse_failures": len(unresolved_parse),
        "parse_failure_details": state.get("parse_failure_details", []),
        "unresolved_parse_rejections": len(unresolved_parse),
        "llm_fallback_attempted": len(state.get("fallback_attempted_urls", [])),
        "llm_fallback_succeeded": len(state.get("fallback_succeeded_urls", [])),
        "llm_fallback_failed": len(state.get("fallback_failed_urls", [])),
        "llm_fallback_failure_details": state.get("fallback_failure_details", []),
        "company_cards_checked": len(company_rows),
        "company_discovery_gaps": discovery_gaps,
        "company_parse_gaps": parse_gaps,
        "company_coverage_gaps": gaps,
        "company_urls_discovered": len(all_discovered_urls),
        "company_urls_parsed": len(all_parsed_company_urls),
        "company_url_parse_yield": (
            round(len(all_parsed_company_urls) / len(all_discovered_urls), 4)
            if all_discovered_urls else None
        ),
        "discovery_truncated": bool(state.get("discovery_truncated", False)),
        "coverage_retry_count": state.get("coverage_retry_count", 0),
        "mean_page_latency_ms": (
            round(
                sum(state.get("page_latencies_ms", []))
                / len(state.get("page_latencies_ms", [])),
                2,
            )
            if state.get("page_latencies_ms") else None
        ),
    }
    report["complete"] = (
        fetch_failures == 0
        and not unresolved_parse
        and not gaps
        and not report["discovery_truncated"]
    )
    return {"coverage_report": report}

def route_after_coverage(state: PICTLiveCrawlState) -> str:
    report = state.get("coverage_report", {})
    # Re-crawl company directory pages only for missing links. Re-discovering a
    # company page cannot fix an already-discovered URL that failed extraction.
    discovery_gaps = report.get(
        "company_discovery_gaps",
        report.get("company_coverage_gaps", []),
    )
    if (
        state.get("fetch_failed_urls")
        and state.get("fetch_recovery_attempts", 0) < 1
    ):
        return "recover_fetch"
    if (
        discovery_gaps
        and state.get("coverage_retry_count", 0) < settings.coverage_retry_limit
    ):
        return "rediscover"
    return "finish"


async def rediscover_gaps(state: PICTLiveCrawlState) -> dict[str, Any]:
    from app.services.live_client import live_client

    gaps = state.get("coverage_report", {}).get("company_coverage_gaps", [])
    if not gaps:
        return {"coverage_retry_count": state.get("coverage_retry_count", 0) + 1}

    urls = list(state.get("urls", []))
    seen = set(urls)
    coverage = [dict(item) for item in state.get("company_coverage", [])]
    by_url = {item.get("url"): item for item in coverage}

    for gap in gaps:
        company_url = gap.get("company_url")
        if not company_url:
            continue
        try:
            html = await live_client._fetch(company_url)
            found = ExtractorEngine.discover_experience_urls(html, live_client.base_url)
            entry = by_url.get(company_url)
            if entry is not None:
                entry["discovered_urls"] = sorted(
                    set(entry.get("discovered_urls", [])) | set(found)
                )
                entry["discovered_count"] = len(entry["discovered_urls"])
                entry["coverage_gap"] = max(
                    0,
                    entry["expected_interviews"] - entry["discovered_count"],
                )
                entry["coverage_attempts"] = int(entry.get("coverage_attempts", 0)) + 1
            for url in found:
                if url not in seen and _same_host(url, live_client.base_url):
                    seen.add(url)
                    urls.append(url)
        except Exception:
            continue

    max_pages = state.get("max_pages", settings.pict_agent_max_pages)
    urls = urls[:max_pages]
    return {
        "urls": urls,
        "cursor": min(state.get("cursor", 0), len(urls)),
        "company_coverage": coverage,
        "coverage_retry_count": state.get("coverage_retry_count", 0) + 1,
        "discovery_truncated": state.get("discovery_truncated", False) or len(seen) > max_pages,
    }


def route_after_rediscover(state: PICTLiveCrawlState) -> str:
    return "crawl" if state.get("cursor", 0) < len(state.get("urls", [])) else "fallback"


def build_pict_live_graph(checkpointer=None):
    graph = StateGraph(PICTLiveCrawlState)
    retry = RetryPolicy(
        max_attempts=2,
        initial_interval=0.4,
        backoff_factor=2.0,
        max_interval=2.0,
        jitter=False,
    )
    graph.add_node("discover", discover, retry_policy=retry)
    graph.add_node("crawl", crawl_batch)
    graph.add_node("recover_fetch", recover_fetch_failures, retry_policy=retry)
    graph.add_node("llm_fallback", llm_fallback)
    graph.add_node("coverage", check_coverage)
    graph.add_node("rediscover", rediscover_gaps)

    graph.add_edge(START, "discover")
    graph.add_edge("discover", "crawl")
    graph.add_conditional_edges(
        "crawl",
        route_after_crawl_batch,
        {"crawl": "crawl", "fallback": "llm_fallback"},
    )
    graph.add_edge("llm_fallback", "coverage")
    graph.add_conditional_edges(
        "coverage",
        route_after_coverage,
        {
            "recover_fetch": "recover_fetch",
            "rediscover": "rediscover",
            "finish": END,
        },
    )
    graph.add_edge("recover_fetch", "llm_fallback")
    graph.add_conditional_edges(
        "rediscover",
        route_after_rediscover,
        {"crawl": "crawl", "fallback": "llm_fallback"},
    )
    return graph.compile(checkpointer=checkpointer)
