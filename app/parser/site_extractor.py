from __future__ import annotations

import json
import re
from typing import Any, Dict, List
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup
from pydantic import BaseModel, Field


class CrawledPage(BaseModel):
    url: str
    title: str = ""
    text: str = ""
    markdown: str = ""
    headings: List[str] = Field(default_factory=list)
    links: List[str] = Field(default_factory=list)
    tables: List[List[List[str]]] = Field(default_factory=list)
    json_ld: List[Dict[str, Any]] = Field(default_factory=list)
    page_type: str = "unknown"
    summary: str = ""
    facts: List[Dict[str, str]] = Field(default_factory=list)

    def retrieval_text(self) -> str:
        table_text = [
            " | ".join(cell for cell in row)
            for table in self.tables
            for row in table
        ]
        structured_text = [
            json.dumps(item, ensure_ascii=False, sort_keys=True)
            for item in self.json_ld
        ]
        fact_text = [
            f"{item.get('label', '')}: {item.get('value', '')} "
            f"(evidence: {item.get('evidence', '')})"
            for item in self.facts
        ]
        return "\n".join(
            part for part in [
                self.title,
                self.text,
                self.markdown,
                "\n".join(self.headings),
                "\n".join(table_text),
                "\n".join(structured_text),
                "\n".join(fact_text),
            ] if part
        )


class SiteExtractor:
    """Extracts source-visible content without assuming a site's business schema."""

    NON_HTML_SUFFIXES = (
        ".css", ".js", ".png", ".jpg", ".jpeg", ".gif", ".svg", ".ico",
        ".woff", ".woff2", ".ttf", ".map", ".mp4", ".webm", ".zip",
    )

    @staticmethod
    def _same_origin(url: str, base_url: str) -> bool:
        left, right = urlparse(url), urlparse(base_url)
        return (
            left.scheme in {"http", "https"}
            and left.netloc.casefold() == right.netloc.casefold()
        )

    @staticmethod
    def _infer_page_type(url: str, title: str, headings: List[str]) -> str:
        parsed = urlparse(url)
        route = parsed.path.casefold().strip("/")
        text = " ".join([route, title, *headings]).casefold()
        if not route:
            return "home"
        if any(token in text for token in ("dashboard", "overview")):
            return "dashboard"
        if any(token in text for token in ("statistic", "placement-rate", "analytics", "report")):
            return "statistics"
        if any(token in text for token in ("student", "candidate", "profile")):
            return "student_profile"
        if any(token in text for token in ("company", "recruiter", "employer")):
            return "company"
        if any(token in text for token in ("drive", "job", "opportunit", "opening", "vacanc")):
            return "opportunities"
        if any(token in text for token in ("placement", "placed", "offer")):
            return "placement"
        if any(token in text for token in ("about", "contact", "faq", "help")):
            return "information"
        return "unknown"

    @classmethod
    def extract(
        cls,
        url: str,
        html: str,
        markdown: str = "",
        base_url: str | None = None,
    ) -> CrawledPage:
        base = base_url or url
        soup = BeautifulSoup(html or "", "lxml")

        title_node = soup.find("title") or soup.find("h1")
        title = title_node.get_text(" ", strip=True) if title_node else ""
        headings = [
            node.get_text(" ", strip=True)
            for node in soup.find_all(re.compile(r"^h[1-6]$"))
            if node.get_text(" ", strip=True)
        ]

        links: List[str] = []
        seen_links = set()
        for anchor in soup.select("a[href]"):
            raw = (anchor.get("href") or "").strip()
            if not raw or raw.startswith(("mailto:", "tel:", "javascript:")):
                continue
            target = urljoin(url, raw).split("#", 1)[0]
            parsed = urlparse(target)
            if (
                not cls._same_origin(target, base)
                or parsed.path.lower().endswith(cls.NON_HTML_SUFFIXES)
            ):
                continue
            if target not in seen_links:
                seen_links.add(target)
                links.append(target)

        tables: List[List[List[str]]] = []
        for table in soup.find_all("table"):
            rows = []
            for row in table.find_all("tr"):
                cells = [
                    cell.get_text(" ", strip=True)
                    for cell in row.find_all(["th", "td"])
                ]
                if any(cells):
                    rows.append(cells)
            if rows:
                tables.append(rows)

        json_ld: List[Dict[str, Any]] = []
        for script in soup.select('script[type="application/ld+json"]'):
            raw_json = script.string or script.get_text()
            try:
                payload = json.loads(raw_json)
            except (TypeError, json.JSONDecodeError):
                continue
            candidates = payload if isinstance(payload, list) else [payload]
            json_ld.extend(item for item in candidates if isinstance(item, dict))

        for node in soup(["script", "style", "noscript", "svg"]):
            node.decompose()
        text = re.sub(r"\n{3,}", "\n\n", soup.get_text("\n", strip=True))
        text = re.sub(r"[ \t]{2,}", " ", text).strip()

        return CrawledPage(
            url=url,
            title=title,
            text=text,
            markdown=markdown or text,
            headings=headings,
            links=links,
            tables=tables,
            json_ld=json_ld,
            page_type=cls._infer_page_type(url, title, headings),
        )
