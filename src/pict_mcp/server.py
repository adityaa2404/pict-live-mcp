from __future__ import annotations

from fastmcp import FastMCP

from .agent.graph import prepare_for_company as run_prep_agent
from .analytics import company_overview as build_overview, compare_companies as build_comparison
from .config import settings
from .store import Store


def _build_server() -> FastMCP:
    options = {
        "name": "PICT Interview Agent",
        "instructions": (
            "Search stored PICT interview experiences. Use search_experiences first, then "
            "get_experience for full details. Use prepare_for_company for a source-grounded prep brief. "
            "Missing values are null, never guessed."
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


def _store() -> Store:
    return Store(settings.db_path)


@mcp.tool()
def search_experiences(query: str = "", company: str | None = None,
                       role_family: str | None = None, batch: str | None = None,
                       limit: int = 10) -> dict:
    """Search local PICT interview records by keywords and filters.

    Start here to find compact experience cards and source URLs, then call get_experience
    with an id to retrieve full rounds, questions, tips, and comments.
    """
    with _store() as store:
        hits = store.search(query, company, role_family, batch, limit)
    return {"count": len(hits), "experiences": hits,
            "message": "" if hits else "No records found. Call list_companies to see available data."}


@mcp.tool()
def get_experience(id: str = "", url: str = "", include: list[str] | None = None) -> dict:
    """Read a stored full interview record by id or canonical source URL.

    Use the id or URL from search_experiences. Optionally select rounds, questions, tips,
    and comments; without include the complete stored record is returned.
    """
    with _store() as store:
        record = store.get_experience(experience_id=id or None, url=url or None)
    if not record:
        return {"found": False, "message": "No stored experience matched that id or URL."}
    if include is not None:
        allowed = {"rounds", "questions", "tips", "comments"}
        return {
            "found": True, "id": record["id"], "company": record["company"],
            "source_url": record["source_url"],
            **{name: record.get(name) for name in include if name in allowed},
        }
    return {"found": True, "experience": record}


@mcp.tool()
def list_companies(min_count: int = 1) -> dict:
    """List companies and their stored experience counts.

    Use after an empty company search to discover which companies are present locally.
    """
    with _store() as store:
        companies = store.list_companies(min_count)
    return {"count": len(companies), "companies": companies}


@mcp.tool()
def company_overview(company: str, topic: str | None = None) -> dict:
    """Aggregate stored experience counts, roles, average rounds, technologies, questions, and sources.

    Optionally filter records to a topic appearing in the interview's questions, rounds, or tips.
    """
    with _store() as store:
        return build_overview(store, company, topic)


@mcp.tool()
def compare_companies(company_a: str, company_b: str) -> dict:
    """Compare two companies using stored PICT records, including common and unique technologies."""
    with _store() as store:
        return build_comparison(store, company_a, company_b)


@mcp.tool()
def data_status() -> dict:
    """Report local experience count, crawl page counts by status, and last checked timestamp."""
    with _store() as store:
        return store.data_status()


@mcp.tool()
async def prepare_for_company(company: str, role: str | None = None,
                              focus: str | None = None) -> dict:
    """Prepare a campus interview brief from PICT evidence using a bounded LangGraph agent.

    The agent searches, grades evidence, rewrites its query, and may crawl only the selected
    company's pages once with page/time caps. The result includes evidence and source URLs plus
    a trace of the steps taken. It reports honestly when no evidence exists.
    """
    with _store() as store:
        return await run_prep_agent(store, company, role, focus)


if __name__ == "__main__":
    if settings.mcp_transport == "http":
        if settings.host not in {"127.0.0.1", "localhost", "::1"} and not settings.mcp_auth_token:
            raise RuntimeError(
                "Refusing to bind the HTTP MCP server to a non-loopback host without MCP_AUTH_TOKEN."
            )
        mcp.run(transport="http", host=settings.host, port=settings.port)
    else:
        mcp.run(transport="stdio")
