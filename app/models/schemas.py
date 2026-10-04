from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field


class Profile(BaseModel):
    name: str = Field(..., description="Candidate full name")
    college: str = Field(default="PICT", description="College name")
    branch: str = Field(..., description="Branch or degree specialization (e.g. Computer Engineering)")
    cgpa: float = Field(..., description="Academic CGPA")
    email: Optional[str] = Field(default=None, description="Contact email if available")
    experience_count: int = Field(default=1, description="Total interview experiences submitted")
    linkedin: Optional[str] = Field(default=None, description="LinkedIn profile URL")


class RoundDetail(BaseModel):
    round_number: int = Field(..., description="Round number index (1, 2, 3, etc.)")
    round_name: str = Field(..., description="Round name (e.g., Online Coding Test, Technical Interview 1)")
    duration: Optional[str] = Field(default="60 mins", description="Estimated round duration")
    description: str = Field(..., description="Detailed experience of the round")
    questions: List[str] = Field(default_factory=list, description="Questions asked during this round")


class Comment(BaseModel):
    author: str = Field(..., description="Comment author name")
    text: str = Field(..., description="Content of the comment")
    likes: int = Field(default=0, description="Number of upvotes/likes")
    timestamp: Optional[str] = Field(default="Recent", description="Timestamp of comment")


class Interview(BaseModel):
    id: str = Field(..., description="Unique interview experience identifier")
    company: str = Field(..., description="Company name (e.g. Google, Microsoft)")
    role: str = Field(..., description="Role offered (e.g. Software Development Engineer, Frontend Engineer)")
    location: Optional[str] = Field(default="Pune / Remote", description="Job location")
    date: Optional[str] = Field(default="2026", description="Date of interview experience")
    cgpa: float = Field(default=8.5, description="Candidate CGPA")
    rounds: List[RoundDetail] = Field(default_factory=list, description="List of interview rounds")
    technologies: List[str] = Field(default_factory=list, description="Technologies and topics involved")
    questions: List[str] = Field(default_factory=list, description="All extracted questions across rounds")
    tips: List[str] = Field(default_factory=list, description="Candidate advice and interview tips")
    comments: List[Comment] = Field(default_factory=list, description="Comments posted on this interview experience")
    author: Optional[str] = Field(default="Anonymous", description="Candidate name or profile alias")
    offer_status: Optional[str] = Field(default="Offered", description="Outcome (Offered / Rejected / Waitlisted)")


class CompanyStats(BaseModel):
    company: str = Field(..., description="Target company name")
    total_interviews: int = Field(..., description="Number of interview experiences found")
    avg_rounds: float = Field(..., description="Average number of rounds conducted")
    top_topics: List[str] = Field(default_factory=list, description="Most frequently asked tech topics")
    difficulty_rating: str = Field(default="Medium-Hard", description="Aggregated difficulty rating")
    offer_rate: str = Field(default="45%", description="Estimated candidate offer rate")
    popular_roles: List[str] = Field(default_factory=list, description="Roles interviewed for")


class ComparisonResult(BaseModel):
    company_a: str
    company_b: str
    metrics: Dict[str, Any] = Field(..., description="Comparison metrics dictionary (difficulty, rounds, tech stack)")
    asked_topics_comparison: Dict[str, List[str]]
    summary: str = Field(..., description="High-level narrative comparison")


class SearchResult(BaseModel):
    query: str
    total: int
    interviews: List[Interview] = Field(default_factory=list)


class SummaryResult(BaseModel):
    interview_id: str
    company: str
    role: str
    coding_round_summary: str
    technical_round_summary: str
    behavioral_round_summary: str
    key_takeaways: List[str]
