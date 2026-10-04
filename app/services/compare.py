from collections import Counter
from typing import List

from app.models.schemas import CompanyStats, ComparisonResult, Interview


class AnalyticsService:
    @staticmethod
    def get_company_interviews(
        interviews: List[Interview], company_name: str
    ) -> List[Interview]:
        needle = company_name.strip().casefold()
        if not needle:
            return []
        return [x for x in interviews if needle in x.company.casefold()]

    @staticmethod
    def get_company_statistics(
        interviews: List[Interview], company_name: str
    ) -> CompanyStats:
        matches = AnalyticsService.get_company_interviews(interviews, company_name)
        canonical = matches[0].company if matches else company_name
        topics = Counter(t for x in matches for t in x.technologies)
        roles = sorted({x.role for x in matches if x.role})

        observed_round_counts = [len(x.rounds) for x in matches if x.rounds]
        avg_rounds = (
            round(sum(observed_round_counts) / len(observed_round_counts), 1)
            if observed_round_counts
            else None
        )

        known_outcomes = [x.offer_status for x in matches if x.offer_status]
        offer_rate = None
        if known_outcomes:
            offered = sum(status.casefold() == "offered" for status in known_outcomes)
            offer_rate = f"{round(offered / len(known_outcomes) * 100)}%"

        return CompanyStats(
            company=canonical,
            total_interviews=len(matches),
            avg_rounds=avg_rounds,
            top_topics=[topic for topic, _ in topics.most_common(5)],
            difficulty_rating=None,
            offer_rate=offer_rate,
            popular_roles=roles,
        )

    @staticmethod
    def compare_companies(
        interviews: List[Interview], company_a: str, company_b: str
    ) -> ComparisonResult:
        stats_a = AnalyticsService.get_company_statistics(interviews, company_a)
        stats_b = AnalyticsService.get_company_statistics(interviews, company_b)
        metrics = {
            stats_a.company: stats_a.model_dump(
                exclude={"company", "top_topics", "popular_roles"}
            ),
            stats_b.company: stats_b.model_dump(
                exclude={"company", "top_topics", "popular_roles"}
            ),
        }
        return ComparisonResult(
            company_a=stats_a.company,
            company_b=stats_b.company,
            metrics=metrics,
            asked_topics_comparison={
                stats_a.company: stats_a.top_topics,
                stats_b.company: stats_b.top_topics,
            },
            summary=(
                f"{stats_a.company}: {stats_a.total_interviews} live experiences; "
                f"average rounds: "
                f"{stats_a.avg_rounds if stats_a.avg_rounds is not None else 'unknown'}. "
                f"{stats_b.company}: {stats_b.total_interviews} live experiences; "
                f"average rounds: "
                f"{stats_b.avg_rounds if stats_b.avg_rounds is not None else 'unknown'}."
            ),
        )
