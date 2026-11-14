from __future__ import annotations

import hashlib
import re
from typing import Any
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

from pict_mcp.models import Comment, Interview, RoundDetail


class Parser:
    """Pure PICT HTML parser. No network calls and no author/CGPA profile data."""

    @staticmethod
    def _text(node: Any) -> str:
        return node.get_text(" ", strip=True) if node else ""

    @staticmethod
    def _unique(values: list[str]) -> list[str]:
        result: list[str] = []
        seen: set[str] = set()
        for value in values:
            clean = re.sub(r"\s+", " ", value or "").strip()
            if clean and clean.casefold() not in seen:
                seen.add(clean.casefold())
                result.append(clean)
        return result

    @staticmethod
    def canonicalize_url(url: str) -> str:
        parsed = urlparse(url.strip())
        path = re.sub(r"/+", "/", parsed.path or "/").rstrip("/")
        return f"{parsed.scheme.casefold()}://{parsed.netloc.casefold()}{path}"

    @staticmethod
    def discover_experience_urls(html: str, base_url: str) -> list[str]:
        soup = BeautifulSoup(html or "", "lxml")
        host = urlparse(base_url).netloc.casefold()
        found: list[str] = []
        seen: set[str] = set()
        for anchor in soup.select("a[href]"):
            candidate = urljoin(base_url, anchor.get("href", ""))
            parsed = urlparse(candidate)
            if parsed.scheme not in {"http", "https"} or parsed.netloc.casefold() != host:
                continue
            if not parsed.path.startswith("/single/"):
                continue
            clean = Parser.canonicalize_url(candidate)
            if clean not in seen:
                seen.add(clean)
                found.append(clean)
        return found

    @staticmethod
    def discover_company_entries(html: str, base_url: str) -> list[dict]:
        soup = BeautifulSoup(html or "", "lxml")
        host = urlparse(base_url).netloc.casefold()
        entries: list[dict] = []
        seen: set[str] = set()
        for anchor in soup.select("a[href]"):
            candidate = urljoin(base_url, anchor.get("href", ""))
            parsed = urlparse(candidate)
            path = parsed.path.rstrip("/")
            if parsed.scheme not in {"http", "https"} or parsed.netloc.casefold() != host:
                continue
            if not re.fullmatch(r"/companies/[^/]+", path, re.I):
                continue
            label = Parser._text(anchor)
            count = re.search(r"\b([1-9]\d*)\s+interviews?\b", label, re.I)
            if not count:
                continue
            company_node = anchor.select_one("h1, h2, h3, h4, strong")
            lines = [line.strip() for line in anchor.get_text("\n", strip=True).splitlines() if line.strip()]
            company = Parser._text(company_node) or next(
                (line for line in lines if not re.search(r"interviews?|view details", line, re.I)),
                path.rsplit("/", 1)[-1].replace("-", " ").title(),
            )
            clean = Parser.canonicalize_url(candidate)
            if clean in seen:
                continue
            seen.add(clean)
            entries.append({
                "company": company, "url": clean,
                "expected_interviews": int(count.group(1)),
                "discovered_urls": [], "discovered_count": 0,
                "coverage_gap": int(count.group(1)),
            })
        return entries

    @staticmethod
    def _label(soup: BeautifulSoup, label: str) -> str | None:
        body = soup.get_text("\n", strip=True)
        match = re.search(rf"(?im)^\s*{re.escape(label)}\s*:\s*(.+?)\s*$", body)
        return match.group(1).strip() if match else None

    @staticmethod
    def _header(soup: BeautifulSoup) -> tuple[str | None, str | None, str | None, str | None, str | None, str | None]:
        lines = [line.strip() for line in soup.get_text("\n", strip=True).splitlines() if line.strip()]
        marker = next((i for i, line in enumerate(lines) if re.match(r"^interview\s+experience\b", line, re.I)), None)
        company = role = batch = branch = mode = location = None
        if marker is not None:
            window = lines[marker + 1: marker + 12]
            personal_names = {
                Parser._text(node) for node in soup.select(
                    ".author-name, .candidate-name, [data-testid='author-name'], a[href*='/profile/'], a[href*='/user/']"
                )
            }
            personal_names.discard("")
            labeled_fields = any(
                re.match(r"(?i)^(company|role|batch|branch|mode|location)\s*:", line)
                for line in window
            )
            if personal_names:
                candidates = [line for line in window if line not in personal_names]
            elif labeled_fields:
                candidates = window
            else:
                candidates = window[1:] if window else []
            candidates = [
                line for line in candidates
                if not re.match(r"(?i)^(company|role|batch|branch|mode|location)\s*:", line)
                and line.casefold() not in {"company page", "read story"}
                and not re.search(r"\b[\d,]+\s+reads?\b", line, re.I)
                and not re.search(r"\b\d+\s+mins?\s+read\b", line, re.I)
            ]
            company_role = [line for line in candidates if not re.search(r"\b20\d{2}\b", line)]
            company = company_role[0] if company_role else None
            role = company_role[1] if len(company_role) > 1 else None
            year_line = next((line for line in candidates if re.search(r"\b20\d{2}\b", line)), None)
            if year_line:
                year = re.search(r"\b(20\d{2})\b", year_line)
                batch = year.group(1) if year else None
                branch = re.sub(r"\b20\d{2}\b", "", year_line).strip(" |/-") or None
        company = Parser._label(soup, "Company") or company
        role = Parser._label(soup, "Role") or role
        batch = Parser._label(soup, "Batch") or Parser._label(soup, "Batch/Year of Graduation") or batch
        branch = Parser._label(soup, "Branch") or branch
        mode = Parser._label(soup, "Mode") or mode
        location = Parser._label(soup, "Location") or location
        return company, role, batch, branch, mode, location

    @staticmethod
    def parse_interview_page(html: str, source_url: str) -> Interview | None:
        if not html or len(html.strip()) < 100:
            return None
        soup = BeautifulSoup(html, "lxml")
        article = soup.find("article")
        article_text = Parser._text(article)
        recognized_article = bool(article and soup.find("header") and
                                  re.search(r"\bInterview\s+Experience\b", article_text, re.I))
        if not soup.find("h1") and not recognized_article:
            return None
        body = (article or soup).get_text("\n", strip=True)
        company, role, batch, branch, mode, location = Parser._header(soup)
        if not company:
            return None
        date_match = re.search(
            r"\b(?:(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday),\s+)?"
            r"[A-Z][a-z]+\s+\d{1,2},\s+\d{4}\b", body
        )
        reads_match = re.search(r"([\d,]+)\s+reads?\b", body, re.I)
        tech = []
        for selector in (".tech-tag", ".technology", ".skill-tag", "[data-testid='technology']"):
            tech.extend(Parser._text(node) for node in soup.select(selector))

        rounds: list[RoundDetail] = []
        questions: list[str] = []
        for heading in soup.find_all(re.compile(r"^h[1-6]$")):
            name = Parser._text(heading)
            if not re.search(r"\b(round|online assessment|oa|technical|hr|managerial|coding|machine coding)\b", name, re.I):
                continue
            descriptions: list[str] = []
            round_questions: list[str] = []
            sibling = heading.find_next_sibling()
            for _ in range(15):
                if sibling is None or getattr(sibling, "name", None) in {f"h{i}" for i in range(1, 7)}:
                    break
                text = Parser._text(sibling)
                if text:
                    descriptions.append(text)
                for item in sibling.select("li"):
                    value = Parser._text(item)
                    if 12 <= len(value) <= 600 and ("?" in value or re.search(
                        r"\b(explain|what|how|difference|design|find|write|implement|calculate|reverse|detect)\b", value, re.I
                    )):
                        round_questions.append(value)
                sibling = sibling.find_next_sibling()
            description = " ".join(descriptions).strip()
            if len(description) < 20:
                continue
            duration = re.search(r"\b\d+\s*(?:mins?|minutes?|hours?|hrs?)\b", description, re.I)
            rounds.append(RoundDetail(
                round_number=len(rounds) + 1, round_name=name,
                duration=duration.group(0) if duration else None,
                description=description[:4000],
                questions=Parser._unique(round_questions),
            ))

        for node in soup.select(".question, .asked-question, li"):
            value = Parser._text(node)
            if 12 <= len(value) <= 600 and ("?" in value or re.search(
                r"\b(explain|what|how|difference|design|find|write|implement|calculate|reverse|detect|add)\b", value, re.I
            )):
                questions.append(value)
        tips: list[str] = []
        for heading in soup.find_all(re.compile(r"^h[1-6]$")):
            if any(word in Parser._text(heading).casefold() for word in ("tip", "advice", "takeaway", "suggestion")):
                sibling = heading.find_next_sibling()
                if sibling:
                    tips.extend(Parser._text(li) for li in sibling.select("li"))
        comments = [Comment(text=Parser._text(node)) for node in
                    soup.select(".comment, .user-comment, [data-testid*='comment']")
                    if Parser._text(node)]
        canonical = soup.select_one("link[rel='canonical']")
        candidate = urljoin(source_url, canonical.get("href")) if canonical and canonical.get("href") else source_url
        if urlparse(candidate).netloc.casefold() == urlparse(source_url).netloc.casefold():
            source_url = candidate.rstrip("/")
        stable_id = hashlib.sha1(source_url.encode("utf-8")).hexdigest()[:16]
        return Interview(
            id=f"pict-{stable_id}", source_url=source_url, company=company, role=role,
            location=location, date=date_match.group(0) if date_match else None,
            batch=batch, branch=branch, mode=mode,
            rounds=rounds, technologies=Parser._unique(tech),
            questions=Parser._unique(questions + [q for item in rounds for q in item.questions]),
            tips=Parser._unique(tips), comments=comments,
            reads=int(reads_match.group(1).replace(",", "")) if reads_match else None,
        )
