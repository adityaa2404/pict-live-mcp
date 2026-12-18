from __future__ import annotations

import hashlib
import re
from typing import List, Optional
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

from .models import Interview, RoundDetail
from .parser_helpers import ParserHelpers


class InterviewParser(ParserHelpers):
    """HTML-to-Interview entry point for a single pict.live article."""

    @staticmethod
    def parse_interview_page(html_content: str, source_url: str = "") -> Optional[Interview]:
        interview, _ = InterviewParser.parse_with_diagnostics(html_content, source_url)
        return interview

    @staticmethod
    def parse_with_diagnostics(html_content: str, source_url: str = "") -> tuple[Interview | None, str | None]:
        if not html_content or len(html_content.strip()) < 100:
            return None, "HTML was empty or shorter than 100 characters"

        soup = BeautifulSoup(html_content, "lxml")
        # PICT's current article template intentionally has no h1: its visible
        # article title is an h2, while the page title lives in <title>. Accept
        # that template only when the article carries the known experience marker.
        article = soup.find("article")
        has_h1 = soup.find("h1") is not None
        article_text = InterviewParser._text(article)
        is_pict_article = bool(
            article
            and soup.find("header")
            and re.search(r"\bInterview\s+Experience\b", article_text, re.I)
        )
        if not has_h1 and not is_pict_article:
            if not article:
                return None, "No interview article or h1 heading was found"
            if not soup.find("header"):
                return None, "Article was found without the expected page header"
            return None, "Article was found without the expected Interview Experience text or an h1 heading"

        body = (article or soup).get_text("\n", strip=True)
        (
            company,
            role,
            branch,
            batch,
            mode,
            location,
        ) = InterviewParser._header_fallbacks(soup, body)

        date = None
        for pattern in (
            r"\b(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday),\s+[A-Z][a-z]+\s+\d{1,2},\s+\d{4}\b",
            r"\b[A-Z][a-z]+\s+\d{1,2},\s+\d{4}\b",
        ):
            match = re.search(pattern, body)
            if match:
                date = match.group(0)
                break

        reads = None
        reads_match = re.search(r"([\d,]+)\s+reads?\b", body, re.I)
        if reads_match:
            reads = int(reads_match.group(1).replace(",", ""))

        technologies = []
        for selector in [
            ".tech-tag",
            ".technology",
            ".skill-tag",
            "[data-testid='technology']",
        ]:
            technologies.extend(InterviewParser._text(node) for node in soup.select(selector))

        round_heads = soup.find_all(re.compile(r"^h[1-6]$"))
        rounds: List[RoundDetail] = []
        questions: List[str] = []

        for heading in round_heads:
            round_name = InterviewParser._text(heading)
            if not re.search(
                r"\b(round|online assessment|oa|technical|hr|managerial|coding|machine coding)\b",
                round_name,
                re.I,
            ):
                continue

            description_parts = []
            round_questions = []
            sibling = heading.find_next_sibling()
            steps = 0

            while sibling is not None and steps < 15:
                if getattr(sibling, "name", None) in {"h1", "h2", "h3", "h4", "h5", "h6"}:
                    break

                text = InterviewParser._text(sibling)
                if text:
                    description_parts.append(text)

                for li in sibling.select("li"):
                    li_text = InterviewParser._text(li)
                    if 12 <= len(li_text) <= 600 and (
                        "?" in li_text
                        or re.search(
                            r"\b(explain|what|how|difference|design|find|write|implement|calculate|reverse|detect|add)\b",
                            li_text,
                            re.I,
                        )
                    ):
                        round_questions.append(li_text)

                sibling = sibling.find_next_sibling()
                steps += 1

            description = " ".join(description_parts).strip()
            if len(description) < 20:
                continue

            duration = None
            duration_match = re.search(
                r"\b\d+\s*(?:mins?|minutes?|hours?|hrs?)\b",
                description,
                re.I,
            )
            if duration_match:
                duration = duration_match.group(0)

            rounds.append(
                RoundDetail(
                    round_number=len(rounds) + 1,
                    round_name=round_name,
                    duration=duration,
                    description=description[:4000],
                    questions=InterviewParser._unique(round_questions),
                )
            )

        for node in soup.select(".question, .asked-question"):
            text = InterviewParser._text(node)
            if 12 <= len(text) <= 600:
                questions.append(text)

        for node in soup.select("li"):
            text = InterviewParser._text(node)
            if 12 <= len(text) <= 600 and (
                "?" in text
                or re.search(
                    r"\b(explain|what|how|difference|design|find|write|implement|calculate|reverse|detect|add)\b",
                    text,
                    re.I,
                )
            ):
                questions.append(text)

        tips = []
        for heading in soup.find_all(re.compile(r"^h[1-6]$")):
            heading_text = InterviewParser._text(heading).casefold()
            if any(word in heading_text for word in ("tip", "advice", "takeaway", "suggestion")):
                sibling = heading.find_next_sibling()
                if sibling:
                    tips.extend(InterviewParser._text(li) for li in sibling.select("li"))

        canonical = soup.select_one("link[rel='canonical']")
        candidate_source_url = (
            (canonical.get("href") if canonical else None) or source_url
        )
        source_host = urlparse(source_url).netloc.casefold()
        if urlparse(candidate_source_url).netloc.casefold() == source_host:
            source_url = candidate_source_url

        if not company:
            return None, "No company name could be extracted"

        stable_id = hashlib.sha1(source_url.encode("utf-8")).hexdigest()[:16]

        return Interview(
            id=f"pict-{stable_id}",
            source_url=source_url,
            company=company,
            role=role,
            location=location,
            date=date,
            published_at=None,
            batch=batch,
            branch=branch,
            mode=mode,
            rounds=rounds,
            technologies=InterviewParser._unique(technologies),
            questions=InterviewParser._unique(questions + [q for item in rounds for q in item.questions]),
            tips=InterviewParser._unique(tips),
            reads=reads,
        ), None

