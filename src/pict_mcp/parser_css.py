from __future__ import annotations

import hashlib
import re
from urllib.parse import urlparse

from bs4 import BeautifulSoup
from crawl4ai import JsonCssExtractionStrategy

from .models import Interview, RoundDetail
from .parser_helpers import ParserHelpers


HEADINGS = "h1,h2,h3,h4,h5,h6"
QUESTION = re.compile(r"\b(explain|what|how|difference|design|find|write|implement|calculate|reverse|detect|add)\b", re.I)
ROUND = re.compile(r"\b(round|online assessment|oa|technical|hr|managerial|coding|machine coding)\b", re.I)


def fragments(name, selector):
    return {"name": name, "selector": selector, "type": "list",
            "fields": [{"name": "html", "type": "html"}]}


SCHEMA = {
    "name": "PICT interview record",
    "baseSelector": "html",
    "fields": [
        {"name": "article", "selector": "article", "type": "html"},
        {"name": "body", "selector": "body", "type": "html"},
        {"name": "header", "selector": "header", "type": "text"},
        {"name": "title", "selector": "h1", "type": "text"},
        {"name": "canonical", "selector": "link[rel=canonical]", "type": "attribute", "attribute": "href"},
        fragments("technologies", ".tech-tag, .technology, .skill-tag, [data-testid=technology]"),
        fragments("questions", ".question, .asked-question"),
        fragments("list_items", "li"),
        {"name": "sections", "selector": "*:has(> h1, > h2, > h3, > h4, > h5, > h6)",
         "type": "nested_list", "fields": [fragments("blocks", ":scope > *")]},
    ],
}


def _node(fragment):
    soup = BeautifulSoup(fragment, "lxml")
    return soup.body.find(recursive=False) if soup.body else None


def _texts(rows):
    return [ParserHelpers._text(_node(row["html"])) for row in rows]


def _questions(items):
    return [text for text in items if 12 <= len(text) <= 600 and ("?" in text or QUESTION.search(text))]


def parse_css(html: str, url: str) -> Interview | None:
    """Build a candidate record from CSS-selected fields and ordered content blocks."""
    if len(html.strip()) < 100:
        return None
    rows = JsonCssExtractionStrategy(SCHEMA).extract(url, html)
    if not rows:
        return None
    row = rows[0]
    article = BeautifulSoup(row.get("article") or "", "lxml")
    if not row.get("title") and not (row.get("article") and row.get("header") and
                                      re.search(r"\bInterview\s+Experience\b", article.get_text(" "), re.I)):
        return None
    body = BeautifulSoup(row.get("body") or "", "lxml")
    text = (article if row.get("article") else body).get_text("\n", strip=True)
    company, role, branch, batch, mode, location = ParserHelpers._header_fallbacks(body, text)
    if not article.select_one("header"):
        # Older reports use explicit labelled values instead of the byline/header layout.
        company = ParserHelpers._label_value(body, "Company") or company
        role = ParserHelpers._label_value(body, "Role") or role
        branch = ParserHelpers._label_value(body, "Branch") or branch
        batch = (ParserHelpers._label_value(body, "Batch") or
                 ParserHelpers._label_value(body, "Batch/Year of Graduation") or batch)
    if not company:
        return None

    rounds, tips = [], []
    for section in row.get("sections", []):
        blocks = [_node(item["html"]) for item in section.get("blocks", [])]
        for index, heading in enumerate(blocks):
            if not heading or heading.name not in HEADINGS.split(","):
                continue
            name = ParserHelpers._text(heading)
            siblings = []
            for block in blocks[index + 1:index + 16]:
                if block and block.name in HEADINGS.split(","):
                    break
                if block:
                    siblings.append(block)
            if any(word in name.casefold() for word in ("tip", "advice", "takeaway", "suggestion")) and siblings:
                tips.extend(ParserHelpers._text(item) for item in siblings[0].select("li"))
            description = " ".join(ParserHelpers._text(block) for block in siblings).strip()
            if not ROUND.search(name) or len(description) < 20:
                continue
            duration = re.search(r"\b\d+\s*(?:mins?|minutes?|hours?|hrs?)\b", description, re.I)
            questions = _questions([ParserHelpers._text(item) for block in siblings for item in block.select("li")])
            rounds.append(RoundDetail(round_number=len(rounds) + 1, round_name=name,
                                      duration=duration.group() if duration else None,
                                      description=description[:4000], questions=ParserHelpers._unique(questions)))

    questions = [item for item in _texts(row.get("questions", [])) if 12 <= len(item) <= 600]
    questions.extend(_questions(_texts(row.get("list_items", []))))
    questions.extend(question for item in rounds for question in item.questions)
    date = re.search(r"\b(?:(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday),\s+)?[A-Z][a-z]+\s+\d{1,2},\s+\d{4}\b", text)
    reads = re.search(r"([\d,]+)\s+reads?\b", text, re.I)
    canonical = row.get("canonical")
    if canonical and urlparse(canonical).netloc.casefold() == urlparse(url).netloc.casefold():
        url = canonical
    return Interview(id=f"pict-{hashlib.sha1(url.encode('utf-8')).hexdigest()[:16]}", source_url=url,
                     company=company, role=role, batch=batch, branch=branch, mode=mode, location=location,
                     date=date.group() if date else None, reads=int(reads.group(1).replace(",", "")) if reads else None,
                     rounds=rounds, technologies=ParserHelpers._unique(_texts(row.get("technologies", []))),
                     questions=ParserHelpers._unique(questions), tips=ParserHelpers._unique(tips))
