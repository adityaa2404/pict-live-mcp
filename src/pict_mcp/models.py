from __future__ import annotations

from pydantic import BaseModel, Field


class RoundDetail(BaseModel):
    round_number: int
    round_name: str
    duration: str | None = None
    description: str = ""
    questions: list[str] = Field(default_factory=list)


class Comment(BaseModel):
    author: str | None = None
    text: str
    likes: int | None = None
    timestamp: str | None = None


class Interview(BaseModel):
    id: str
    source_url: str
    company: str
    role: str | None = None
    location: str | None = None
    date: str | None = None
    published_at: str | None = None
    batch: str | None = None
    branch: str | None = None
    mode: str | None = None
    rounds: list[RoundDetail] = Field(default_factory=list)
    technologies: list[str] = Field(default_factory=list)
    questions: list[str] = Field(default_factory=list)
    tips: list[str] = Field(default_factory=list)
    comments: list[Comment] = Field(default_factory=list)
    author: str | None = None
    reads: int | None = None
