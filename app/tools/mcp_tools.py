import asyncio
from datetime import datetime
from typing import Any, Dict, List, Optional

from fastmcp import FastMCP
from rank_bm25 import BM25Okapi

from app.models.schemas import Interview, SearchResult
from app.observability import runtime_metrics
from app.services.compare import AnalyticsService
from app.services.live_client import live_client
from app.services.placed27_client import placed27_client
from app.services.search import SearchEngine
from app.services.summarizer import SummarizerService
from app.source_index import (
    INDEX_SCHEMA_VERSION,
    SourceIndexQuery,
    normalize_retrieval_query,
    source_index,
)


def _date_key(value: Optional[str]) -> datetime:
    if not value:
        return datetime.min
    for fmt in ("%A, %B %d, %Y", "%B %d, %Y"):
        try:
            return datetime.strptime(value, fmt)
        except ValueError:
            continue
    return datetime.min


def _source_card(item: Any) -> Dict[str, Any]:
    """Keep discovery responses small; fetch full text only by source URL."""
    return {
        "source_url": item.source_url,
        "company": item.company,
        "role": item.role,
        "role_family": item.role_family,
        "employment_type": item.employment_type,
        "batch": item.batch,
        "branch": item.branch,
        "technologies": item.technologies,
        "last_checked_at": item.last_checked_at,
    }




_INDEX_SEED_LOCK = asyncio.Lock()
_INDEX_METADATA_LOCK = asyncio.Lock()


async def _ensure_index_seeded() -> None:
    """Import the legacy cached/crawled dataset only when the source index is empty."""
    if await source_index.has_projections():
        return

    async with _INDEX_SEED_LOCK:
        if await source_index.has_projections():
            return
        interviews = await live_client.get_all_interviews()
        if interviews:
            # get_all_interviews may return a pre-index cache without writing it
            # to the durable projection, so explicitly seed the index here.
            await source_index.index_interviews(interviews, source_id="pict-live")


async def _ensure_projection_metadata() -> None:
    """Best-effort backfill of author/date/interview-ID metadata for old projections.

    Failed source fetches remain on the old schema and are retried the next
    time a metadata-dependent tool is called.
    """
    await _ensure_index_seeded()
    async with _INDEX_METADATA_LOCK:
        legacy = [
            item
            for item in await source_index.list_projections()
            if item.schema_version < INDEX_SCHEMA_VERSION
        ]
        if legacy:
            await live_client.load_indexed_projections(legacy)


async def _indexed_interview_by_id(interview_id: str):
    await _ensure_index_seeded()
    projection = await source_index.get_by_interview_id(interview_id)
    if projection is None:
        return None
    interviews = await live_client.load_indexed_projections([projection])
    return interviews[0] if interviews else None


async def _indexed_company_interviews(company: str):
    value = company.strip()
    if not value:
        return []
    await _ensure_index_seeded()
    projections = await source_index.list_projections()
    needle = value.casefold()
    matches = [
        item for item in projections
        if needle in item.company.casefold()
    ]
    if not matches:
        # Preserve the legacy company lookup behavior without triggering a
        # whole-site refresh: recover only this explicit company.
        await live_client.refresh_company_index(value)
        projections = await source_index.list_projections()
        matches = [
            item for item in projections
            if needle in item.company.casefold()
        ]
    return await live_client.load_indexed_projections(matches)

def register_tools(mcp: FastMCP) -> None:

    @mcp.tool()
    async def refresh_live_data(
        max_pages: int = 1000,
        run_id: Optional[str] = None,
        priority_company: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Run a checkpointed crawl, prioritizing one company's known URLs when supplied."""
        items = await live_client.agentic_refresh(
            max_pages=max_pages,
            run_id=run_id,
            priority_company=priority_company,
        )
        return {
            "live": True,
            "experiences_loaded": len(items),
            "crawl_report": live_client.last_crawl_report,
            "run_id": live_client.last_crawl_report.get("run_id"),
        }

    @mcp.tool()
    async def search_source_index(
        query: str = "",
        company: Optional[str] = None,
        role_family: Optional[str] = None,
        employment_type: Optional[str] = None,
        batch: Optional[str] = None,
        limit: int = 10,
        recover_on_miss: bool = True,
    ) -> Dict[str, Any]:
        """Find PICT interview experiences as compact, answer-ready cards.

        Pass ``company`` whenever known. On an index miss this automatically
        performs a bounded, company-targeted discovery/crawl, indexes those
        source pages, and retries before reporting no matches. Use
        ``get_interview_experience`` with a returned source URL only when
        rounds, questions, tips, or other full details are needed.
        """
        search_query = SourceIndexQuery(
            query=query,
            company_slug=company,
            role_family=role_family,
            employment_type=employment_type,
            batch=batch,
            limit=limit,
        )
        results = await source_index.search(search_query)
        recovery: Optional[Dict[str, Any]] = None
        # Recovery is company-scoped. A short topic query must not be
        # interpreted as a company name and accidentally trigger a crawl.
        recovery_candidate = company.strip() if company and company.strip() else None
        if not results and recover_on_miss and recovery_candidate:
            # A filtered miss does not prove that the company is absent.
            company_records = await source_index.search(
                SourceIndexQuery(company_slug=recovery_candidate, limit=1)
            )
            if company_records:
                recovery = {
                    "company": recovery_candidate,
                    "reason": "company_indexed_but_no_matching_filters",
                    "pages_attempted": 0,
                }
            else:
                recovery = await live_client.refresh_company_index(recovery_candidate)
                results = await source_index.search(search_query)
        return {
            "query": query,
            "applied_query": normalize_retrieval_query(query),
            "company": company,
            "total": len(results),
            "recovery": recovery,
            "results": [_source_card(item) for item in results],
        }

    @mcp.tool()
    async def get_interview_experience(source_url: str) -> Dict[str, Any]:
        """Fetch one full PICT experience by a URL returned from index search.

        This is intentionally the second retrieval step. It prevents broad
        search from returning huge page payloads or requiring clients to parse
        temporary JSON files just to list matching experiences.
        """
        if not source_url.strip():
            return {"error": "source_url is required."}
        projection = await source_index.get(source_url)
        if projection is None:
            return {"error": "Source URL is not in the PICT index.", "source_url": source_url}
        try:
            from app.parser.extractor import ExtractorEngine

            item = ExtractorEngine.parse_interview_page(
                await live_client._fetch_cached(projection.source_url), projection.source_url
            )
        except Exception as exc:
            return {
                "error": "Could not load indexed source.",
                "source_url": projection.source_url,
                "detail": str(exc)[:500],
            }
        if item is None:
            return {
                "error": "Indexed source no longer contains extractable interview data.",
                "source_url": projection.source_url,
            }
        return item.model_dump()

    @mcp.tool()
    async def source_index_status() -> Dict[str, Any]:
        """Report durable index and crawl-frontier backend status."""
        from app.cache.manager import cache_manager
        from app.crawl_frontier import crawl_frontier

        return {
            "source_index": await source_index.health(),
            "crawl_frontier": await crawl_frontier.status(),
            "cache": await cache_manager.status(),
            "runtime": runtime_metrics.snapshot(),
            "last_pict_crawl": live_client.last_crawl_report,
        }

    @mcp.tool()
    async def source_index_reconcile() -> Dict[str, Any]:
        """Repair derived source-index mappings from durable page projections."""
        return await source_index.reconcile()

    @mcp.tool()
    async def pict_live_resume(run_id: str) -> Dict[str, Any]:
        """Resume an interrupted checkpointed PICT Live crawl by its run_id."""
        if not run_id.strip():
            return {"error": "run_id is required."}
        items = await live_client.resume_agentic_refresh(run_id.strip())
        return {
            "live": True,
            "experiences_loaded": len(items),
            "crawl_report": live_client.last_crawl_report,
            "run_id": run_id.strip(),
        }

    @mcp.tool()
    async def search_company(company: str) -> List[Dict[str, Any]]:
        """Search current PICT Live experiences by company."""
        return [x.model_dump() for x in await live_client.find_interviews(company=company)]

    @mcp.tool()
    async def get_candidate_interviews(candidate_name: str) -> List[Dict[str, Any]]:
        """Find current experiences authored by a candidate."""
        if not candidate_name.strip():
            return []
        await _ensure_projection_metadata()
        projections = await source_index.list_projections()
        needle = candidate_name.strip().casefold()
        matches = [
            item for item in projections
            if item.author and needle in item.author.casefold()
        ]
        interviews = await live_client.load_indexed_projections(matches)
        return [item.model_dump() for item in interviews]

    @mcp.tool()
    async def get_company_questions_by_topic(company: str, topic: str) -> Dict[str, Any]:
        """Return only source questions matching both company and topic."""
        if not company.strip() or not topic.strip():
            return {
                "company": company,
                "topic": topic,
                "total_questions_found": 0,
                "questions": [],
            }
        return SearchEngine(await live_client.find_interviews(company=company)).get_company_questions_by_topic(company, topic)

    @mcp.tool()
    async def check_company_experience(company: str) -> Dict[str, Any]:
        """Check whether the current live index contains a company."""
        if not company.strip():
            return {
                "exists": False,
                "queried_company": company,
                "matched_company": None,
                "total_experiences": 0,
                "roles_available": [],
                "authors": [],
            }
        return SearchEngine(await live_client.find_interviews(company=company)).check_company_experience(company)

    @mcp.tool()
    async def get_interview(company: str, role: str) -> Optional[Dict[str, Any]]:
        """Find an interview for a company and role; never returns an unrelated fallback."""
        if not company.strip() or not role.strip():
            return None
        matches = await live_client.find_interviews(company=company)
        needle = role.strip().casefold()
        exact = [x for x in matches if x.role and x.role.casefold() == needle]
        partial = [x for x in matches if x.role and needle in x.role.casefold()]
        candidates = exact or partial
        result = max(candidates, key=lambda x: _date_key(x.date)) if candidates else None
        return result.model_dump() if result else None

    @mcp.tool()
    async def get_profile(username_or_email: str) -> Dict[str, Any]:
        """Build a candidate profile only from live indexed source records."""
        value = username_or_email.strip()
        if not value:
            return {"error": "username_or_email cannot be empty."}
        try:
            return (await live_client.get_profile(value)).model_dump()
        except ValueError as exc:
            return {"error": str(exc)}

    @mcp.tool()
    async def get_comments(interview_id: str) -> List[Dict[str, Any]]:
        """Return comments parsed from a live experience."""
        if not interview_id.strip():
            return []
        target = await _indexed_interview_by_id(interview_id.strip())
        return [x.model_dump() for x in target.comments] if target else []

    @mcp.tool()
    async def search_role(role: str) -> List[Dict[str, Any]]:
        """Search current live experiences by role."""
        if not role.strip():
            return []
        await _ensure_index_seeded()
        needle = role.strip().casefold()
        projections = [
            item
            for item in await source_index.list_projections()
            if item.role and needle in item.role.casefold()
        ]
        candidates = await live_client.load_indexed_projections(projections)
        return [item.model_dump() for item in candidates]

    @mcp.tool()
    async def search_technology(tech: str) -> List[Dict[str, Any]]:
        """Search current live experiences by technology or topic."""
        if not tech.strip():
            return []
        # Older projections predate the technology-specific searchable field.
        await _ensure_projection_metadata()
        needle = tech.strip().casefold()
        projections = [
            item
            for item in await source_index.list_projections()
            if needle in item.technology_search_text.casefold()
        ]
        candidates = await live_client.load_indexed_projections(projections)
        return [item.model_dump() for item in candidates]

    @mcp.tool()
    async def compare_interviews(company_a: str, company_b: str) -> Dict[str, Any]:
        """Compare companies using observed live experience data only."""
        if not company_a.strip() or not company_b.strip():
            return {"error": "Both company names are required."}
        matches_a = await _indexed_company_interviews(company_a)
        matches_b = await _indexed_company_interviews(company_b)
        unique = {item.source_url: item for item in [*matches_a, *matches_b]}
        return AnalyticsService.compare_companies(
            list(unique.values()), company_a, company_b
        ).model_dump()

    @mcp.tool()
    async def latest_experiences(limit: int = 5) -> List[Dict[str, Any]]:
        """Return newest currently indexed experiences."""
        await _ensure_projection_metadata()
        selected_limit = max(0, min(limit, 100))
        if selected_limit == 0:
            return []
        projections = await source_index.list_projections()
        projections.sort(
            key=lambda item: (_date_key(item.date), item.last_checked_at),
            reverse=True,
        )
        interviews = await live_client.load_indexed_projections(
            projections[:selected_limit]
        )
        return [item.model_dump() for item in interviews]

    @mcp.tool()
    async def company_statistics(company: str) -> Dict[str, Any]:
        """Calculate statistics from observed live experiences."""
        if not company.strip():
            return {"error": "company is required."}
        interviews = await _indexed_company_interviews(company)
        return AnalyticsService.get_company_statistics(interviews, company).model_dump()

    @mcp.tool()
    async def search_keyword(query: str) -> Dict[str, Any]:
        """Run indexed keyword retrieval and BM25-rank the matching source pages."""
        if not query.strip():
            return {
                "query": query,
                "total": 0,
                "interviews": [],
            }
        await _ensure_projection_metadata()
        projections = await source_index.list_projections()
        cleaned_query = " ".join(query.split())
        tokens = cleaned_query.casefold().split()
        documents = [
            item.searchable_text.casefold().split()
            for item in projections
        ]
        if not documents or not tokens:
            return SearchResult(
                query=cleaned_query,
                total=0,
                interviews=[],
            ).model_dump()

        bm25 = BM25Okapi(documents)
        ranked = sorted(
            zip(bm25.get_scores(tokens), projections),
            key=lambda pair: pair[0],
            reverse=True,
        )
        matches = [item for score, item in ranked if score > 0]
        interviews = await live_client.load_indexed_projections(matches[:5])
        return SearchResult(
            query=cleaned_query,
            total=len(matches),
            interviews=interviews,
        ).model_dump()

    @mcp.tool()
    async def summarize_interview(interview_id: str) -> Dict[str, Any]:
        """Summarize one current live experience using only observed source data."""
        if not interview_id.strip():
            return {"error": "interview_id is required."}
        target = await _indexed_interview_by_id(interview_id.strip())
        if not target:
            return {"error": "Interview not found", "interview_id": interview_id}
        return SummarizerService.summarize_interview(target).model_dump()

    @mcp.tool()
    async def extract_questions(interview_id: str) -> List[str]:
        """Return questions extracted from one current live experience."""
        if not interview_id.strip():
            return []
        target = await _indexed_interview_by_id(interview_id.strip())
        return target.questions if target else []


    @mcp.tool()
    async def placed27_refresh(
        force: bool = False,
        max_pages: int = 25,
        run_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Crawl and index Placed-27 with LangGraph, durable checkpoints and coverage metrics."""
        return await placed27_client.refresh(
            force=force,
            max_pages=max_pages,
            run_id=run_id,
        )

    @mcp.tool()
    async def placed27_resume(run_id: str) -> Dict[str, Any]:
        """Resume an interrupted checkpointed Placed-27 crawl by its run_id."""
        if not run_id.strip():
            return {"error": "run_id is required."}
        return await placed27_client.resume(run_id.strip())

    @mcp.tool()
    async def placed27_status() -> Dict[str, Any]:
        """Return the Placed-27 index status and local LLM configuration."""
        return await placed27_client.status()

    @mcp.tool()
    async def placed27_search(query: str, limit: int = 5) -> Dict[str, Any]:
        """Search indexed Placed-27 pages with BM25 and return source URLs and snippets."""
        return await placed27_client.search(query, limit=limit)

    @mcp.tool()
    async def placed27_get_page(path_or_url: str) -> Dict[str, Any]:
        """Fetch one Placed-27 page on the configured host and return its extracted content."""
        return await placed27_client.get_page(path_or_url)

    @mcp.tool()
    async def placed27_ask(question: str, limit: int = 4) -> Dict[str, Any]:
        """Answer from indexed Placed-27 pages using local Ollama only, with source URLs."""
        return await placed27_client.ask(question, limit=limit)


    @mcp.tool()
    async def placed27_inventory(refresh_first: bool = False) -> Dict[str, Any]:
        """Inspect the indexed Placed-27 site structure: routes, page types, tables and JSON-LD types."""
        return await placed27_client.inventory(refresh_first=refresh_first)

    @mcp.tool()
    async def placed27_list_pages(limit: int = 100, path_prefix: str = "") -> Dict[str, Any]:
        """List indexed Placed-27 pages with title, route, headings and structured-data metadata."""
        return await placed27_client.list_pages(limit=limit, path_prefix=path_prefix)

    @mcp.tool()
    async def placed27_list_tables(path_or_url: str) -> Dict[str, Any]:
        """List HTML tables and their observed columns from a specific Placed-27 page."""
        return await placed27_client.list_tables(path_or_url)
