from __future__ import annotations

from pydantic import BaseModel, Field


class Brief(BaseModel):
    summary: str
    rounds: list[str] = Field(default_factory=list)
    frequent_questions: list[str] = Field(default_factory=list)
    topics: list[str] = Field(default_factory=list)
    tips: list[str] = Field(default_factory=list)
    sources: list[str] = Field(default_factory=list)


def evidence_record(record: dict) -> dict:
    return {
        "company": record.get("company"),
        "role": record.get("role"),
        "batch": record.get("batch"),
        "branch": record.get("branch"),
        "source_url": record.get("source_url"),
        "rounds": record.get("rounds", []),
        "technologies": record.get("technologies", []),
        "questions": record.get("questions", []),
        "tips": record.get("tips", []),
    }


def evidence_brief(records: list[dict]) -> dict:
    rounds: list[str] = []
    questions: list[str] = []
    topics: list[str] = []
    tips: list[str] = []
    for record in records:
        for round_data in record.get("rounds", []):
            if round_data.get("round_name"):
                rounds.append(round_data["round_name"])
            if round_data.get("description"):
                rounds.append(round_data["description"][:240])
        questions.extend(record.get("questions", []))
        topics.extend(record.get("technologies", []))
        tips.extend(record.get("tips", []))
    unique = lambda values: list(dict.fromkeys(value for value in values if value))
    companies = unique([record.get("company") for record in records])
    return {
        "summary": (
            f"Found {len(records)} stored interview experience(s) for {', '.join(companies)}. "
            "These are first-person accounts, not guaranteed interview formats."
        ),
        "rounds": unique(rounds)[:30],
        "frequent_questions": unique(questions)[:30],
        "topics": unique(topics)[:20],
        "tips": unique(tips)[:20],
        "sources": unique([record.get("source_url") for record in records]),
    }
