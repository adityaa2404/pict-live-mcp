from __future__ import annotations

from collections import Counter

from .store import Store


def company_overview(store: Store, company: str, topic: str | None = None) -> dict:
    records = store.experience_records(company, 50)
    if topic:
        needle = topic.casefold()
        records = [item for item in records if any(
            needle in value.casefold()
            for value in item.get("questions", []) + item.get("tips", [])
            + [r.get("description", "") for r in item.get("rounds", [])]
        )]
    if not records:
        return {"company": company, "experience_count": 0, "message": "No matching experiences found."}
    roles = Counter(item.get("role") for item in records if item.get("role"))
    technologies = Counter(t for item in records for t in item.get("technologies", []))
    round_counts = [len(item.get("rounds", [])) for item in records]
    questions = [q for item in records for q in item.get("questions", [])]
    return {
        "company": records[0]["company"], "experience_count": len(records),
        "roles": dict(roles.most_common(8)),
        "average_rounds": round(sum(round_counts) / len(round_counts), 2),
        "top_technologies": [key for key, _ in technologies.most_common(10)],
        "questions": questions[:30], "source_urls": [item["source_url"] for item in records],
        "topic_filter": topic,
    }


def compare_companies(store: Store, company_a: str, company_b: str) -> dict:
    a, b = company_overview(store, company_a), company_overview(store, company_b)
    left, right = set(a.get("top_technologies", [])), set(b.get("top_technologies", []))
    return {
        "company_a": a, "company_b": b,
        "common_technologies": sorted(left & right),
        "unique_to_a": sorted(left - right), "unique_to_b": sorted(right - left),
    }
