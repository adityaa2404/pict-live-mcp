from __future__ import annotations

import re
from collections import Counter

from .store import Store


def _keywords(value: str | None) -> str:
    return " ".join(re.findall(r"[A-Za-z0-9+#]+", value or "")[:8])


def build_prep_pack(store: Store, company: str, role: str | None = None,
                    focus: str | None = None, max_experiences: int = 5) -> dict:
    """Build a deterministic, source-linked evidence pack from local SQLite records."""
    try:
        limit = max(1, min(8, int(max_experiences)))
    except (TypeError, ValueError):
        limit = 5

    combined = _keywords(" ".join(part for part in (role, focus) if part))
    candidates = (combined, _keywords(role), _keywords(focus), "")
    queries, seen_queries = [], set()
    for query in candidates:
        key = query.casefold()
        if key not in seen_queries:
            seen_queries.add(key)
            queries.append(query)

    hits, queries_tried = {}, []
    for query in queries:
        matches = store.search(query=query, company=company, limit=20)
        queries_tried.append({"query": query, "hit_count": len(matches)})
        for hit in matches:
            if hit.get("id"):
                hits.setdefault(hit["id"], hit)
        if len(hits) >= limit:
            break

    records = [record for hit in list(hits.values())[:limit]
               if (record := store.get_experience(experience_id=hit["id"]))]
    if not records:
        return {
            "status": "not_found", "company": company,
            "closest_companies": store.company_names(5),
            "queries_tried": queries_tried,
            "next_step": f'Run: python -m pict_mcp.cli crawl-company "{company}"',
        }

    roles, batches, rounds, questions, tips, sources = [], [], [], [], [], []
    role_keys, batch_keys, round_keys, question_keys, tip_keys = set(), set(), set(), set(), set()
    tech_counts, tech_names = Counter(), {}
    for record in records:
        for value, target, keys in (
            (record.get("role"), roles, role_keys),
            (record.get("batch"), batches, batch_keys),
        ):
            if value and value.strip() and value.casefold() not in keys:
                keys.add(value.casefold())
                target.append(value)
        source = record.get("source_url", "")
        if source and source not in sources:
            sources.append(source)
        for item in record.get("rounds", []):
            name = (item.get("round_name") or "").strip()
            key = name.casefold()
            if name and key not in round_keys:
                round_keys.add(key)
                rounds.append({"name": name, "description": item.get("description", ""),
                               "source_url": source})
        question_items = list(record.get("questions", []))
        question_items.extend(q for item in record.get("rounds", []) for q in item.get("questions", []))
        for value in question_items:
            text = (value or "").strip()
            key = text.casefold()
            if text and key not in question_keys and len(questions) < 40:
                question_keys.add(key)
                questions.append({"text": text, "source_url": source})
        for value in record.get("technologies", []):
            name = (value or "").strip()
            if name:
                key = name.casefold()
                tech_counts[key] += 1
                tech_names.setdefault(key, name)
        for value in record.get("tips", []):
            text = (value or "").strip()
            key = text.casefold()
            if text and key not in tip_keys and len(tips) < 15:
                tip_keys.add(key)
                tips.append({"text": text, "source_url": source})

    return {
        "status": "ok", "company": company, "experience_count": len(records),
        "roles": roles, "batches": batches, "rounds": rounds, "questions": questions,
        "technologies": [tech_names[key] for key, _ in tech_counts.most_common(15)],
        "tips": tips, "sources": sources, "queries_tried": queries_tried,
        "model_instructions": (
            "Write a prep brief using only this evidence. Cite source URLs. "
            "Do not invent questions. If evidence is thin, say so."
        ),
    }
