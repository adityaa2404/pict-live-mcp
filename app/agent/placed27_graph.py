from __future__ import annotations

import asyncio
import re
from typing import Any
from urllib.parse import parse_qsl, urlencode, urljoin, urlparse
from xml.etree import ElementTree

from langgraph.graph import END, START, StateGraph
from langgraph.types import RetryPolicy

from app.agent.local_llm import local_llm
from app.agent.state import SiteCrawlState
from app.browser.crawl4ai_runtime import crawl4ai_runtime
from app.config.settings import settings
from app.parser.site_extractor import CrawledPage, SiteExtractor


def _normalise_url(url: str) -> str:
    parsed = urlparse(url)
    tracking = {"fbclid", "gclid", "dclid", "msclkid", "mc_cid", "mc_eid"}
    query = urlencode(
        sorted(
            (key, value)
            for key, value in parse_qsl(parsed.query, keep_blank_values=True)
            if not key.casefold().startswith("utm_") and key.casefold() not in tracking
        )
    )
    return parsed._replace(fragment="", query=query).geturl().rstrip("/")


def _same_host(url: str, base_url: str) -> bool:
    target, base = urlparse(url), urlparse(base_url)
    return (
        target.scheme in {"http", "https"}
        and target.netloc.casefold() == base.netloc.casefold()
    )


def _is_html_candidate(url: str, base_url: str) -> bool:
    parsed = urlparse(url)
    if not _same_host(url, base_url):
        return False
    if parsed.path.lower().endswith(SiteExtractor.NON_HTML_SUFFIXES):
        return False
    if parsed.path.lower().endswith((".pdf", ".xml", ".json")):
        return False
    return True


async def _crawl_page(url: str, base_url: str, force_refresh: bool) -> CrawledPage:
    path = urlparse(url).path.rstrip("/").lower()
    wait_for = "css:body" if path in {"", "/"} else None
    html, markdown = await crawl4ai_runtime.fetch_page(
        url,
        wait_for=wait_for,
        bypass_cache=force_refresh,
    )
    return SiteExtractor.extract(url, html, markdown=markdown, base_url=base_url)


async def discover(state: SiteCrawlState) -> dict[str, Any]:
    start_url = state["start_url"].rstrip("/")
    max_pages = max(1, min(int(state.get("max_pages", 25)), 100))
    force_refresh = bool(state.get("force_refresh", False))
    root = await _crawl_page(start_url, start_url, force_refresh)

    candidates = [start_url, *root.links]
    sitemap_url = f"{start_url}/sitemap.xml"
    try:
        sitemap_html = await crawl4ai_runtime.fetch_html(
            sitemap_url,
            bypass_cache=force_refresh,
        )
        xml_root = ElementTree.fromstring(sitemap_html)
        for node in xml_root.iter():
            if node.tag.endswith("loc") and node.text:
                candidates.append(node.text.strip())
    except Exception:
        # Many static sites do not publish a sitemap. Navigation links remain enough.
        pass

    frontier = []
    seen = {_normalise_url(start_url)}
    frontier_limit = min(max_pages * 20, 2000)
    frontier_truncated = False
    for candidate in candidates:
        clean = _normalise_url(urljoin(start_url + "/", candidate))
        if clean in seen or not _is_html_candidate(clean, start_url):
            continue
        seen.add(clean)
        if len(frontier) >= frontier_limit:
            frontier_truncated = True
            continue
        frontier.append(clean)

    return {
        "max_pages": max_pages,
        "force_refresh": force_refresh,
        "frontier": frontier,
        "visited": [start_url],
        "documents": [root.model_dump()],
        "failures": [],
        "llm_candidate_urls": [],
        "llm_enriched_pages": [],
        "llm_status": "not_requested",
        "recovered_urls": [],
        "recovery_attempts": 0,
        "coverage_report": {},
        "frontier_truncated": frontier_truncated,
    }


async def crawl_batch(state: SiteCrawlState) -> dict[str, Any]:
    base_url = state["start_url"].rstrip("/")
    visited = list(state.get("visited", []))
    visited_keys = {_normalise_url(item) for item in visited}
    frontier = [
        url for url in state.get("frontier", [])
        if _normalise_url(url) not in visited_keys
    ]
    remaining = max(0, state["max_pages"] - len(visited))
    batch = frontier[:remaining]
    force_refresh = bool(state.get("force_refresh", False))
    semaphore = asyncio.Semaphore(max(1, min(settings.crawl_concurrency, 2)))

    async def load(url: str):
        async with semaphore:
            try:
                return await _crawl_page(url, base_url, force_refresh), None
            except Exception as exc:
                return None, {"url": url, "error": str(exc)[:500]}

    results = await asyncio.gather(*(load(url) for url in batch))
    documents = list(state.get("documents", []))
    failures = list(state.get("failures", []))
    for url, (page, failure) in zip(batch, results):
        visited.append(url)
        if page is not None:
            documents.append(page.model_dump())
        elif failure is not None:
            failures.append(failure)

    return {
        "visited": visited,
        "frontier": [
            url for url in frontier
            if _normalise_url(url) not in {_normalise_url(item) for item in visited}
        ],
        "documents": documents,
        "failures": failures,
    }


async def expand_frontier(state: SiteCrawlState) -> dict[str, Any]:
    base_url = state["start_url"].rstrip("/")
    discovered = []
    seen = {
        _normalise_url(item)
        for item in [*state.get("visited", []), *state.get("frontier", [])]
    }
    for raw in state.get("documents", []):
        for link in raw.get("links", []):
            clean = _normalise_url(link)
            if clean in seen or not _is_html_candidate(clean, base_url):
                continue
            seen.add(clean)
            discovered.append(clean)

    frontier_limit = min(state["max_pages"] * 20, 2000)
    existing = list(state.get("frontier", []))
    combined = [*existing, *discovered]
    truncated = len(combined) > frontier_limit
    return {
        "frontier": combined[:frontier_limit],
        "frontier_truncated": bool(state.get("frontier_truncated", False) or truncated),
    }


def route_after_expand(state: SiteCrawlState) -> str:
    visited = {_normalise_url(item) for item in state.get("visited", [])}
    pending = [
        url for url in state.get("frontier", [])
        if _normalise_url(url) not in visited
    ]
    if pending and len(state.get("visited", [])) < state["max_pages"]:
        return "crawl"
    return "recover"


async def assess(state: SiteCrawlState) -> dict[str, Any]:
    candidates = []
    keywords = re.compile(
        r"\b(placement|placed|package|salary|company|student|intern|offer|hiring|role)\b",
        re.I,
    )
    for raw in state.get("documents", []):
        page = CrawledPage.model_validate(raw)
        has_structured_content = bool(page.tables or page.json_ld)
        if (
            not has_structured_content
            and len(page.text) >= 250
            and keywords.search(page.title + " " + page.text[:2500])
        ):
            candidates.append(page.url)
    candidates = candidates[:1]

    if not candidates or not settings.local_llm_enrichment_enabled:
        return {
            "llm_candidate_urls": [],
            "llm_status": (
                "disabled"
                if not settings.local_llm_enrichment_enabled
                else "not_needed"
            ),
        }
    if not await local_llm.is_available():
        return {
            "llm_candidate_urls": [],
            "llm_status": "ollama_unavailable_skipped",
        }
    return {"llm_candidate_urls": candidates, "llm_status": "pending"}


def route_after_assess(state: SiteCrawlState) -> str:
    return "enrich" if state.get("llm_candidate_urls") else "finish"


async def enrich_with_local_llm(state: SiteCrawlState) -> dict[str, Any]:
    targets = set(state.get("llm_candidate_urls", []))
    documents = list(state.get("documents", []))
    enriched = []
    try:
        for raw in documents:
            if raw.get("url") not in targets:
                continue
            page = CrawledPage.model_validate(raw)
            insight = await local_llm.inspect_page(page)
            raw["page_type"] = insight.page_type
            raw["summary"] = insight.summary
            raw["facts"] = [fact.model_dump() for fact in insight.facts]
            enriched.append(page.url)
        return {
            "documents": documents,
            "llm_enriched_pages": enriched,
            "llm_status": "completed" if enriched else "no_output",
        }
    except Exception as exc:
        return {
            "llm_enriched_pages": [],
            "llm_status": f"failed: {str(exc)[:200]}",
        }


async def recover_failed_pages(state: SiteCrawlState) -> dict[str, Any]:
    """Retry each failed URL once after the primary frontier is exhausted."""
    if state.get("recovery_attempts", 0) >= 1:
        return {}

    base_url = state["start_url"].rstrip("/")
    failures = list(state.get("failures", []))
    if not failures:
        return {"recovery_attempts": 1}

    visited = {_normalise_url(item) for item in state.get("visited", [])}
    documents = list(state.get("documents", []))
    recovered = list(state.get("recovered_urls", []))
    still_failed = []
    semaphore = asyncio.Semaphore(1)

    async def retry_one(failure: dict[str, str]):
        url = failure.get("url", "")
        async with semaphore:
            try:
                page = await _crawl_page(url, base_url, True)
                return page, None
            except Exception as exc:
                return None, {"url": url, "error": str(exc)[:500]}

    results = await asyncio.gather(*(retry_one(item) for item in failures))
    for failure, (page, error) in zip(failures, results):
        url = failure.get("url", "")
        if page is not None:
            documents = [
                item for item in documents
                if _normalise_url(item.get("url", "")) != _normalise_url(url)
            ]
            documents.append(page.model_dump())
            recovered.append(url)
            visited.add(_normalise_url(url))
        elif error is not None:
            still_failed.append(error)

    return {
        "documents": documents,
        "visited": sorted(visited),
        "failures": still_failed,
        "recovered_urls": list(dict.fromkeys(recovered)),
        "recovery_attempts": 1,
    }


async def assess_coverage(state: SiteCrawlState) -> dict[str, Any]:
    visited = {_normalise_url(item) for item in state.get("visited", [])}
    pending = [
        url for url in state.get("frontier", [])
        if _normalise_url(url) not in visited
    ]
    documents = state.get("documents", [])
    failures = state.get("failures", [])
    discovered_count = len(visited) + len(pending)
    report = {
        "pages_discovered": discovered_count,
        "pages_visited": len(visited),
        "pages_indexed": len(documents),
        "pending_pages": len(pending),
        "failed_pages_remaining": len(failures),
        "pages_recovered": len(state.get("recovered_urls", [])),
        "recovery_attempts": state.get("recovery_attempts", 0),
        "page_budget": state.get("max_pages", 0),
        "page_budget_exhausted": bool(pending) and len(visited) >= state.get("max_pages", 0),
        "frontier_truncated": bool(state.get("frontier_truncated", False)),
        "coverage_ratio": round(len(visited) / discovered_count, 4) if discovered_count else 1.0,
    }
    report["complete"] = (
        not pending
        and not failures
        and not report["frontier_truncated"]
    )
    return {"coverage_report": report}


def build_placed27_graph(checkpointer=None):
    graph = StateGraph(SiteCrawlState)
    retry = RetryPolicy(
        max_attempts=2,
        initial_interval=0.4,
        backoff_factor=2.0,
        max_interval=2.0,
        jitter=False,
    )
    graph.add_node("discover", discover, retry_policy=retry)
    graph.add_node("crawl", crawl_batch)
    graph.add_node("expand", expand_frontier)
    graph.add_node("recover", recover_failed_pages, retry_policy=retry)
    graph.add_node("assess", assess)
    graph.add_node("local_llm_enrich", enrich_with_local_llm)
    graph.add_node("coverage", assess_coverage)

    graph.add_edge(START, "discover")
    graph.add_edge("discover", "crawl")
    graph.add_edge("crawl", "expand")
    graph.add_conditional_edges(
        "expand",
        route_after_expand,
        {"crawl": "crawl", "recover": "recover"},
    )
    graph.add_edge("recover", "assess")
    graph.add_conditional_edges(
        "assess",
        route_after_assess,
        {"enrich": "local_llm_enrich", "finish": "coverage"},
    )
    graph.add_edge("local_llm_enrich", "coverage")
    graph.add_edge("coverage", END)
    return graph.compile(checkpointer=checkpointer)
