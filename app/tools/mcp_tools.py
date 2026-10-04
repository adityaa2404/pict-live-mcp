from typing import List, Dict, Any, Optional
from fastmcp import FastMCP
from app.parser.extractor import ExtractorEngine
from app.services.search import get_search_service
from app.services.compare import AnalyticsService
from app.services.summarizer import SummarizerService
from app.cache.manager import cache_manager
from app.utils.logger import logger


def register_tools(mcp: FastMCP) -> None:
    """
    Registers all PICT Live MCP tools with the FastMCP server instance.
    """

    @mcp.tool()
    async def search_company(company: str) -> List[Dict[str, Any]]:
        """
        Retrieves all interview experiences for a specified company (e.g., Google, Microsoft, Amazon, PhonePe, Barclays, ProdNA, Mastercard, Veritas).

        Args:
            company: Target company name.
        """
        cache_key = f"company:{company.lower().strip()}"
        cached = await cache_manager.get(cache_key)
        if cached:
            return cached

        interviews = AnalyticsService.get_company_interviews(company)
        result = [exp.model_dump() for exp in interviews]
        await cache_manager.set(cache_key, result)
        return result

    @mcp.tool()
    async def get_candidate_interviews(candidate_name: str) -> List[Dict[str, Any]]:
        """
        Retrieves all interview experiences submitted by a specific candidate across multiple companies (e.g. Aditya Sharma's Barclays and Microsoft experiences).

        Args:
            candidate_name: Candidate full name or first name.
        """
        search_srv = get_search_service()
        results = search_srv.get_candidate_interviews(candidate_name)
        return [exp.model_dump() for exp in results]

    @mcp.tool()
    async def get_company_questions_by_topic(company: str, topic: str) -> Dict[str, Any]:
        """
        Extracts questions asked at a target company filtered by a specific topic (e.g. DBMS questions for ProdNA, LeetCode questions for Mastercard, SQL questions for Barclays).

        Args:
            company: Company name (e.g., ProdNA, Mastercard, Barclays, Microsoft).
            topic: Tech topic or question category (e.g., DBMS, LeetCode, SQL, Graph, System Design).
        """
        search_srv = get_search_service()
        return search_srv.get_company_questions_by_topic(company, topic)

    @mcp.tool()
    async def check_company_experience(company: str) -> Dict[str, Any]:
        """
        Checks whether any interview experiences exist for a company on PICT Live.
        Supports fuzzy matching for company names and common misspellings (e.g., procdna -> ProdNA, vhsmo -> Veritas).

        Args:
            company: Company name query string.
        """
        search_srv = get_search_service()
        return search_srv.check_company_experience(company)

    @mcp.tool()
    async def get_interview(company: str, role: str) -> Optional[Dict[str, Any]]:
        """
        Fetches an interview experience for a specific company and role.

        Args:
            company: Company name.
            role: Job role (e.g. SDE, Backend, Security).
        """
        cache_key = f"interview:{company.lower().strip()}:{role.lower().strip()}"
        cached = await cache_manager.get(cache_key)
        if cached:
            return cached

        interviews = AnalyticsService.get_company_interviews(company)
        for exp in interviews:
            if role.lower().strip() in exp.role.lower():
                res = exp.model_dump()
                await cache_manager.set(cache_key, res)
                return res

        if interviews:
            res = interviews[0].model_dump()
            await cache_manager.set(cache_key, res)
            return res

        return None

    @mcp.tool()
    async def get_profile(username_or_email: str) -> Dict[str, Any]:
        """
        Retrieves candidate profile details and placement statistics.

        Args:
            username_or_email: Candidate name, username, or PICT email address.
        """
        profile = ExtractorEngine.parse_profile("", username_or_email)
        return profile.model_dump()

    @mcp.tool()
    async def get_comments(interview_id: str) -> List[Dict[str, Any]]:
        """
        Fetches student comments and upvotes posted on an interview experience.

        Args:
            interview_id: Unique interview ID (e.g. pict-exp-001).
        """
        all_exp = ExtractorEngine.get_all_interviews()
        for exp in all_exp:
            if exp.id == interview_id:
                return [c.model_dump() for c in exp.comments]
        return []

    @mcp.tool()
    async def search_role(role: str) -> List[Dict[str, Any]]:
        """
        Searches interview experiences by job role keyword (e.g. SDE, Backend, Security, ML).

        Args:
            role: Target role string.
        """
        search_srv = get_search_service()
        results = search_srv.search_by_role(role)
        return [exp.model_dump() for exp in results]

    @mcp.tool()
    async def search_technology(tech: str) -> List[Dict[str, Any]]:
        """
        Searches interview experiences mentioning specific technologies or concepts (e.g., Graph, Dynamic Programming, Redis, Java, System Design).

        Args:
            tech: Technology, programming language, or DSA topic.
        """
        search_srv = get_search_service()
        results = search_srv.search_by_technology(tech)
        return [exp.model_dump() for exp in results]

    @mcp.tool()
    async def compare_interviews(company_a: str, company_b: str) -> Dict[str, Any]:
        """
        Compares recruitment experiences, difficulty rating, rounds count, and asked topics between two companies.

        Args:
            company_a: First company name.
            company_b: Second company name.
        """
        result = AnalyticsService.compare_companies(company_a, company_b)
        return result.model_dump()

    @mcp.tool()
    async def latest_experiences(limit: int = 5) -> List[Dict[str, Any]]:
        """
        Returns the newest interview experiences submitted on PICT Live.

        Args:
            limit: Maximum number of experiences to return (default 5).
        """
        all_exp = ExtractorEngine.get_all_interviews()
        return [exp.model_dump() for exp in all_exp[:limit]]

    @mcp.tool()
    async def company_statistics(company: str) -> Dict[str, Any]:
        """
        Generates aggregated company analytics including total interviews, average rounds, top asked topics, and estimated offer rates.

        Args:
            company: Company name.
        """
        stats = AnalyticsService.get_company_statistics(company)
        return stats.model_dump()

    @mcp.tool()
    async def search_keyword(query: str) -> Dict[str, Any]:
        """
        Executes fuzzy and BM25 search over all interview experiences.

        Args:
            query: Natural language search string (e.g., "Operating System questions", "DP Hard").
        """
        search_srv = get_search_service()
        res = search_srv.search_keyword(query)
        return res.model_dump()

    @mcp.tool()
    async def summarize_interview(interview_id: str) -> Dict[str, Any]:
        """
        Generates an AI-powered structured summary of interview rounds, coding questions, and key preparation takeaways.

        Args:
            interview_id: Interview experience ID.
        """
        all_exp = ExtractorEngine.get_all_interviews()
        target = next((exp for exp in all_exp if exp.id == interview_id), None)
        if not target:
            target = all_exp[0]

        res = await SummarizerService.summarize_interview(target)
        return res.model_dump()

    @mcp.tool()
    async def extract_questions(interview_id: str) -> List[str]:
        """
        Extracts a clean list of all interview questions asked across rounds for an experience.

        Args:
            interview_id: Interview experience ID.
        """
        all_exp = ExtractorEngine.get_all_interviews()
        target = next((exp for exp in all_exp if exp.id == interview_id), None)
        if target:
            return target.questions
        return []
