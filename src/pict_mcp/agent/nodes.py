from __future__ import annotations

import asyncio
import json
from typing import Any, Awaitable, Callable

from pict_mcp.agent.brief import Brief, evidence_brief, evidence_record
from pict_mcp.agent.state import PrepState
from pict_mcp.store import Store, classify_role

CrawlCallback = Callable[[str], Awaitable[dict[str, Any]]]


def _merge_hits(existing: list[dict], incoming: list[dict]) -> list[dict]:
    merged = {item["id"]: item for item in existing}
    merged.update({item["id"]: item for item in incoming})
    return list(merged.values())


def create_nodes(store: Store, crawl_company: CrawlCallback | None, model: Any) -> dict:
    async def plan(state: PrepState) -> dict:
        parts = [state.get("role") or "", state.get("focus") or ""]
        initial = " ".join(part.strip() for part in parts if part.strip())
        return {
            "queries": [initial], "hits": [], "attempts": 0, "crawled": False,
            "trace": [f"Planned an initial search for {state['company']}."],
        }

    async def retrieve(state: PrepState) -> dict:
        query = state.get("queries", [""])[-1]
        found = store.search(
            query=query,
            company=state["company"],
            role_family=classify_role(state.get("role")),
            limit=20,
        )
        combined = _merge_hits(state.get("hits", []), found)
        attempt = state.get("attempts", 0) + 1
        return {
            "hits": combined,
            "attempts": attempt,
            "trace": state.get("trace", []) + [
                f"Retrieval {attempt}: query={query or '[company only]'}, "
                f"new_hits={len(found)}, unique_hits={len(combined)}."
            ],
        }

    def grade(state: PrepState) -> dict:
        count, attempts = len(state.get("hits", [])), state.get("attempts", 0)
        if count >= 3:
            verdict = "enough"
        elif count and attempts < 3:
            verdict = "retry"
        elif not count and not state.get("crawled") and state.get("allow_crawl", True):
            verdict = "crawl"
        elif count:
            verdict = "enough"
        else:
            verdict = "give_up"
        return {
            "verdict": verdict,
            "trace": state.get("trace", []) + [f"Evidence grade: {verdict} ({count} unique experience(s))."],
        }

    async def rewrite(state: PrepState) -> dict:
        queries = list(state.get("queries", []))
        role = (state.get("role") or "").casefold()
        focus = (state.get("focus") or "").strip()
        synonyms = {
            "sde": "software engineer", "backend": "software developer",
            "frontend": "software developer", "full stack": "software engineer",
            "data analyst": "data",
        }
        candidate = focus if state.get("attempts", 0) == 1 and focus else (
            synonyms.get(role, role) if state.get("attempts", 0) == 1 and role else ""
        )
        if candidate in queries:
            candidate = ""
        queries.append(candidate)
        return {
            "queries": queries,
            "trace": state.get("trace", []) + [f"Broadened retrieval to {candidate or '[company only]'}."],
        }

    async def bounded_crawl(state: PrepState) -> dict:
        result = {"error": "Targeted crawl is unavailable in this graph instance."}
        if crawl_company:
            try:
                result = await crawl_company(state["company"])
            except (asyncio.TimeoutError, TimeoutError):
                result = {"error": "Targeted crawl reached its time limit."}
            except Exception as exc:
                result = {"error": str(exc)}
        message = (
            f"Ran the one-company bounded crawl: {result.get('records_extracted', 0)} record(s) extracted."
            if not result.get("error") else f"Targeted crawl could not complete: {result['error']}"
        )
        return {"crawled": True, "trace": state.get("trace", []) + [message]}

    async def synthesize(state: PrepState) -> dict:
        records = [
            evidence_record(record)
            for hit in state.get("hits", [])[:6]
            if (record := store.get_experience(experience_id=hit["id"]))
        ]
        fallback = evidence_brief(records)
        brief = fallback
        if model and records:
            try:
                structured = model.with_structured_output(Brief)
                prompt = (
                    "Prepare an interview study brief using only this evidence JSON. "
                    "Do not add questions, rounds, technologies, or claims absent from evidence. "
                    "Keep uncertainty explicit. Use source URLs exactly as supplied.\n\n"
                    + json.dumps(records, ensure_ascii=False)
                )
                generated = await structured.ainvoke(prompt)
                brief = generated.model_dump() if isinstance(generated, Brief) else dict(generated)
                brief["sources"] = fallback["sources"]
            except Exception:
                brief = fallback
        return {
            "brief": brief,
            "trace": state.get("trace", []) + [f"Synthesized a source-grounded brief from {len(records)} full experience(s)."],
        }

    async def give_up(state: PrepState) -> dict:
        nearby = store.list_companies(min_count=1, limit=5)
        return {
            "brief": {
                "summary": f"No stored interview experiences were found for {state['company']}.",
                "rounds": [], "frequent_questions": [], "topics": [], "tips": [],
                "sources": [], "closest_companies": [item["company"] for item in nearby],
            },
            "trace": state.get("trace", []) + ["Stopped without inventing company-specific information."],
        }

    return {
        "plan": plan, "retrieve": retrieve, "grade": grade, "rewrite": rewrite,
        "crawl_company": bounded_crawl, "synthesize": synthesize, "give_up": give_up,
    }
