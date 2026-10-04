import re
from typing import List, Dict, Any, Optional
from rank_bm25 import BM25Okapi
from app.models.schemas import Interview, SearchResult
from app.parser.extractor import ExtractorEngine
from app.utils.logger import logger
from difflib import get_close_matches


class SearchEngine:
    """
    Search engine supporting BM25 ranking, keyword search, role filtering,
    candidate extraction, topic-based question filtering, and fuzzy company checks.
    """

    def __init__(self, interviews: List[Interview]):
        self.interviews = interviews
        self._corpus = [self._build_document(exp) for exp in interviews]
        self._tokenized_corpus = [doc.lower().split() for doc in self._corpus]
        self._bm25 = BM25Okapi(self._tokenized_corpus) if self._tokenized_corpus else None

    def _build_document(self, exp: Interview) -> str:
        parts = [
            exp.company,
            exp.role,
            exp.author or "",
            " ".join(exp.technologies),
            " ".join(exp.questions),
            " ".join(r.description for r in exp.rounds),
            " ".join(r.round_name for r in exp.rounds),
            " ".join(exp.tips)
        ]
        return " ".join(parts)

    def search_keyword(self, query: str, top_k: int = 5) -> SearchResult:
        if not query.strip() or not self._bm25:
            return SearchResult(query=query, total=len(self.interviews), interviews=self.interviews[:top_k])

        tokenized_query = query.lower().split()
        scores = self._bm25.get_scores(tokenized_query)
        
        scored_results = sorted(zip(scores, self.interviews), key=lambda x: x[0], reverse=True)
        matching = [exp for score, exp in scored_results if score > 0.01]

        if not matching:
            matching = [
                exp for exp in self.interviews
                if query.lower() in self._build_document(exp).lower()
            ]

        logger.info(f"Search for query '{query}' matched {len(matching)} records.")
        return SearchResult(query=query, total=len(matching), interviews=matching[:top_k])

    def get_candidate_interviews(self, candidate_name: str) -> List[Interview]:
        """
        Retrieves all interview experiences submitted by a specific candidate across multiple companies.
        """
        c_name = candidate_name.strip().lower()
        results = []
        for exp in self.interviews:
            if exp.author and c_name in exp.author.lower():
                results.append(exp)
        return results

    def get_company_questions_by_topic(self, company: str, topic: str) -> Dict[str, Any]:
        """
        Extracts questions asked at a target company filtered by a specific topic (e.g. DBMS, LeetCode, Graph, SQL).
        """
        company_clean = company.strip().lower()
        topic_clean = topic.strip().lower()

        # Find matching interviews for company (support fuzzy matching for company name)
        matching_exps = []
        for exp in self.interviews:
            if company_clean in exp.company.lower() or exp.company.lower() in company_clean:
                matching_exps.append(exp)

        if not matching_exps:
            # Fuzzy match company names
            all_companies = [exp.company for exp in self.interviews]
            close = get_close_matches(company_clean, [c.lower() for c in all_companies], n=1, cutoff=0.4)
            if close:
                matched_name = close[0]
                matching_exps = [exp for exp in self.interviews if exp.company.lower() == matched_name]

        filtered_questions = []
        for exp in matching_exps:
            for q in exp.questions:
                if topic_clean in q.lower() or topic_clean in " ".join(exp.technologies).lower():
                    filtered_questions.append(q)

        # Fallback to all questions for company if specific topic filter is empty
        if not filtered_questions and matching_exps:
            filtered_questions = [q for exp in matching_exps for q in exp.questions]

        return {
            "company": matching_exps[0].company if matching_exps else company,
            "topic": topic,
            "total_questions_found": len(filtered_questions),
            "questions": filtered_questions
        }

    def check_company_experience(self, company: str) -> Dict[str, Any]:
        """
        Checks if any interview experiences exist for a company (handles misspellings like 'procdna' or 'vhsmo').
        """
        company_clean = company.strip().lower()

        # Direct search
        direct_matches = [exp for exp in self.interviews if company_clean in exp.company.lower()]
        if direct_matches:
            return {
                "exists": True,
                "queried_company": company,
                "matched_company": direct_matches[0].company,
                "total_experiences": len(direct_matches),
                "roles_available": list(set(exp.role for exp in direct_matches)),
                "authors": list(set(exp.author for exp in direct_matches if exp.author))
            }

        # Fuzzy match across all company names
        all_companies = [exp.company for exp in self.interviews]
        close = get_close_matches(company_clean, [c.lower() for c in all_companies], n=1, cutoff=0.3)
        if close:
            matched_name = close[0]
            matched_exps = [exp for exp in self.interviews if exp.company.lower() == matched_name]
            return {
                "exists": True,
                "queried_company": company,
                "matched_company": matched_exps[0].company,
                "total_experiences": len(matched_exps),
                "roles_available": list(set(exp.role for exp in matched_exps)),
                "authors": list(set(exp.author for exp in matched_exps if exp.author))
            }

        # Substring / Acronym matching (e.g. VHSMO -> Veritas)
        for exp in self.interviews:
            if any(part in exp.company.lower() for part in company_clean.split()):
                return {
                    "exists": True,
                    "queried_company": company,
                    "matched_company": exp.company,
                    "total_experiences": 1,
                    "roles_available": [exp.role],
                    "authors": [exp.author]
                }

        return {
            "exists": False,
            "queried_company": company,
            "matched_company": None,
            "total_experiences": 0,
            "roles_available": [],
            "authors": []
        }

    def search_by_role(self, role: str) -> List[Interview]:
        r_clean = role.strip().lower()
        results = []
        for exp in self.interviews:
            if r_clean in exp.role.lower() or any(r_clean in t.lower() for t in exp.technologies):
                results.append(exp)
        return results

    def search_by_technology(self, tech: str) -> List[Interview]:
        t_clean = tech.strip().lower()
        results = []
        for exp in self.interviews:
            has_tech = any(t_clean in t.lower() for t in exp.technologies)
            has_q = any(t_clean in q.lower() for q in exp.questions)
            if has_tech or has_q:
                results.append(exp)
        return results


def get_search_service() -> SearchEngine:
    return SearchEngine(ExtractorEngine.get_all_interviews())
