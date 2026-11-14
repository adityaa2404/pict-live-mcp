from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path

import yaml

from pict_mcp.agent.graph import prepare_for_company
from pict_mcp.config import settings
from pict_mcp.store import Store


async def run(questions_path: Path) -> dict:
    questions = yaml.safe_load(questions_path.read_text(encoding="utf-8")) or []
    results, baseline_hits = [], 0
    with Store(settings.db_path) as store:
        for case in questions:
            query = " ".join(value for value in (case.get("role"), case.get("focus")) if value)
            baseline = store.search(query=query, company=case["company"], limit=20)
            baseline_hits += int(bool(baseline))
            result = await prepare_for_company(store, case["company"], case.get("role"), case.get("focus"))
            brief = result.get("brief", {})
            sources = brief.get("sources", [])
            corpus = " ".join(
                [brief.get("summary", "")] + brief.get("rounds", [])
                + brief.get("frequent_questions", []) + brief.get("topics", []) + brief.get("tips", [])
            ).casefold()
            expected_missing = case.get("expect") == "give_up"
            terms = case.get("must_mention_any", [])
            passed = not sources if expected_missing else (
                bool(sources)
                and len(sources) >= case.get("min_sources", 1)
                and (not terms or any(term.casefold() in corpus for term in terms))
            )
            results.append({
                "ask": case["ask"], "passed": bool(passed), "sources": len(sources),
                "steps": len(result.get("trace", [])),
                "needed_crawl": any("crawl" in step.casefold() for step in result.get("trace", [])),
            })
    total = len(questions)
    return {
        "questions": total,
        "plain_search_hit_rate": round(baseline_hits / total, 3) if total else 0,
        "agent_hit_rate": round(sum(row["passed"] for row in results) / total, 3) if total else 0,
        "average_sources": round(sum(row["sources"] for row in results) / total, 2) if total else 0,
        "average_steps": round(sum(row["steps"] for row in results) / total, 2) if total else 0,
        "questions_needing_crawl": sum(row["needed_crawl"] for row in results),
        "results": results,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--questions", type=Path, default=Path("eval/questions.yaml"))
    args = parser.parse_args()
    print(json.dumps(asyncio.run(run(args.questions)), indent=2))


if __name__ == "__main__":
    main()
