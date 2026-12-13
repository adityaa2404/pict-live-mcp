from __future__ import annotations

import re
from collections import Counter

from .store import Store


def _keywords(value: str | None) -> str:
    return " ".join(re.findall(r"[A-Za-z0-9+#]+", value or "")[:8])


def _text_values(values, limit: int | None = None) -> list[str]:
    cleaned = []
    for value in values or []:
        if isinstance(value, str) and value.strip():
            cleaned.append(value.strip())
        if limit is not None and len(cleaned) >= limit:
            break
    return cleaned


def build_prep_pack(store: Store, company: str, role: str | None = None,
                    focus: str | None = None, max_experiences: int = 5) -> dict:
    """Build a deterministic evidence pack from local SQLite records."""
    try:
        limit = max(1, min(8, int(max_experiences)))
    except (TypeError, ValueError):
        limit = 5
    candidates = (_keywords(" ".join(x for x in (role, focus) if x)), _keywords(role), _keywords(focus), "")
    queries, used = [], set()
    for query in candidates:
        if query.casefold() not in used:
            used.add(query.casefold())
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
            "status": "not_found",
            "company": company,
            "experience_count": 0,
            "closest_companies": store.company_names(5),
            "queries_tried": queries_tried,
            "message": (
                "No locally stored candidate interview experiences were found for this company. "
                "No crawl was started. Continue with clearly labeled role-based preparation guidance; "
                "do not infer company-specific interview stages or questions."
            ),
        }

    roles, batches, rounds, questions, tips, sources, evidence = [], [], [], [], [], [], []
    role_keys, batch_keys, round_index, question_index, tip_index = set(), set(), {}, {}, {}
    technology_counts, technology_names = Counter(), {}

    def add_unique(target, keys, value):
        if isinstance(value, str) and value.strip() and value.casefold() not in keys:
            keys.add(value.casefold())
            target.append(value.strip())

    def add_attributed(target, index, value, source_url, limit_count):
        text = value.strip() if isinstance(value, str) else ""
        if not text:
            return
        key = text.casefold()
        if key not in index:
            if len(target) >= limit_count:
                return
            entry = {"text": text, "source_url": source_url, "source_urls": []}
            if source_url:
                entry["source_urls"].append(source_url)
            index[key] = entry
            target.append(entry)
        elif source_url and source_url not in index[key]["source_urls"]:
            index[key]["source_urls"].append(source_url)

    for record in records:
        add_unique(roles, role_keys, record.get("role"))
        add_unique(batches, batch_keys, record.get("batch"))
        source = record.get("source_url", "")
        if source and source not in sources:
            sources.append(source)

        raw_rounds = record.get("rounds", [])
        record_rounds = []
        for item in raw_rounds:
            name = (item.get("round_name") or "").strip()
            description = item.get("description", "")
            round_questions = _text_values(item.get("questions", []), 10)
            if name:
                key = name.casefold()
                if key not in round_index:
                    entry = {
                        "name": name, "description": description,
                        "source_url": source, "source_urls": [],
                    }
                    round_index[key] = entry
                    rounds.append(entry)
                if source and source not in round_index[key]["source_urls"]:
                    round_index[key]["source_urls"].append(source)
            record_rounds.append({
                "name": name,
                "description": description,
                "questions": round_questions,
            })

        top_questions = _text_values(record.get("questions", []), 10)
        for value in _text_values(record.get("questions", [])) + [
            question
            for item in raw_rounds
            for question in _text_values(item.get("questions", []))
        ]:
            add_attributed(questions, question_index, value, source, 40)

        record_technologies = {}
        for value in _text_values(record.get("technologies", [])):
            record_technologies.setdefault(value.casefold(), value)
        for key, value in record_technologies.items():
            technology_counts[key] += 1
            technology_names.setdefault(key, value)

        for value in _text_values(record.get("tips", [])):
            add_attributed(tips, tip_index, value, source, 15)

        evidence.append({
            "experience_id": record.get("id"),
            "role": record.get("role"),
            "batch": record.get("batch"),
            "date": record.get("published_at") or record.get("date"),
            "source_url": source,
            "rounds": record_rounds,
            "questions": top_questions,
            "technologies": _text_values(record.get("technologies", []), 15),
            "tips": _text_values(record.get("tips", []), 5),
        })

    technology_frequency = [
        {"name": technology_names[key], "experience_count": count}
        for key, count in technology_counts.most_common(15)
    ]
    return {
        "status": "ok",
        "company": company,
        "experience_count": len(records),
        "roles": roles,
        "batches": batches,
        "rounds": rounds,
        "questions": questions,
        "technologies": [item["name"] for item in technology_frequency],
        "technology_frequency": technology_frequency,
        "tips": tips,
        "sources": sources,
        "evidence": evidence,
        "queries_tried": queries_tried,
        "model_instructions": (
            "Write a preparation brief using only this evidence. Cite source URLs beside relevant claims. "
            "Use evidence entries to keep each interview's rounds and questions together. "
            "Distinguish repeated patterns from one-off reports; technology_frequency counts distinct "
            "experiences, not mentions. Do not invent questions, rounds, or company facts. "
            "If evidence is thin, say so."
        ),
    }
