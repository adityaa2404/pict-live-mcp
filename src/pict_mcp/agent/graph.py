from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any

from langgraph.graph import END, START, StateGraph

from pict_mcp.agent.checkpointing import checkpoint_config, open_sqlite_checkpointer
from pict_mcp.agent.llm import get_chat_model
from pict_mcp.agent.nodes import CrawlCallback, create_nodes
from pict_mcp.agent.state import PrepState
from pict_mcp.config import Settings
from pict_mcp.crawler import Crawler
from pict_mcp.discovery import discover_company
from pict_mcp.ingest import crawl
from pict_mcp.parser import Parser
from pict_mcp.seen import create_seen_store
from pict_mcp.store import Store, slugify


def build_prep_graph(
    store: Store,
    crawl_company: CrawlCallback | None = None,
    model: Any = None,
    checkpointer: Any = None,
):
    """Build the bounded plan/retrieve/grade/rewrite/crawl/synthesize agent graph."""
    nodes = create_nodes(store, crawl_company, model)
    builder = StateGraph(PrepState)
    for name, node in nodes.items():
        builder.add_node(name, node)
    builder.add_edge(START, "plan")
    builder.add_edge("plan", "retrieve")
    builder.add_edge("retrieve", "grade")
    builder.add_conditional_edges(
        "grade",
        lambda state: state["verdict"],
        {"enough": "synthesize", "retry": "rewrite", "crawl": "crawl_company", "give_up": "give_up"},
    )
    builder.add_edge("rewrite", "retrieve")
    builder.add_edge("crawl_company", "retrieve")
    builder.add_edge("synthesize", END)
    builder.add_edge("give_up", END)
    return builder.compile(checkpointer=checkpointer) if checkpointer else builder.compile()


async def run_prep(
    store: Store,
    settings: Settings,
    company: str,
    role: str | None = None,
    focus: str | None = None,
    allow_crawl: bool = True,
) -> dict[str, Any]:
    """Run at most 3 searches and one company-specific crawl within the configured time cap."""

    async def crawl_one_company(name: str) -> dict[str, Any]:
        async def operation() -> dict[str, Any]:
            async with Crawler(settings) as crawler:
                found = await discover_company(crawler, settings.pict_base_url, name)
                if not found["urls"]:
                    return {
                        "error": found.get("error") or f"No experiences discovered for {name!r}.",
                        "known_companies": found["known_companies"],
                        "discovery_errors": found["errors"],
                    }
                return await crawl(
                    store, crawler, Parser(), found["urls"],
                    max_pages=settings.agent_crawl_max_pages,
                    company=found["company"], settings=settings,
                    seen_store=create_seen_store(store, settings.redis_url),
                )

        return await asyncio.wait_for(
            operation(), timeout=settings.agent_crawl_timeout_seconds
        )

    model = get_chat_model(settings)
    async with open_sqlite_checkpointer(settings.checkpoint_db_path) as saver:
        graph = build_prep_graph(store, crawl_one_company, model, saver)
        thread_id = f"prep:{slugify(company)}:{datetime.now(timezone.utc).timestamp():.0f}"
        result = await graph.ainvoke(
            {"company": company, "role": role, "focus": focus, "allow_crawl": allow_crawl},
            config=checkpoint_config(thread_id),
        )
    return {
        "company": company, "role": role, "brief": result.get("brief", {}),
        "trace": result.get("trace", []), "attempts": result.get("attempts", 0),
        "crawled": result.get("crawled", False),
        "sources": result.get("brief", {}).get("sources", []),
    }
