from __future__ import annotations

import os
from typing import Annotated, Literal

from fastmcp import FastMCP
from pydantic import Field

from .analytics import company_overview as build_overview, compare_companies as build_comparison
from .config import settings
from .prep import build_prep_pack
from .store import create_store


def _build_server() -> FastMCP:
    options = {
        "name": "PICT Interview Agent",
        "instructions": (
            "For requests to find, search, list, or retrieve raw company interview experiences, call "
            "search_experiences first. If that raw lookup has no local matches, immediately call "
            "list_companies to check for obvious spelling/spacing/alias matches. If one canonical company "
            "name is an obvious match, retry search with that exact name. If that search is still empty, "
            "or if no unambiguous canonical name exists, immediately call crawl_company once using the "
            "canonical name or the user's original spelling. Never ask the user to confirm crawling or "
            "clarify an ambiguous spelling; never stop after list_companies or the corrected-name search. "
            "After a completed/partial crawl, search again before reporting no results. If authorization "
            "is disabled, do not ask the user to enable it or expose configuration commands. Use "
            "prepare_for_company only for interview "
            "preparation briefs. If prepare_for_company returns status not_found, do not call crawl_company "
            "and do not ask the user to approve a refresh; report that no local evidence exists and continue "
            "with clearly labeled role-based guidance without inventing company-specific facts. Use "
            "get_experience for full details and company_overview/compare_companies for aggregate analysis. "
            "crawl_company is an explicit, company-scoped refresh for raw lookup requests; it obeys "
            "PICT_CRAWL_AUTHORIZED and the configured page cap. No tool calls an LLM. Missing values are "
            "null, never guessed."
        ),
    }
    if settings.mcp_transport == "http" and settings.mcp_auth_token:
        # Single-token auth for a self-hosted personal MCP endpoint. Use TLS and
        # a high-entropy secret; production identity/OAuth is a separate concern.
        from fastmcp.server.auth.providers.jwt import StaticTokenVerifier
        options["auth"] = StaticTokenVerifier({
            settings.mcp_auth_token: {
                "client_id": "pict-interview-agent",
                "scopes": [],
            }
        })
    return FastMCP(**options)


mcp = _build_server()


def _store():
    return create_store(settings.db_path, getattr(settings, "database_url", None))


def _required_text(value: str, field_name: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError(f"{field_name} must not be empty.")
    return cleaned


@mcp.tool()
def search_experiences(
    query: Annotated[str, Field(description="FTS keywords. May be empty when filtering only by company, role family, or batch.")] = "",
    company: Annotated[str | None, Field(description="Optional company name filter.")] = None,
    role_family: Annotated[str | None, Field(description="Optional normalized role-family filter, such as backend, frontend, data, or embedded.")] = None,
    batch: Annotated[str | None, Field(description="Optional batch or graduation-year filter, for example 2027.")] = None,
    limit: Annotated[int, Field(ge=1, le=50, description="Maximum compact experience cards to return (1–50).")] = 10,
) -> dict:
    """Search stored PICT interview records by keywords and optional filters.

    Returns compact cards and source URLs. Use get_experience with a returned id to
    retrieve full rounds, questions, tips, and comments.
    """
    with _store() as store:
        hits = store.search(query, company, role_family, batch, limit)
    return {"count": len(hits), "experiences": hits,
            "message": "" if hits else "No records found. Call list_companies to see available data."}


@mcp.tool()
def get_experience(
    id: Annotated[str, Field(description="Experience id returned by search_experiences. Provide exactly one of id or url.")] = "",
    url: Annotated[str, Field(description="Canonical PICT interview source URL. Provide exactly one of id or url.")] = "",
    include: Annotated[
        list[Literal["rounds", "questions", "tips", "comments"]] | None,
        Field(description="Optional sections to return. Omit to return the complete stored record.")
    ] = None,
) -> dict:
    """Read one stored interview by id or source URL.

    Exactly one of id or url is required. When include is supplied, only the selected
    rounds, questions, tips, and/or comments are returned.
    """
    if bool(id) == bool(url):
        raise ValueError("Provide exactly one of id or url.")
    with _store() as store:
        record = store.get_experience(experience_id=id or None, url=url or None)
    if not record:
        return {"found": False, "message": "No stored experience matched that id or URL."}
    if include is not None:
        return {
            "found": True, "id": record["id"], "company": record["company"],
            "source_url": record["source_url"],
            **{name: record.get(name) for name in include},
        }
    return {"found": True, "experience": record}


@mcp.tool()
def list_companies(
    min_count: Annotated[int, Field(ge=1, description="Only list companies with at least this many stored experiences.")] = 1,
) -> dict:
    """List companies and exact stored experience counts.

    Use after an empty company search to discover which companies are present locally.
    """
    with _store() as store:
        companies = store.list_companies(min_count)
    return {"count": len(companies), "companies": companies}


@mcp.tool()
def company_overview(
    company: Annotated[str, Field(min_length=1, description="Company name to summarize.")],
    topic: Annotated[str | None, Field(description="Optional case-insensitive filter over questions, tips, and round names/descriptions.")] = None,
) -> dict:
    """Aggregate stored company interviews.

    experience_count is the total stored count. Aggregates use the most recent 50
    records at most; records_analyzed and is_sampled describe that scope.
    """
    with _store() as store:
        return build_overview(store, _required_text(company, "company"), topic)


@mcp.tool()
def compare_companies(
    company_a: Annotated[str, Field(min_length=1, description="First company name.")],
    company_b: Annotated[str, Field(min_length=1, description="Second company name.")],
) -> dict:
    """Compare two companies using stored records.

    Technology comparisons use the top technologies from each company's most recent
    sample of up to 50 records; each overview reports its own sampling scope.
    """
    with _store() as store:
        return build_comparison(
            store, _required_text(company_a, "company_a"), _required_text(company_b, "company_b")
        )


@mcp.tool()
def data_status() -> dict:
    """Report experience count, crawl page counts by status, and last checked timestamp."""
    with _store() as store:
        return store.data_status()


@mcp.tool()
def prepare_for_company(
    company: Annotated[str, Field(min_length=1, description="Company name as it appears in PICT interview records.")],
    role: Annotated[str | None, Field(description="Optional target role, used to narrow local evidence.")] = None,
    focus: Annotated[str | None, Field(description="Optional preparation focus, such as DSA, backend, or system design.")] = None,
    max_experiences: Annotated[int, Field(ge=1, le=8, description="Maximum distinct interview records to include (1–8).")] = 5,
) -> dict:
    """Return deterministic evidence for the client model to summarize. Never invents data.

    Searches the configured SQLite or Postgres store only. Returns aggregated evidence
    plus per-interview context that keeps rounds and questions associated with their source.
    """
    with _store() as store:
        return build_prep_pack(store, _required_text(company, "company"), role, focus, max_experiences)



@mcp.tool()
async def crawl_company(
    company: Annotated[str, Field(min_length=1, description="Company name to discover and refresh in the local PICT interview dataset.")],
    max_pages: Annotated[int, Field(
        ge=1,
        le=20,
        description="Maximum pages to attempt for this company (1–20); also capped by AGENT_CRAWL_MAX_PAGES.",
    )] = 20,
) -> dict:
    """Run one authorized, company-scoped PICT Live refresh and persist parsed experiences.

    This tool reuses the existing CLI ingestion pipeline. It does not bypass the
    PICT_CRAWL_AUTHORIZED gate and never exceeds the configured page cap.
    """
    company_name = _required_text(company, "company")
    if os.getenv("PICT_CRAWL_AUTHORIZED", "").strip().casefold() != "true":
        return {
            "status": "disabled",
            "company": company_name,
            "required_setting": "PICT_CRAWL_AUTHORIZED=true",
            "message": (
                "Company crawling is disabled. Set PICT_CRAWL_AUTHORIZED=true in the local "
                ".env file, then restart the local MCP server."
            ),
        }

    configured_cap = int(getattr(settings, "agent_crawl_max_pages", 20))
    configured_cap = max(1, min(20, configured_cap))
    effective_max_pages = min(max_pages, configured_cap)

    # Reuse the same authorization, discovery, parser, retry, and persistence
    # pipeline used by the CLI rather than implementing a second crawler path.
    from .cli import run_crawl

    stats = await run_crawl(max_pages=effective_max_pages, company=company_name)
    status = "partial" if stats.get("failed", 0) or stats.get("truncated", False) else "completed"
    return {
        "status": status,
        "company": company_name,
        "requested_max_pages": max_pages,
        "effective_max_pages": effective_max_pages,
        **stats,
    }


if __name__ == "__main__":
    if settings.mcp_transport == "http":
        if settings.host not in {"127.0.0.1", "localhost", "::1"} and not settings.mcp_auth_token:
            raise RuntimeError(
                "Refusing to bind the HTTP MCP server to a non-loopback host without MCP_AUTH_TOKEN."
            )
        mcp.run(transport="http", host=settings.host, port=settings.port)
    else:
        mcp.run(transport="stdio")
