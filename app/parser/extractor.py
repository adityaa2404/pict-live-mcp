from __future__ import annotations

import hashlib
import re
from typing import List, Optional
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

from app.models.schemas import Comment, Interview, Profile, RoundDetail


class ExtractorEngine:
    """Pure HTML extraction. No network access and no fabricated source values."""

    @staticmethod
    def discover_experience_urls(html: str, base_url: str) -> List[str]:
        soup = BeautifulSoup(html, "lxml")
        host = urlparse(base_url).netloc
        found: List[str] = []
        seen = set()
        for anchor in soup.select("a[href]"):
            href = urljoin(base_url, anchor.get("href", ""))
            parsed = urlparse(href)
            if parsed.netloc != host or not parsed.path.startswith("/single/"):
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
    def discover_company_entries(html: str, base_url: str) -> List[dict]:
        """Return company detail links with source-advertised interview counts."""
        soup = BeautifulSoup(html, "lxml")
        base_host = urlparse(base_url).netloc.casefold()
        found: List[dict] = []
        seen = set()

        for anchor in soup.select("a[href]"):
            href = urljoin(base_url, anchor.get("href", ""))
            parsed = urlparse(href)
            path = parsed.path.rstrip("/")
            if (
                parsed.scheme not in {"http", "https"}
                or parsed.netloc.casefold() != base_host
                or not re.fullmatch(r"/companies/[^/]+", path, re.I)
            ):
                continue

            label = ExtractorEngine._text(anchor)
            count = re.search(r"\b([1-9]\d*)\s+interviews?\b", label, re.I)
            if not count:
                continue

            company_node = anchor.select_one("h1, h2, h3, h4, strong")
            company = ExtractorEngine._text(company_node)
            if not company:
                lines = [
                    line.strip()
                    for line in anchor.get_text("\n", strip=True).splitlines()
                    if line.strip()
                ]
                company = next(
                    (
                        line for line in lines
                        if not re.search(
                            r"\binterviews?\b|\bview details\b|\binterview campus\b",
                            line,
                            re.I,
                        )
                    ),
                    path.rsplit("/", 1)[-1].replace("-", " ").title(),
                )

            clean = href.split("#", 1)[0].split("?", 1)[0].rstrip("/")
            if clean in seen:
                continue
            seen.add(clean)
            found.append(
                {
                    "company": company,
                    "url": clean,
                    "expected_interviews": int(count.group(1)),
                    "discovered_urls": [],
                    "discovered_count": 0,
                    "coverage_gap": int(count.group(1)),
                    "coverage_attempts": 0,
                }
            )

        return found

    @staticmethod
    def discover_company_urls(html: str, base_url: str) -> List[str]:
        """Backward-compatible company URL helper."""
        return [
            entry["url"]
            for entry in ExtractorEngine.discover_company_entries(html, base_url)
        ]

    @staticmethod
    def _label_values(soup: BeautifulSoup, label: str) -> List[str]:
        body = soup.get_text("\n", strip=True)
        pattern = rf"(?im)^\s*{re.escape(label)}\s*:\s*(.+?)\s*$"
        return [match.group(1).strip() for match in re.finditer(pattern, body)]

    @staticmethod
    def _label_value(soup: BeautifulSoup, label: str) -> Optional[str]:
        values = ExtractorEngine._label_values(soup, label)
        return values[0] if values else None

    @staticmethod
    def _numeric_label_value(soup: BeautifulSoup, label: str) -> Optional[float]:
        for value in ExtractorEngine._label_values(soup, label):
            number = ExtractorEngine._cgpa(value)
            if number is not None:
                return number
        return None

    @staticmethod
    def _first_match(soup: BeautifulSoup, selectors: List[str]) -> Optional[str]:
        for selector in selectors:
            value = ExtractorEngine._text(soup.select_one(selector))
            if value:
                return value
        return None

    @staticmethod
    def _unique(items: List[str]) -> List[str]:
        result = []
        seen = set()
        for item in items:
            value = re.sub(r"\s+", " ", item).strip()
            key = value.casefold()
            if value and key not in seen:
                seen.add(key)
                result.append(value)
        return result

    @staticmethod
    def _cgpa(value: Optional[str]) -> Optional[float]:
        if not value:
            return None
        match = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*(?:/\s*10)?\s*", value)
        return float(match.group(1)) if match else None

    @staticmethod
    def _header_fallbacks(soup: BeautifulSoup, body: str):
        lines = [line.strip() for line in body.splitlines() if line.strip()]
        h1 = soup.find("h1")
        # Current PICT Live pages append status badges (for example, "Fresh")
        # to this label. Match the stable prefix instead of requiring an exact line.
        header_index = next(
            (
                i
                for i, line in enumerate(lines)
                if re.match(r"^interview\s+experience\b", line, re.I)
            ),
            None,
        )

        author = ExtractorEngine._first_match(
            soup, [".author-name", ".candidate-name", "[data-testid='author-name']"]
        )
        profile_author = None
        profile_href = None

        if h1 is not None:
            for anchor in h1.find_all_next("a", href=True):
                href = anchor.get("href", "")
                value = ExtractorEngine._text(anchor)
                if not value or value.casefold() in {"profile", "user"}:
                    continue
                if "/profile/" in href or "/user/" in href:
                    profile_author = value
                    profile_href = href
                    break

        if header_index is not None:
            window = lines[header_index + 1 : header_index + 12]
            if not profile_author:
                for value in window:
                    if value:
                        matching_anchor = next(
                            (
                                anchor for anchor in soup.select("a[href*='/profile/'], a[href*='/user/']")
                                if ExtractorEngine._text(anchor) == value
                                and ("/profile/" in anchor.get("href", "") or "/user/" in anchor.get("href", ""))
                            ),
                            None,
                        )
                        if matching_anchor is not None:
                            profile_author = value
                            profile_href = matching_anchor.get("href")
                            break
            if not author:
                author = profile_author or (window[0] if window else None)

            if author and author in window:
                start = window.index(author) + 1
                candidates = window[start:]
            elif profile_author and profile_author in window:
                start = window.index(profile_author) + 1
                candidates = window[start:]
            else:
                candidates = window[1:]

            candidates = [
                value for value in candidates
                if value.casefold() not in {"company page", "read story"}
                and not re.search(r"\b[\d,]+\s+reads?\b", value, re.I)
                and not re.search(r"\b[\d,]+\s+min(?:ute)?s?\s+read\b", value, re.I)
                and not re.search(
                    r"\b(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday),\s+",
                    value,
                    re.I,
                )
            ]

            company_role_candidates = [
                value for value in candidates if not re.search(r"\b20\d{2}\b", value)
            ]

            header_company = company_role_candidates[0] if company_role_candidates else None
            header_role = company_role_candidates[1] if len(company_role_candidates) > 1 else None

            batch_line = next(
                (value for value in candidates if re.search(r"\b20\d{2}\b", value)),
                None,
            )
            header_batch = None
            header_branch = None
            if batch_line:
                year = re.search(r"\b(20\d{2})\b", batch_line)
                if year:
                    header_batch = year.group(1)
                    branch_value = re.sub(r"\b20\d{2}\b", "", batch_line).strip(" |/-")
                    if branch_value:
                        header_branch = branch_value

            company = header_company or ExtractorEngine._label_value(soup, "Company")
            role = header_role or ExtractorEngine._label_value(soup, "Role")
            branch = header_branch or ExtractorEngine._label_value(soup, "Branch")
            batch = (
                header_batch
                or ExtractorEngine._label_value(soup, "Batch")
                or ExtractorEngine._label_value(soup, "Batch/Year of Graduation")
            )
        else:
            company = ExtractorEngine._label_value(soup, "Company")
            role = ExtractorEngine._label_value(soup, "Role")
            branch = ExtractorEngine._label_value(soup, "Branch")
            batch = (
                ExtractorEngine._label_value(soup, "Batch")
                or ExtractorEngine._label_value(soup, "Batch/Year of Graduation")
            )

        mode = ExtractorEngine._label_value(soup, "Mode")
        location = ExtractorEngine._label_value(soup, "Location")
        return company, role, branch, batch, mode, location, author, profile_href

    @staticmethod
    def parse_interview_page(html_content: str, source_url: str = "") -> Optional[Interview]:
        if not html_content or len(html_content.strip()) < 100:
            return None

        soup = BeautifulSoup(html_content, "lxml")
        # PICT's current article template intentionally has no h1: its visible
        # article title is an h2, while the page title lives in <title>. Accept
        # that template only when the article carries the known experience marker.
        article = soup.find("article")
        has_h1 = soup.find("h1") is not None
        article_text = ExtractorEngine._text(article)
        is_pict_article = bool(
            article
            and soup.find("header")
            and re.search(r"\\bInterview\\s+Experience\\b", article_text, re.I)
        )
        if not has_h1 and not is_pict_article:
            return None

        body = (article or soup).get_text("\\n", strip=True)
        (
            company,
            role,
            branch,
            batch,
            mode,
            location,
            author,
            author_profile_url,
        ) = ExtractorEngine._header_fallbacks(soup, body)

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
            technologies.extend(ExtractorEngine._text(node) for node in soup.select(selector))

        round_heads = soup.find_all(re.compile(r"^h[1-6]$"))
        rounds: List[RoundDetail] = []
        questions: List[str] = []

        for heading in round_heads:
            round_name = ExtractorEngine._text(heading)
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

                text = ExtractorEngine._text(sibling)
                if text:
                    description_parts.append(text)

                for li in sibling.select("li"):
                    li_text = ExtractorEngine._text(li)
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
                    questions=ExtractorEngine._unique(round_questions),
                )
            )

        for node in soup.select(".question, .asked-question"):
            text = ExtractorEngine._text(node)
            if 12 <= len(text) <= 600:
                questions.append(text)

        for node in soup.select("li"):
            text = ExtractorEngine._text(node)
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
            heading_text = ExtractorEngine._text(heading).casefold()
            if any(word in heading_text for word in ("tip", "advice", "takeaway", "suggestion")):
                sibling = heading.find_next_sibling()
                if sibling:
                    tips.extend(ExtractorEngine._text(li) for li in sibling.select("li"))

        comments = []
        for node in soup.select(".comment, .user-comment, [data-testid*='comment']"):
            text = ExtractorEngine._text(node)
            if text:
                comments.append(Comment(text=text))

        canonical = soup.select_one("link[rel='canonical']")
        candidate_source_url = (
            (canonical.get("href") if canonical else None) or source_url
        )
        source_host = urlparse(source_url).netloc.casefold()
        if urlparse(candidate_source_url).netloc.casefold() == source_host:
            source_url = candidate_source_url

        if not company:
            return None

        if author_profile_url:
            resolved_profile_url = urljoin(source_url, author_profile_url)
            if urlparse(resolved_profile_url).netloc.casefold() == source_host:
                author_profile_url = resolved_profile_url
            else:
                author_profile_url = None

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
            cgpa=ExtractorEngine._numeric_label_value(soup, "CGPA"),
            rounds=rounds,
            technologies=ExtractorEngine._unique(technologies),
            questions=ExtractorEngine._unique(questions + [q for item in rounds for q in item.questions]),
            tips=ExtractorEngine._unique(tips),
            comments=comments,
            author=author,
            author_profile_url=author_profile_url,
            reads=reads,
        )

    @staticmethod
    def parse_profile(html_content: str, username_or_email: str) -> Profile:
        soup = BeautifulSoup(html_content, "lxml")
        name = ExtractorEngine._first_match(
            soup, ["h1", ".profile-name", "[data-testid='profile-name']"]
        )
        email = (
            username_or_email
            if "@" in username_or_email
            else ExtractorEngine._label_value(soup, "Email")
        )
        return Profile(
            name=name or username_or_email,
            college=ExtractorEngine._label_value(soup, "College"),
            branch=ExtractorEngine._label_value(soup, "Branch"),
            cgpa=ExtractorEngine._numeric_label_value(soup, "CGPA"),
            email=email,
        )
