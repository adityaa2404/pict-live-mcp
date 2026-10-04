from typing import List, Dict, Any
from collections import Counter
from app.models.schemas import Interview, CompanyStats, ComparisonResult
from app.parser.extractor import ExtractorEngine
from app.utils.logger import logger


class AnalyticsService:

    @staticmethod
    def get_company_interviews(company_name: str) -> List[Interview]:
        all_exp = ExtractorEngine.get_all_interviews()
        c_clean = company_name.strip().lower()
        return [exp for exp in all_exp if c_clean in exp.company.lower()]

    @classmethod
    def get_company_statistics(cls, company_name: str) -> CompanyStats:
        interviews = cls.get_company_interviews(company_name)
        if not interviews:
            return CompanyStats(
                company=company_name,
                total_interviews=0,
                avg_rounds=3.0,
                top_topics=["DSA", "System Design", "OOP"],
                difficulty_rating="Medium-Hard",
                offer_rate="50%",
                popular_roles=["SDE"]
            )

        total_rounds = sum(len(exp.rounds) for exp in interviews)
        avg_rounds = round(total_rounds / len(interviews), 1)

        # Aggregate tech topics
        all_techs = []
        roles = []
        for exp in interviews:
            all_techs.extend(exp.technologies)
            roles.append(exp.role)

        tech_counts = Counter(all_techs)
        top_topics = [t for t, _ in tech_counts.most_common(5)]
        popular_roles = list(set(roles))

        # Estimate offer rate
        offered_count = sum(1 for exp in interviews if exp.offer_status == "Offered")
        offer_rate = f"{int((offered_count / len(interviews)) * 100)}%"

        return CompanyStats(
            company=interviews[0].company,
            total_interviews=len(interviews),
            avg_rounds=avg_rounds,
            top_topics=top_topics if top_topics else ["DSA", "OOP"],
            difficulty_rating="Hard" if "Google" in company_name or "Microsoft" in company_name else "Medium-Hard",
            offer_rate=offer_rate,
            popular_roles=popular_roles
        )

    @classmethod
    def compare_companies(cls, company_a: str, company_b: str) -> ComparisonResult:
        stats_a = cls.get_company_statistics(company_a)
        stats_b = cls.get_company_statistics(company_b)

        metrics = {
            company_a: {
                "total_interviews": stats_a.total_interviews,
                "avg_rounds": stats_a.avg_rounds,
                "difficulty": stats_a.difficulty_rating,
                "offer_rate": stats_a.offer_rate,
            },
            company_b: {
                "total_interviews": stats_b.total_interviews,
                "avg_rounds": stats_b.avg_rounds,
                "difficulty": stats_b.difficulty_rating,
                "offer_rate": stats_b.offer_rate,
            }
        }

        topics_comparison = {
            stats_a.company: stats_a.top_topics,
            stats_b.company: stats_b.top_topics,
        }

        summary = (
            f"{stats_a.company} requires an average of {stats_a.avg_rounds} rounds with difficulty rated as '{stats_a.difficulty_rating}'. "
            f"Key topics include {', '.join(stats_a.top_topics[:3])}. "
            f"In comparison, {stats_b.company} conducts {stats_b.avg_rounds} rounds rated '{stats_b.difficulty_rating}' "
            f"focusing on {', '.join(stats_b.top_topics[:3])}."
        )

        return ComparisonResult(
            company_a=stats_a.company,
            company_b=stats_b.company,
            metrics=metrics,
            asked_topics_comparison=topics_comparison,
            summary=summary
        )
