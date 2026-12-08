from __future__ import annotations

from collections import Counter

from .store import Store


def company_overview(store: Store, company: str, topic: str | None = None) -> dict:
    total_count = store.count_experiences(company)
    company_records = store.experience_records(company, 50)
    records = company_records
    if topic:
        needle = topic.casefold()
        records = [item for item in records if any(
            needle in value.casefold()
            for value in (
                item.get("questions", []) + item.get("tips", [])
                + [
                    value
                    for round_item in item.get("rounds", [])
                    for value in (round_item.get("round_name", ""), round_item.get("description", ""))
                ]
            )
            if isinstance(value, str)
        )]

    base = {
        "company": company_records[0]["company"] if company_records else company,
        "experience_count": total_count,
        "records_analyzed": len(records),
        "company_records_analyzed": len(company_records),
        "sample_limit": 50,
        "is_sampled": total_count > len(company_records),
        "analysis_scope": "Most recent stored records, up to 50.",
        "topic_filter": topic,
    }
    if not records:
        return {**base, "roles": {}, "average_rounds": None, "top_technologies": [],
                "questions": [], "source_urls": [],
                "message": "No matching experiences found in the analyzed records."}

    roles = Counter(item.get("role") for item in records if item.get("role"))
    technology_counts, technology_names = Counter(), {}
    for item in records:
        seen_in_record = set()
        for technology in item.get("technologies", []):
            if isinstance(technology, str) and technology.strip():
                key = technology.casefold()
                if key not in seen_in_record:
                    seen_in_record.add(key)
                    technology_names.setdefault(key, technology.strip())
        for key in seen_in_record:
            technology_counts[key] += 1

    round_counts = [len(item.get("rounds", [])) for item in records]
    question_values = []
    question_keys = set()
    for item in records:
        candidates = item.get("questions", []) + [
            question
            for round_item in item.get("rounds", [])
            for question in round_item.get("questions", [])
        ]
        for question in candidates:
            if isinstance(question, str) and question.strip() and question.casefold() not in question_keys:
                question_keys.add(question.casefold())
                question_values.append(question.strip())
                if len(question_values) == 30:
                    break
        if len(question_values) == 30:
            break

    return {
        **base,
        "roles": dict(roles.most_common(8)),
        "average_rounds": round(sum(round_counts) / len(round_counts), 2),
        "top_technologies": [technology_names[key] for key, _ in technology_counts.most_common(10)],
        "technology_frequency": [
            {"name": technology_names[key], "experience_count": count}
            for key, count in technology_counts.most_common(10)
        ],
        "questions": question_values,
        "source_urls": list(dict.fromkeys(item["source_url"] for item in records if item.get("source_url"))),
    }


def compare_companies(store: Store, company_a: str, company_b: str) -> dict:
    a, b = company_overview(store, company_a), company_overview(store, company_b)
    left, right = set(a.get("top_technologies", [])), set(b.get("top_technologies", []))
    return {
        "company_a": a, "company_b": b,
        "common_technologies": sorted(left & right),
        "unique_to_a": sorted(left - right), "unique_to_b": sorted(right - left),
    }
