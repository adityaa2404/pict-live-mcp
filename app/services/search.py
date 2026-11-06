from difflib import get_close_matches
from typing import Any, Dict, List

from rank_bm25 import BM25Okapi

from app.models.schemas import Interview, SearchResult


def _clean(value: str) -> str:
    return " ".join(value.split()).strip()


class SearchEngine:
    def __init__(self, interviews: List[Interview]):
        self.interviews = interviews
        documents = [self._document(x) for x in interviews]
        self._tokens = [doc.casefold().split() for doc in documents]
        self._bm25 = BM25Okapi(self._tokens) if self._tokens else None

    @staticmethod
    def _document(exp: Interview) -> str:
        return " ".join(
            [
                exp.company or "",
                exp.role or "",
                exp.author or "",
                exp.batch or "",
                exp.branch or "",
                " ".join(exp.technologies),
                " ".join(exp.questions),
                " ".join(r.description for r in exp.rounds),
                " ".join(r.round_name for r in exp.rounds),
                " ".join(exp.tips),
            ]
        )

    def _company_matches(self, company: str) -> List[Interview]:
        needle = _clean(company).casefold()
        if not needle:
            return []

        exact = [x for x in self.interviews if x.company.casefold() == needle]
        if exact:
            return exact

        partial = [
            x
            for x in self.interviews
            if needle in x.company.casefold() or x.company.casefold() in needle
        ]
        if partial:
            return partial

        names = sorted({x.company for x in self.interviews})
        close = get_close_matches(
            needle,
            [name.casefold() for name in names],
            n=1,
            cutoff=0.72,
        )
        return [x for x in self.interviews if x.company.casefold() == close[0]] if close else []

    def search_keyword(self, query: str, top_k: int = 5) -> SearchResult:
        query = _clean(query)
        if not query or not self._bm25:
            return SearchResult(query=query, total=0, interviews=[])

        scores = self._bm25.get_scores(query.casefold().split())
        ranked = sorted(
            zip(scores, self.interviews),
            key=lambda pair: pair[0],
            reverse=True,
        )
        matches = [item for score, item in ranked if score > 0]
        limit = max(1, min(top_k, 100))
        return SearchResult(
            query=query,
            total=len(matches),
            interviews=matches[:limit],
        )

    def get_candidate_interviews(self, candidate_name: str) -> List[Interview]:
        needle = _clean(candidate_name).casefold()
        if not needle:
            return []
        return [
            x
            for x in self.interviews
            if x.author and needle in x.author.casefold()
        ]

    def get_company_questions_by_topic(self, company: str, topic: str) -> Dict[str, Any]:
        matches = self._company_matches(company)
        needle = _clean(topic).casefold()
        if not matches or not needle:
            return {
                "company": matches[0].company if matches else company,
                "topic": topic,
                "total_questions_found": 0,
                "questions": [],
            }

        questions = []
        for exp in matches:
            for question in exp.questions:
                if needle in question.casefold() or any(
                    needle in tech.casefold() for tech in exp.technologies
                ):
                    questions.append(question)

        questions = list(dict.fromkeys(questions))
        return {
            "company": matches[0].company,
            "topic": topic,
            "total_questions_found": len(questions),
            "questions": questions,
        }

    def search_by_company(self, company: str) -> List[Interview]:
        """Find a company using the same exact, partial, and fuzzy matching rules as checks."""
        return self._company_matches(company)

    def check_company_experience(self, company: str) -> Dict[str, Any]:
        matches = self._company_matches(company)
        return {
            "exists": bool(matches),
            "queried_company": company,
            "matched_company": matches[0].company if matches else None,
            "total_experiences": len(matches),
            "roles_available": sorted({x.role for x in matches if x.role}),
            "authors": sorted({x.author for x in matches if x.author}),
        }

    def search_by_role(self, role: str) -> List[Interview]:
        needle = _clean(role).casefold()
        if not needle:
            return []
        return [x for x in self.interviews if x.role and needle in x.role.casefold()]

    def search_by_technology(self, tech: str) -> List[Interview]:
        needle = _clean(tech).casefold()
        if not needle:
            return []

        matches = []
        for interview in self.interviews:
            fields = list(interview.technologies) + list(interview.questions)
            fields.extend(round_detail.round_name for round_detail in interview.rounds)
            fields.extend(round_detail.description for round_detail in interview.rounds)
            fields.extend(interview.tips)
            if any(needle in value.casefold() for value in fields if value):
                matches.append(interview)
        return matches
