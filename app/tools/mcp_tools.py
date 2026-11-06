from datetime import datetime
from typing import Any, Dict, List, Optional

from fastmcp import FastMCP

from app.models.schemas import Interview
from app.services.compare import AnalyticsService
from app.services.live_client import live_client
from app.services.placed27_client import placed27_client
from app.services.search import SearchEngine
from app.services.summarizer import SummarizerService


def _date_key(value: Optional[str]) -> datetime:
    if not value:
        return datetime.min
    for fmt in ("%A, %B %d, %Y", "%B %d, %Y"):
        try:
            return datetime.strptime(value, fmt)
        except ValueError:
            continue
    return datetime.min


def register_tools(mcp: FastMCP) -> None:
    async def data() -> List[Interview]:
        return await live_client.get_all_interviews()

    @mcp.tool()
    async def refresh_live_data() -> Dict[str, Any]:
        """Force a fresh crawl and report URL discovery, fetch, and parsing diagnostics."""
        items = await live_client.get_all_interviews(force_refresh=True)
        return {
            "live": True,
            "experiences_loaded": len(items),
            "crawl_report": live_client.last_crawl_report,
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
        return [
            x.model_dump()
            for x in SearchEngine(await data()).get_candidate_interviews(candidate_name)
        ]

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
        return SearchEngine(await data()).get_company_questions_by_topic(company, topic)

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
        return SearchEngine(await data()).check_company_experience(company)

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
        target = next((x for x in await data() if x.id == interview_id.strip()), None)
        return [x.model_dump() for x in target.comments] if target else []

    @mcp.tool()
    async def search_role(role: str) -> List[Dict[str, Any]]:
        """Search current live experiences by role."""
        if not role.strip():
            return []
        return [x.model_dump() for x in SearchEngine(await data()).search_by_role(role)]

    @mcp.tool()
    async def search_technology(tech: str) -> List[Dict[str, Any]]:
        """Search current live experiences by technology or topic."""
        if not tech.strip():
            return []
        return [x.model_dump() for x in SearchEngine(await data()).search_by_technology(tech)]

    @mcp.tool()
    async def compare_interviews(company_a: str, company_b: str) -> Dict[str, Any]:
        """Compare companies using observed live experience data only."""
        if not company_a.strip() or not company_b.strip():
            return {"error": "Both company names are required."}
        return AnalyticsService.compare_companies(
            await data(), company_a, company_b
        ).model_dump()

    @mcp.tool()
    async def latest_experiences(limit: int = 5) -> List[Dict[str, Any]]:
        """Return newest currently indexed experiences."""
        items = await data()
        items.sort(key=lambda x: _date_key(x.date), reverse=True)
        return [x.model_dump() for x in items[: max(0, min(limit, 100))]]

    @mcp.tool()
    async def company_statistics(company: str) -> Dict[str, Any]:
        """Calculate statistics from observed live experiences."""
        if not company.strip():
            return {"error": "company is required."}
        return AnalyticsService.get_company_statistics(await data(), company).model_dump()

    @mcp.tool()
    async def search_keyword(query: str) -> Dict[str, Any]:
        """Run BM25 search across the current live index."""
        if not query.strip():
            return {
                "query": query,
                "total": 0,
                "interviews": [],
            }
        return SearchEngine(await data()).search_keyword(query).model_dump()

    @mcp.tool()
    async def summarize_interview(interview_id: str) -> Dict[str, Any]:
        """Summarize one current live experience using only observed source data."""
        if not interview_id.strip():
            return {"error": "interview_id is required."}
        target = next((x for x in await data() if x.id == interview_id.strip()), None)
        if not target:
            return {"error": "Interview not found", "interview_id": interview_id}
        return SummarizerService.summarize_interview(target).model_dump()

    @mcp.tool()
    async def extract_questions(interview_id: str) -> List[str]:
        """Return questions extracted from one current live experience."""
        if not interview_id.strip():
            return []
        target = next((x for x in await data() if x.id == interview_id.strip()), None)
        return target.questions if target else []


    @mcp.tool()
    async def placed27_refresh(force: bool = False, max_pages: int = 25) -> Dict[str, Any]:
        """Crawl and index the public Placed-27 site using the bounded LangGraph workflow."""
        return await placed27_client.refresh(force=force, max_pages=max_pages)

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
