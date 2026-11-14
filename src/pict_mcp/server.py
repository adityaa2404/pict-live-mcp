from __future__ import annotations

import hmac
import logging
import os
import sys
from typing import Any

from fastmcp import FastMCP

from pict_mcp.analytics import company_overview as build_company_overview
from pict_mcp.analytics import compare_companies as build_company_comparison
from pict_mcp.agent.graph import run_prep
from pict_mcp.config import Settings
from pict_mcp.store import Store

logger = logging.getLogger(__name__)


class BearerTokenMiddleware:
    """Small ASGI guard for the optional static token used by a private HTTP deployment."""

    def __init__(self, app, token: str):
        self.app = app
        self.token = token.encode("utf-8")

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = dict(scope.get("headers", []))
        supplied = headers.get(b"authorization", b"")
        expected = b"Bearer " + self.token
        if not hmac.compare_digest(supplied, expected):
            body = b'{"error":"unauthorized"}'
            await send({
                "type": "http.response.start",
                "status": 401,
                "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())],
            })
            await send({"type": "http.response.body", "body": body})
            return
        await self.app(scope, receive, send)


def create_server(store: Store, settings: Settings) -> FastMCP:
    mcp = FastMCP(
        "PICT Interview Agent",
        instructions=(
            "Search PICT interview experiences. Use search_experiences first, then get_experience "
            "for full details. Use prepare_for_company for a complete source-grounded prep brief. "
            "Missing values are null, never guessed. Interview experiences are individual reports, "
            "not official company hiring criteria."
        ),
    )

    @mcp.tool()
    def search_experiences(
        query: str = "",
        company: str | None = None,
        role_family: str | None = None,
        batch: str | None = None,
        limit: int = 10,
    ) -> dict[str, Any]:
        """Search stored PICT interview experiences by words or company, role family and batch.

        Returns compact result cards with source URLs. Call get_experience with a returned id
        when round details, questions, tips or comments are required. If no results are found,
        call list_companies to see which companies are present in the local database.
        """
        results = store.search(query, company, role_family, batch, limit)
        return {
            "count": len(results),
            "results": results,
            "message": "" if results else "No matching experiences are stored. Try list_companies or run the crawl CLI.",
        }

    @mcp.tool()
    def get_experience(
        id: str | None = None,
        url: str | None = None,
        include: list[str] | None = None,
    ) -> dict[str, Any]:
        """Retrieve one complete stored interview experience by id or source URL.

        Search first and pass a returned id where possible. The optional include list can limit
        the response to rounds, questions, tips and/or comments while retaining identifying
        metadata and the original source URL. This tool reads SQLite and does not fetch the web.
        """
        record = store.get_experience(experience_id=id, url=url)
        if not record:
            return {"error": "Experience not found. Search first or crawl the source with the CLI."}
        if include is None:
            return record
        allowed = {"rounds", "questions", "tips", "comments"}
        invalid = set(include) - allowed
        if invalid:
            return {"error": f"Unsupported include fields: {sorted(invalid)}", "allowed": sorted(allowed)}
        metadata = {
            key: record.get(key)
            for key in ("id", "source_url", "company", "role", "batch", "branch", "date")
        }
        return {**metadata, **{key: record.get(key) for key in include}}

    @mcp.tool()
    def list_companies(min_count: int = 1) -> dict[str, Any]:
        """List companies represented in the local database with experience counts.

        Use this before guessing company spelling. Returns observed company labels and counts.
        """
        companies = store.list_companies(min_count=min_count)
        return {"count": len(companies), "companies": companies}

    @mcp.tool()
    def company_overview(company: str, topic: str | None = None) -> dict[str, Any]:
        """Summarize stored interviews for one company, optionally filtering evidence by topic.

        Returns experience counts, roles, average rounds, common technologies, relevant
        questions and source URLs. All metrics describe only the records currently stored.
        """
        return build_company_overview(store, company, topic)

    @mcp.tool()
    def compare_companies(company_a: str, company_b: str) -> dict[str, Any]:
        """Compare two companies using only the interview experiences stored locally.

        Returns counts, average rounds, roles, technologies, common topics and sources.
        Differences in sample size should be considered before drawing conclusions.
        """
        return build_company_comparison(store, company_a, company_b)

    @mcp.tool()
    def data_status() -> dict[str, Any]:
        """Report the local SQLite experience count, page states and most recent crawl time.

        This tool does not start a crawl. Run 'python -m pict_mcp.cli crawl' separately to ingest pages.
        """
        return store.summary()

    @mcp.tool()
    async def prepare_for_company(
        company: str,
        role: str | None = None,
        focus: str | None = None,
    ) -> dict[str, Any]:
        """Prepare a campus interview brief for one company using a bounded LangGraph agent.

        The agent searches local evidence, grades coverage, broadens the query when useful,
        and may perform at most one targeted crawl (20 pages/60 seconds by default). Returns
        a trace and source URLs. If evidence is absent, it says so instead of inventing details.
        """
        return await run_prep(store, settings, company, role, focus)

    return mcp


def main() -> None:
    settings = Settings.from_env()
    settings.ensure_data_dir()
    logging.basicConfig(level=logging.INFO, stream=sys.stderr, format="%(levelname)s %(message)s")
    store = Store(settings.db_path)
    mcp = create_server(store, settings)
    try:
        if settings.mcp_transport == "stdio":
            mcp.run(transport="stdio")
        elif settings.mcp_transport in {"http", "streamable-http"}:
            if not settings.mcp_auth_token:
                raise RuntimeError("Set MCP_AUTH_TOKEN before exposing the HTTP transport.")
            try:
                import uvicorn
            except ImportError as exc:
                raise RuntimeError("Install uvicorn to serve HTTP transport.") from exc
            app = BearerTokenMiddleware(mcp.http_app(), settings.mcp_auth_token)
            uvicorn.run(app, host=settings.host, port=settings.port)
        else:
            raise ValueError("MCP_TRANSPORT must be 'stdio' or 'http'.")
    finally:
        store.close()


if __name__ == "__main__":
    main()
