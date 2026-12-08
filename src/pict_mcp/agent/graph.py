from __future__ import annotations

import asyncio
import uuid
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field

from ..config import settings
from ..crawler import Crawler
from ..discovery import discover_company
from ..ingest import crawl
from ..parser import InterviewParser
from ..store import Store, slugify
from .checkpointing import checkpoint_config, open_sqlite_checkpointer
from .llm import get_chat_model


class PrepState(TypedDict, total=False):
    company: str
    role: str | None
    focus: str | None
    queries: list[str]
    hits: list[dict]
    attempts: int
    crawled: bool
    verdict: str
    trace: list[str]
    brief: dict


class Brief(BaseModel):
    summary: str
    rounds: list[str] = Field(default_factory=list)
    frequent_questions: list[str] = Field(default_factory=list)
    topics: list[str] = Field(default_factory=list)
    tips: list[str] = Field(default_factory=list)
    sources: list[str] = Field(default_factory=list)


def grade_state(state: PrepState) -> str:
    count, attempts = len(state.get("hits", [])), state.get("attempts", 0)
    if count >= 3:
        return "enough"
    if count and attempts < 3:
        return "retry"
    if not count and not state.get("crawled", False):
        return "crawl"
    if count:
        return "enough"
    return "retry" if attempts < 3 else "give_up"


def rewrite_query(role: str | None, focus: str | None, attempt: int) -> str:
    if attempt <= 1 and role:
        return role
    if attempt <= 2 and focus:
        return focus
    return ""


def build_prep_graph(store: Store):
    def plan(state: PrepState) -> dict:
        query = " ".join(value for value in (state.get("role"), state.get("focus")) if value)
        return {
            "queries": [query], "hits": [], "attempts": 0, "crawled": False,
            "trace": [f"Planned a company search for {state['company']}."],
        }

    def retrieve(state: PrepState) -> dict:
        query = state.get("queries", [""])[-1]
        matches = store.search(query=query, company=state["company"], limit=20)
        merged = {item["id"]: item for item in state.get("hits", [])}
        merged.update({item["id"]: item for item in matches})
        attempt = state.get("attempts", 0) + 1
        return {
            "hits": list(merged.values()), "attempts": attempt,
            "trace": state.get("trace", []) + [f"Retrieval attempt {attempt}: {len(matches)} hit(s)."],
        }

    def grade(state: PrepState) -> dict:
        verdict = grade_state(state)
        return {"verdict": verdict, "trace": state.get("trace", []) + [f"Evidence grade: {verdict}."]}

    def rewrite(state: PrepState) -> dict:
        query = rewrite_query(state.get("role"), state.get("focus"), state.get("attempts", 0))
        if query in state.get("queries", []):
            query = ""
        return {"queries": state.get("queries", []) + [query],
                "trace": state.get("trace", []) + ["Broadened the retrieval query."]}

    async def crawl_company_node(state: PrepState) -> dict:
        async def run_bounded():
            async with Crawler(
                settings.pict_base_url, settings.crawl_user_agent,
                settings.crawl_concurrency, settings.crawl_min_delay_seconds,
                settings.crawl_timeout_ms,
            ) as crawler:
                discovered = await discover_company(crawler, settings.pict_base_url, state["company"])
                return await crawl(
                    store, crawler, InterviewParser(), discovered.urls,
                    max_pages=settings.agent_crawl_max_pages, company=state["company"],
                    revisit_hours=0,
                )
        try:
            result = await asyncio.wait_for(run_bounded(), timeout=settings.agent_crawl_timeout_seconds)
            message = f"Company crawl attempted {result['attempted']} page(s), parsed {result['parsed']}."
        except Exception as exc:
            message = f"Company crawl stopped: {type(exc).__name__}: {exc}"
        return {"crawled": True, "trace": state.get("trace", []) + [message]}

    def give_up(state: PrepState) -> dict:
        return {
            "brief": {
                "summary": f"No stored interview experiences were found for {state['company']}.",
                "rounds": [], "frequent_questions": [], "topics": [], "tips": [],
                "sources": [], "closest_companies": store.company_names(5),
            },
            "trace": state.get("trace", []) + ["Stopped without inventing company-specific details."],
        }

    async def synthesize(state: PrepState) -> dict:
        records = [store.get_experience(experience_id=item["id"]) for item in state.get("hits", [])[:6]]
        records = [item for item in records if item]
        allowed_sources = {item["source_url"] for item in records}
        model = get_chat_model()
        if model and records:
            response = await model.with_structured_output(Brief).ainvoke([
                ("system", "Prepare a campus interview brief using only the supplied PICT records. "
                 "Never invent missing facts or questions. Include only source URLs present in the records."),
                ("human", str({"company": state["company"], "role": state.get("role"),
                               "focus": state.get("focus"), "records": records})),
            ])
            brief = response.model_dump() if hasattr(response, "model_dump") else dict(response)
            brief["sources"] = [url for url in brief.get("sources", []) if url in allowed_sources]
        else:
            rounds, questions, topics, tips = [], [], [], []
            for record in records:
                rounds.extend(
                    f"{round_data.get('round_name')}: {round_data.get('description', '')}".strip()
                    for round_data in record.get("rounds", [])
                )
                questions.extend(record.get("questions", []))
                topics.extend(record.get("technologies", []))
                tips.extend(record.get("tips", []))
            brief = {
                "summary": f"Found {len(records)} stored PICT experience(s) for {state['company']}. "
                           "This is grouped observed evidence, not a prediction.",
                "rounds": list(dict.fromkeys(rounds))[:20],
                "frequent_questions": list(dict.fromkeys(questions))[:25],
                "topics": list(dict.fromkeys(topics))[:20],
                "tips": list(dict.fromkeys(tips))[:20],
                "sources": [item["source_url"] for item in records], "mode": "evidence_only",
            }
        return {"brief": brief,
                "trace": state.get("trace", []) + [f"Synthesized from {len(records)} full record(s)."]}

    builder = StateGraph(PrepState)
    for name, node in (
        ("plan", plan), ("retrieve", retrieve), ("grade", grade), ("rewrite", rewrite),
        ("crawl_company", crawl_company_node), ("synthesize", synthesize), ("give_up", give_up),
    ):
        builder.add_node(name, node)
    builder.add_edge(START, "plan")
    builder.add_edge("plan", "retrieve")
    builder.add_edge("retrieve", "grade")
    builder.add_conditional_edges(
        "grade", lambda state: state.get("verdict", "give_up"),
        {"enough": "synthesize", "retry": "rewrite", "crawl": "crawl_company", "give_up": "give_up"},
    )
    builder.add_edge("rewrite", "retrieve")
    builder.add_edge("crawl_company", "retrieve")
    builder.add_edge("synthesize", END)
    builder.add_edge("give_up", END)
    return builder


async def prepare_for_company(store: Store, company: str, role: str | None = None,
                              focus: str | None = None) -> dict[str, Any]:
    """Run a bounded preparation agent with a durable SQLite checkpoint."""
    builder = build_prep_graph(store)
    thread_id = f"prep:{slugify(company)}:{uuid.uuid4().hex[:12]}"
    async with open_sqlite_checkpointer(settings.db_path + ".checkpoints") as saver:
        graph = builder.compile(checkpointer=saver)
        result = await graph.ainvoke(
            {"company": company, "role": role, "focus": focus},
            config=checkpoint_config(thread_id),
        )
    return {"company": company, "brief": result.get("brief", {}), "trace": result.get("trace", [])}
