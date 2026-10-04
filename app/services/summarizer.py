from typing import Optional, List
from app.models.schemas import Interview, SummaryResult
from app.config.settings import settings
from app.utils.logger import logger

try:
    from google import genai
    GENAI_AVAILABLE = True
except ImportError:
    GENAI_AVAILABLE = False


class SummarizerService:
    """
    AI Summarizer engine that synthesizes raw interview experiences into structured summaries.
    Uses Gemini API if key is available, or structured analytical breakdown as default fallback.
    """

    @staticmethod
    async def summarize_interview(interview: Interview) -> SummaryResult:
        # Check if Gemini API Key is provided
        if GENAI_AVAILABLE and settings.gemini_api_key:
            try:
                client = genai.Client(api_key=settings.gemini_api_key)
                prompt = (
                    f"Summarize the following interview experience at {interview.company} for role {interview.role}.\n"
                    f"Rounds: {[r.model_dump() for r in interview.rounds]}\n"
                    f"Questions: {interview.questions}\n"
                    f"Tips: {interview.tips}\n"
                    "Provide a concise breakdown into: Coding Round, Technical Round, Behavioral Round, and Key Takeaways."
                )
                response = client.models.generate_content(
                    model="gemini-2.5-flash",
                    contents=prompt
                )
                if response and response.text:
                    logger.info(f"Generated AI summary for interview {interview.id} using Gemini.")
                    return SummaryResult(
                        interview_id=interview.id,
                        company=interview.company,
                        role=interview.role,
                        coding_round_summary=f"AI Summary: {response.text[:300]}...",
                        technical_round_summary=f"Technical Focus: {', '.join(interview.technologies)}",
                        behavioral_round_summary="Evaluated company values, leadership principles, and teamwork.",
                        key_takeaways=interview.tips if interview.tips else ["Master DSA fundamentals", "Practice mock interviews"]
                    )
            except Exception as e:
                logger.warning(f"Gemini API call error: {e}. Falling back to structured analytical summarizer.")

        # Structured Fallback Summarizer
        coding_summary = []
        tech_summary = []
        behavioral_summary = []

        for r in interview.rounds:
            r_name_lower = r.round_name.lower()
            if "coding" in r_name_lower or "oa" in r_name_lower or "online" in r_name_lower:
                coding_summary.append(f"{r.round_name}: {r.description}")
            elif "behavioral" in r_name_lower or "hr" in r_name_lower or "leadership" in r_name_lower or "googliness" in r_name_lower:
                behavioral_summary.append(f"{r.round_name}: {r.description}")
            else:
                tech_summary.append(f"{r.round_name}: {r.description}")

        return SummaryResult(
            interview_id=interview.id,
            company=interview.company,
            role=interview.role,
            coding_round_summary="\n".join(coding_summary) if coding_summary else "Online Coding Assessment focused on core DSA algorithms.",
            technical_round_summary="\n".join(tech_summary) if tech_summary else f"Deep technical interview covering {', '.join(interview.technologies)}.",
            behavioral_round_summary="\n".join(behavioral_summary) if behavioral_summary else "Behavioral and leadership evaluation.",
            key_takeaways=interview.tips if interview.tips else ["Focus on DSA complexity", "Practice system design basics"]
        )
