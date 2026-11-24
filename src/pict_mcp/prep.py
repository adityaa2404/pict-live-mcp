from __future__ import annotations

import re
from collections import Counter

from .store import Store


def _keywords(value: str | None) -> str:
    return " ".join(re.findall(r"[A-Za-z0-9+#]+", value or "")[:8])


def build_prep_pack(store: Store, company: str, role: str | None = None,
                    focus: str | None = None, max_experiences: int = 5) -> dict:
    """Build a deterministic evidence pack from local SQLite records."""
    try:
        limit = max(1, min(8, int(max_experiences)))
    except (TypeError, ValueError):
        limit = 5
    candidates = (_keywords(" ".join(x for x in (role, focus) if x)),
                  _keywords(role), _keywords(focus), "")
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
    records = [r for h in list(hits.values())[:limit]
               if (r := store.get_experience(experience_id=h["id"]))]
    if not records:
        return {"status": "not_found", "company": company,
                "closest_companies": store.company_names(5), "queries_tried": queries_tried,
                "next_step": f'Run: python -m pict_mcp.cli crawl-company "{company}"'}

    roles, batches, rounds, questions, tips, sources = [], [], [], [], [], []
    role_keys, batch_keys, round_keys, question_keys, tip_keys = (set() for _ in range(5))
    tech_counts, tech_names = Counter(), {}
    def add(target, keys, value):
        if isinstance(value, str) and value.strip() and value.casefold() not in keys:
            keys.add(value.casefold())
            target.append(value.strip())

    for record in records:
        add(roles, role_keys, record.get("role"))
        add(batches, batch_keys, record.get("batch"))
        source = record.get("source_url", "")
        if source and source not in sources:
            sources.append(source)
        for item in record.get("rounds", []):
            name = (item.get("round_name") or "").strip()
            if name and name.casefold() not in round_keys:
                round_keys.add(name.casefold())
                rounds.append({"name": name, "description": item.get("description", ""),
                               "source_url": source})
        items = record.get("questions", []) + [
            q for rnd in record.get("rounds", []) for q in rnd.get("questions", [])]
        for value in items:
            text = (value or "").strip()
            if text and text.casefold() not in question_keys and len(questions) < 40:
                question_keys.add(text.casefold())
                questions.append({"text": text, "source_url": source})
        for value in record.get("technologies", []):
            name = (value or "").strip()
            if name:
                tech_counts[name.casefold()] += 1
                tech_names.setdefault(name.casefold(), name)
        for value in record.get("tips", []):
            text = (value or "").strip()
            if text and text.casefold() not in tip_keys and len(tips) < 15:
                tip_keys.add(text.casefold())
                tips.append({"text": text, "source_url": source})

    return {"status": "ok", "company": company, "experience_count": len(records),
            "roles": roles, "batches": batches, "rounds": rounds, "questions": questions,
            "technologies": [tech_names[k] for k, _ in tech_counts.most_common(15)],
            "tips": tips, "sources": sources, "queries_tried": queries_tried,
            "model_instructions": ("Write a prep brief using only this evidence. Cite source URLs. "
                                   "Do not invent questions. If evidence is thin, say so.")}
