from __future__ import annotations

from typing import List

from app.models.schemas import Interview, SummaryResult


class SummarizerService:
    """Deterministic, source-grounded interview summarization."""

    @staticmethod
    def summarize_interview(interview: Interview) -> SummaryResult:
        coding: List[str] = []
        technical: List[str] = []
        behavioral: List[str] = []

        for round_detail in interview.rounds:
            name = round_detail.round_name.casefold()
            rendered = f"{round_detail.round_name}: {round_detail.description}".strip()
            if any(word in name for word in ("coding", "oa", "online assessment", "machine coding")):
                coding.append(rendered)
            elif any(word in name for word in ("behavioral", "hr", "managerial", "leadership")):
                behavioral.append(rendered)
            else:
                technical.append(rendered)

        takeaways = list(interview.tips[:5])
        if not takeaways:
            if interview.technologies:
                takeaways.append("Technologies explicitly mentioned: " + ", ".join(interview.technologies[:5]))
            if interview.questions:
                takeaways.append(f"{len(interview.questions)} interview question(s) were extracted from the source.")
            if interview.rounds:
                takeaways.append(f"{len(interview.rounds)} round(s) were extracted from the source.")

        return SummaryResult(
            interview_id=interview.id,
            company=interview.company,
            role=interview.role,
            coding_round_summary=(
                "\n".join(coding) if coding else "No explicit coding/online-assessment round was extracted."
            ),
            technical_round_summary=(
                "\n".join(technical) if technical else "No explicit technical round was extracted."
            ),
            behavioral_round_summary=(
                "\n".join(behavioral) if behavioral else "No explicit behavioral/HR round was extracted."
            ),
            key_takeaways=takeaways,
        )
