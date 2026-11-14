from __future__ import annotations

from collections import Counter
from typing import Any

from pict_mcp.store import Store


def company_overview(store: Store, company: str, topic: str | None = None) -> dict[str, Any]:
    cards = store.search(company=company, limit=50)
    experiences = [
        store.get_experience(experience_id=card["id"])
        for card in cards
    ]
    records = [item for item in experiences if item]
    if topic:
        needle = topic.casefold()
        records = [
            item for item in records
            if needle in " ".join(
                item.get("questions", []) + item.get("technologies", []) +
                item.get("tips", []) +
                [part for round_data in item.get("rounds", [])
                 for part in [round_data.get("round_name", ""), round_data.get("description", "")]]
            ).casefold()
        ]

    roles = Counter(item.get("role") for item in records if item.get("role"))
    technologies = Counter(
        tech for item in records for tech in item.get("technologies", []) if tech
    )
    round_counts = [
        len(item.get("rounds", [])) for item in records
    ]
    questions = [
        {"question": question, "source_url": item["source_url"]}
        for item in records for question in item.get("questions", [])
        if not topic or topic.casefold() in question.casefold()
    ]
    return {
        "company": records[0]["company"] if records else company,
        "experience_count": len(records),
        "average_rounds": round(sum(round_counts) / len(round_counts), 2) if round_counts else None,
        "roles": [{"role": name, "count": count} for name, count in roles.most_common(10)],
        "top_technologies": [{"technology": name, "count": count} for name, count in technologies.most_common(10)],
        "questions": questions[:50],
        "sources": list(dict.fromkeys(item["source_url"] for item in records)),
        "topic_filter": topic,
    }


def compare_companies(store: Store, company_a: str, company_b: str) -> dict[str, Any]:
    left = company_overview(store, company_a)
    right = company_overview(store, company_b)
    left_topics = {item["technology"] for item in left["top_technologies"]}
    right_topics = {item["technology"] for item in right["top_technologies"]}
    return {
        "company_a": left,
        "company_b": right,
        "common_technologies": sorted(left_topics & right_topics),
        "only_a": sorted(left_topics - right_topics),
        "only_b": sorted(right_topics - left_topics),
        "note": "Statistics describe only the interview experiences currently stored; they are not official hiring criteria.",
    }
