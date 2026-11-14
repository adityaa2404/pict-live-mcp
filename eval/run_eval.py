from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path
from typing import Any

import yaml

from pict_mcp.agent.graph import run_prep
from pict_mcp.config import Settings
from pict_mcp.store import Store


def score(item: dict[str, Any], result: dict[str, Any], store: Store) -> bool:
    brief = result.get("brief", {})
    sources = result.get("sources", [])
    records = [store.get_experience(url=url) for url in sources]
    records = [record for record in records if record]

    if item.get("expect") == "give_up":
        return not sources and "no stored interview" in brief.get("summary", "").casefold()
    if len(sources) < int(item.get("min_sources", 1)):
        return False

    required_company = item.get("must_include_company")
    if required_company:
        expected = required_company.casefold()
        if not any(expected in (record.get("company") or "").casefold() for record in records):
            return False

    required_any = [value.casefold() for value in item.get("must_mention_any", [])]
    evidence_text = json.dumps(records, ensure_ascii=False).casefold()
    return not required_any or any(value in evidence_text for value in required_any)


async def evaluate(
    items: list[dict[str, Any]],
    settings: Settings,
    store: Store,
    allow_crawl: bool,
) -> dict:
    rows = []
    for item in items:
        company = item["company"]
        plain_cards = store.search(
            query=item.get("search_query", ""),
            company=company,
            limit=20,
        )
        plain_sources = [card["url"] for card in plain_cards]
        plain_result = {
            "sources": plain_sources,
            "brief": {
                "summary": (
                    "No stored interview experiences were found."
                    if not plain_sources else "Plain FTS5 retrieval."
                )
            },
        }
        result = await run_prep(
            store,
            settings,
            company,
            item.get("role"),
            item.get("focus"),
            allow_crawl=allow_crawl,
        )
        rows.append({
            "ask": item["ask"],
            "plain_search_sources": len(plain_sources),
            "agent_sources": len(result.get("sources", [])),
            "plain_search_passed": score(item, plain_result, store),
            "agent_passed": score(item, result, store),
            "agent_steps": len(result.get("trace", [])),
            "crawl_needed": bool(result.get("crawled")),
            "sources": result.get("sources", []),
            "trace": result.get("trace", []),
        })

    total = len(rows)
    return {
        "questions": total,
        "plain_search_hit_rate": round(sum(row["plain_search_passed"] for row in rows) / total, 3) if total else 0,
        "agent_hit_rate": round(sum(row["agent_passed"] for row in rows) / total, 3) if total else 0,
        "average_sources": round(sum(row["agent_sources"] for row in rows) / total, 2) if total else 0,
        "average_steps": round(sum(row["agent_steps"] for row in rows) / total, 2) if total else 0,
        "questions_needing_crawl": sum(row["crawl_needed"] for row in rows),
        "results": rows,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate plain retrieval against the LangGraph prep agent.")
    parser.add_argument("--no-crawl", action="store_true", help="Evaluate stored data only; never access pict.live.")
    parser.add_argument("--questions", default="eval/questions.yaml")
    parser.add_argument("--output", default="reports/eval.json")
    args = parser.parse_args()

    settings = Settings.from_env()
    items = yaml.safe_load(Path(args.questions).read_text(encoding="utf-8")) or []
    store = Store(settings.db_path)
    try:
        report = asyncio.run(evaluate(items, settings, store, allow_crawl=not args.no_crawl))
    finally:
        store.close()

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    summary = {key: value for key, value in report.items() if key != "results"}
    print(json.dumps(summary, indent=2))
    print(f"Detailed report: {output}")


if __name__ == "__main__":
    main()
