from __future__ import annotations

import logging
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup
from crawl4ai import JsonCssExtractionStrategy

from .store import canonicalize_url, slugify

logger = logging.getLogger(__name__)


@dataclass
class DiscoveryResult:
    urls: set[str] = field(default_factory=set)
    expected_by_company: dict[str, int] = field(default_factory=dict)
    urls_by_company: dict[str, set[str]] = field(default_factory=dict)
    css_comparison: dict[str, dict[str, int]] = field(default_factory=dict)


def _same_host(url: str, base_url: str) -> bool:
    parsed, base = urlparse(url), urlparse(base_url)
    return parsed.scheme in {"http", "https"} and parsed.netloc.casefold() == base.netloc.casefold()


def discover_experience_urls(html: str, base_url: str) -> set[str]:
    soup = BeautifulSoup(html or "", "lxml")
    found = set()
    for anchor in soup.select("a[href]"):
        url = urljoin(base_url, anchor["href"])
        if _same_host(url, base_url) and urlparse(url).path.startswith("/single/"):
            found.add(canonicalize_url(url))
    return found


def discover_company_entries(html: str, base_url: str) -> list[dict]:
    soup, entries, seen = BeautifulSoup(html or "", "lxml"), [], set()
    for anchor in soup.select("a[href]"):
        url = urljoin(base_url, anchor["href"])
        path = urlparse(url).path.rstrip("/")
        if not _same_host(url, base_url) or not re.fullmatch(r"/companies/[^/]+", path, re.I):
            continue
        count = re.search(r"\b(\d[\d,]*)\s+interviews?\b", anchor.get_text(" ", strip=True), re.I)
        if not count:
            continue
        heading = anchor.select_one("h1,h2,h3,h4,strong")
        company = heading.get_text(" ", strip=True) if heading else ""
        if not company:
            lines = [line.strip() for line in anchor.get_text("\n", strip=True).splitlines() if line.strip()]
            company = next((line for line in lines if not re.search(r"\binterviews?\b|view details", line, re.I)), "")
        company = company or path.rsplit("/", 1)[-1].replace("-", " ").title()
        clean = canonicalize_url(url)
        if clean not in seen:
            seen.add(clean)
            entries.append({"company": company, "slug": slugify(company), "url": clean,
                            "expected_interviews": int(count.group(1).replace(",", ""))})
    return entries


def _compare_css(result: DiscoveryResult, group: str, html: str, base_url: str,
                 expected: set[tuple[str, str]]) -> None:
    """Compare both extractors on the same HTML without changing crawl targets."""
    counts = result.css_comparison.setdefault(group, {
        "pages": 0, "matches": 0, "missing_from_css": 0, "extra_from_css": 0, "errors": 0,
    })
    counts["pages"] += 1
    is_directory = group == "directory"
    schema = {
        "name": "PICT company cards" if is_directory else "PICT interview links",
        "baseSelector": 'a[href*="companies/"]' if is_directory else 'a[href*="single/"]',
        "baseFields": [{"name": "href", "type": "attribute", "attribute": "href"}],
        "fields": [{"name": "company", "selector": "h1,h2,h3,h4,strong", "type": "text"}]
        if is_directory else [],
    }
    extracted = set()
    try:
        for row in JsonCssExtractionStrategy(schema).extract(base_url, html):
            url = urljoin(base_url, row["href"])
            if not _same_host(url, base_url):
                continue
            path = urlparse(url).path
            if is_directory:
                company = slugify(row.get("company") or "")
                if company and re.fullmatch(r"/companies/[^/]+", path.rstrip("/"), re.I):
                    extracted.add((canonicalize_url(url), company))
            elif path.startswith("/single/"):
                extracted.add((canonicalize_url(url), ""))
    except Exception as exc:
        counts["errors"] += 1
        logger.warning("Crawl4AI CSS comparison failed for %s: %s", group, type(exc).__name__)
        return
    counts["matches"] += len(expected & extracted)
    counts["missing_from_css"] += len(expected - extracted)
    counts["extra_from_css"] += len(extracted - expected)


async def _directory_entries(crawler, base_url: str, result: DiscoveryResult) -> list[dict]:
    url = urljoin(base_url.rstrip("/") + "/", "companies")
    try:
        html = await crawler.fetch(url)
    except Exception as exc:
        logger.warning("Could not fetch company directory %s: %s", url, exc)
        raise
    entries = discover_company_entries(html, base_url)
    _compare_css(result, "directory", html, base_url, {(entry["url"], entry["slug"]) for entry in entries})
    return entries


async def _company_interviews(crawler, url: str, base_url: str, result: DiscoveryResult) -> set[str]:
    try:
        html = await crawler.fetch(url)
        urls = discover_experience_urls(html, base_url)
    except Exception as exc:
        logger.warning("Could not read company listing %s: %s", url, exc)
        return set()
    _compare_css(result, "interview_listings", html, base_url, {(link, "") for link in urls})
    return urls


def _sitemap_urls(xml_text: str, base_url: str) -> tuple[list[str], list[str]]:
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return [], []
    pages, children = [], []
    for node in root.iter():
        if node.tag.rsplit("}", 1)[-1] != "loc" or not node.text:
            continue
        url = node.text.strip()
        if not _same_host(url, base_url):
            continue
        if urlparse(url).path.casefold().endswith(".xml"):
            children.append(url)
        elif "/single/" in urlparse(url).path:
            pages.append(canonicalize_url(url))
    return pages, children


async def discover(crawler, base_url: str) -> DiscoveryResult:
    """Read sitemap(s) first, then /companies and each company page."""
    result = DiscoveryResult()
    pending = [urljoin(base_url.rstrip("/") + "/", "sitemap.xml")]
    visited = set()
    while pending and len(visited) < 20:
        sitemap = pending.pop(0)
        if sitemap in visited:
            continue
        visited.add(sitemap)
        try:
            content = await crawler.fetch(sitemap)
        except Exception as exc:
            logger.warning("Could not fetch sitemap %s: %s", sitemap, exc)
            continue
        pages, children = _sitemap_urls(content, base_url)
        result.urls.update(pages)
        pending.extend(child for child in children if child not in visited)
    try:
        entries = await _directory_entries(crawler, base_url, result)
    except Exception:
        return result
    for entry in entries:
        company_urls = await _company_interviews(crawler, entry["url"], base_url, result)
        result.expected_by_company[entry["company"]] = entry["expected_interviews"]
        result.urls_by_company[entry["company"]] = company_urls
        result.urls.update(company_urls)
    return result


async def discover_company(
    crawler, base_url: str, company_name: str, *, require_unique_match: bool = False,
) -> DiscoveryResult:
    """Discover experience pages only for one named company."""
    wanted = slugify(company_name)
    result = DiscoveryResult()
    if not wanted:
        return result

    entries = await _directory_entries(crawler, base_url, result)
    matches = [item for item in entries if item["slug"].startswith(wanted)]
    if not matches:
        matches = [item for item in entries if wanted in item["slug"]]
    if require_unique_match:
        exact = [item for item in matches if item["slug"] == wanted]
        matches = exact or matches
        if len(matches) != 1:
            return result

    for entry in matches:
        urls = await _company_interviews(crawler, entry["url"], base_url, result)
        result.urls.update(urls)
        result.expected_by_company[entry["company"]] = entry["expected_interviews"]
        result.urls_by_company[entry["company"]] = urls
    return result
