from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


class RoundDetail(BaseModel):
    round_number: int
    round_name: str
    duration: Optional[str] = None
    description: str = ""
    questions: list[str] = Field(default_factory=list)


class Comment(BaseModel):
    text: str
    likes: Optional[int] = None
    timestamp: Optional[str] = None


class Interview(BaseModel):
    id: str
    source_url: str
    company: str
    role: Optional[str] = None
    location: Optional[str] = None
    date: Optional[str] = None
    published_at: Optional[str] = None
    batch: Optional[str] = None
    branch: Optional[str] = None
    mode: Optional[str] = None
    rounds: list[RoundDetail] = Field(default_factory=list)
    technologies: list[str] = Field(default_factory=list)
    questions: list[str] = Field(default_factory=list)
    tips: list[str] = Field(default_factory=list)
    comments: list[Comment] = Field(default_factory=list)
    reads: Optional[int] = None
