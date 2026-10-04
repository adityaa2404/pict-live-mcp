from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class Profile(BaseModel):
    name: str
    college: Optional[str] = None
    branch: Optional[str] = None
    cgpa: Optional[float] = None
    email: Optional[str] = None
    experience_count: int = 0
    linkedin: Optional[str] = None


class RoundDetail(BaseModel):
    round_number: int
    round_name: str
    duration: Optional[str] = None
    description: str = ""
    questions: List[str] = Field(default_factory=list)


class Comment(BaseModel):
    author: Optional[str] = None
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
    cgpa: Optional[float] = None
    rounds: List[RoundDetail] = Field(default_factory=list)
    technologies: List[str] = Field(default_factory=list)
    questions: List[str] = Field(default_factory=list)
    tips: List[str] = Field(default_factory=list)
    comments: List[Comment] = Field(default_factory=list)
    author: Optional[str] = None
    author_profile_url: Optional[str] = None
    offer_status: Optional[str] = None
    reads: Optional[int] = None


class CompanyStats(BaseModel):
    company: str
    total_interviews: int
    avg_rounds: Optional[float] = None
    top_topics: List[str] = Field(default_factory=list)
    difficulty_rating: Optional[str] = None
    offer_rate: Optional[str] = None
    popular_roles: List[str] = Field(default_factory=list)


class ComparisonResult(BaseModel):
    company_a: str
    company_b: str
    metrics: Dict[str, Any]
    asked_topics_comparison: Dict[str, List[str]]
    summary: str


class SearchResult(BaseModel):
    query: str
    total: int
    interviews: List[Interview] = Field(default_factory=list)


class SummaryResult(BaseModel):
    interview_id: str
    company: str
    role: Optional[str] = None
    coding_round_summary: str
    technical_round_summary: str
    behavioral_round_summary: str
    key_takeaways: List[str] = Field(default_factory=list)
