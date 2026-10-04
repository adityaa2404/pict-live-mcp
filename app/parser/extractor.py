from __future__ import annotations

import hashlib
import re
from typing import List, Optional
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

from app.models.schemas import Comment, Interview, Profile, RoundDetail


class ExtractorEngine:
    """Pure HTML extraction. It never fabricates source values and never performs network I/O."""

    @staticmethod
    def discover_experience_urls(html: str, base_url: str) -> List[str]:
        soup = BeautifulSoup(html, "lxml")
        base_host = urlparse(base_url).netloc
        found: List[str] = []
        seen = set()
        for anchor in soup.select("a[href]"):
            href = urljoin(base_url, anchor.get("href", ""))
            parsed = urlparse(href)
            if parsed.netloc != base_host or not parsed.path.startswith("/single/"):
                continue
            clean = href.split("#", 1)[0].split("?", 1)[0].rstrip("/")
            if clean not in seen:
                seen.add(clean)
                found.append(clean)
        return found

    @staticmethod
    def _text(node) -> str:
        return node.get_text(" ", strip=True) if node else ""

    @staticmethod
    def _label_value(soup: BeautifulSoup, label: str) -> Optional[str]:
        body = soup.get_text("\n", strip=True)
        match = re.search(rf"(?im)^\s*{re.escape(label)}\s*:\s*(.+?)\s*$", body)
        if match:
            return match.group(1).strip()
        match = re.search(rf"(?i)\b{re.escape(label)}\s*:\s*([^|\n]+)", body)
        return match.group(1).strip() if match else None

    @staticmethod
    def _first_match(soup: BeautifulSoup, selectors: List[str]) -> Optional[str]:
        for selector in selectors:
            node = soup.select_one(selector)
            value = ExtractorEngine._text(node)
            if value:
                return value
        return None

    @staticmethod
    def _unique(items: List[str]) -> List[str]:
        result = []
        seen = set()
        for item in items:
            value = re.sub(r"\s+", " ", item).strip()
            if value and value.casefold() not in seen:
                seen.add(value.casefold())
                result.append(value)
        return result

    @staticmethod
    def _cgpa(value: Optional[str]) -> Optional[float]:
        if not value:
            return None
        match = re.search(r"\b(\d(?:\.\d+)?)\s*(?:/\s*10)?\b", value)
        return float(match.group(1)) if match else None

    @staticmethod
    def parse_interview_page(html_content: str, source_url: str = "") -> Optional[Interview]:
        if not html_content or len(html_content.strip()) < 100:
            return None

        soup = BeautifulSoup(html_content, "lxml")
        title = ExtractorEngine._first_match(soup, ["h1"])
        if not title:
            return None

        body = soup.get_text("\n", strip=True)
        company = ExtractorEngine._label_value(soup, "Company")
        role = ExtractorEngine._label_value(soup, "Role")
        branch = ExtractorEngine._label_value(soup, "Branch")
        batch = (\n            ExtractorEngine._label_value(soup, "Batch")\n            or ExtractorEngine._label_value(soup, "Batch/Year of Graduation")\n        )
        mode = ExtractorEngine._label_value(soup, "Mode")
        location = ExtractorEngine._label_value(soup, "Location")
        author = ExtractorEngine._first_match(
            soup, [".author-name", ".candidate-name", "[data-testid='author-name']"]
        )

        if not author:
            for anchor in soup.select("a[href*='/profile/'], a[href*='/user/']"):
                value = ExtractorEngine._text(anchor)
                if value and value.casefold() not in {"profile", "user"}:
                    author = value
                    break

        if not company:
            lines = [line.strip() for line in body.splitlines() if line.strip()]
            for idx, line in enumerate(lines):
                if line.casefold() == "interview experience" and idx + 2 < len(lines):
                    company = lines[idx + 2]
                    break

        company = company or "Unknown"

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
        match = re.search(r"([\d,]+)\s+reads?\b", body, re.I)
        if match:
            reads = int(match.group(1).replace(",", ""))

        technologies = []
        for selector in [".tech-tag", ".chip", ".badge", ".skill-tag", "[data-testid='technology']"]:
            technologies.extend(ExtractorEngine._text(node) for node in soup.select(selector))

        questions = []
        for node in soup.select("li, .question, .asked-question"):
            text = ExtractorEngine._text(node)
            if "?" in text and 12 <= len(text) <= 600:
                questions.append(text)

        tips = []
        headings = soup.find_all(re.compile(r"^h[1-6]$"))
        for heading in headings:
            heading_text = ExtractorEngine._text(heading).casefold()
            if any(word in heading_text for word in ("tip", "advice", "takeaway", "suggestion")):
                sibling = heading.find_next_sibling()
                if sibling:
                    tips.extend(ExtractorEngine._text(li) for li in sibling.select("li"))

        rounds: List[RoundDetail] = []
        for index, heading in enumerate(headings):
            heading_text = ExtractorEngine._text(heading)
            if not re.search(r"\b(round|online assessment|oa|technical|hr|managerial|coding)\b", heading_text, re.I):
                continue

            description_parts = []
            questions_for_round = []
            sibling = heading.find_next_sibling()
            steps = 0
            while sibling is not None and steps < 12:
                if getattr(sibling, "name", None) in {"h1", "h2", "h3", "h4", "h5", "h6"}:
                    break
                text = ExtractorEngine._text(sibling)
                if text:
                    description_parts.append(text)
                for li in sibling.select("li"):
                    li_text = ExtractorEngine._text(li)
                    if "?" in li_text:
                        questions_for_round.append(li_text)
                sibling = sibling.find_next_sibling()
                steps += 1

            description = " ".join(description_parts).strip()
            if len(description) < 20:
                continue

            duration = None
            duration_match = re.search(r"\b\d+\s*(?:mins?|minutes?|hours?|hrs?)\b", description, re.I)
            if duration_match:
                duration = duration_match.group(0)

            rounds.append(
                RoundDetail(
                    round_number=len(rounds) + 1,
                    round_name=heading_text,
                    duration=duration,
                    description=description[:4000],
                    questions=ExtractorEngine._unique(questions_for_round),
                )
            )

        canonical = soup.select_one("link[rel='canonical']")
        canonical_url = canonical.get("href") if canonical else source_url
        source_url = canonical_url or source_url
        stable_id = hashlib.sha1(source_url.encode("utf-8")).hexdigest()[:16]

        return Interview(
            id=f"pict-{stable_id}",
            source_url=source_url,
            company=company,
            role=role,
            location=location,
            date=date,
            published_at=date,
            batch=batch,
            branch=branch,
            mode=mode,
            cgpa=ExtractorEngine._cgpa(ExtractorEngine._label_value(soup, "CGPA")),
            rounds=rounds,
            technologies=ExtractorEngine._unique(technologies),
            questions=ExtractorEngine._unique(questions + [q for item in rounds for q in item.questions]),
            tips=ExtractorEngine._unique(tips),
            comments=[
                Comment(author="PICT Live user", text=ExtractorEngine._text(node))
                for node in soup.select(".comment, .user-comment, [data-testid*='comment']")
                if ExtractorEngine._text(node)
            ],
            author=author,
            reads=reads,
        )

    @staticmethod
    def parse_profile(html_content: str, username_or_email: str) -> Profile:
        soup = BeautifulSoup(html_content, "lxml")
        return Profile(
            name=ExtractorEngine._first_match(soup, ["h1", ".profile-name"]) or username_or_email,
            college=ExtractorEngine._label_value(soup, "College"),
            branch=ExtractorEngine._label_value(soup, "Branch"),
            cgpa=ExtractorEngine._cgpa(ExtractorEngine._label_value(soup, "CGPA")),
            email=username_or_email if "@" in username_or_email else None,
        )
