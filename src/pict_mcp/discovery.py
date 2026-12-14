from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

from .store import canonicalize_url, slugify


@dataclass
class DiscoveryResult:
    urls: set[str] = field(default_factory=set)
    expected_by_company: dict[str, int] = field(default_factory=dict)
    urls_by_company: dict[str, set[str]] = field(default_factory=dict)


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
        except Exception:
            continue
        pages, children = _sitemap_urls(content, base_url)
        result.urls.update(pages)
        pending.extend(child for child in children if child not in visited)
    try:
        directory = await crawler.fetch(urljoin(base_url.rstrip("/") + "/", "companies"))
    except Exception:
        return result
    for entry in discover_company_entries(directory, base_url):
        company_urls = set()
        try:
            company_html = await crawler.fetch(entry["url"])
            company_urls = discover_experience_urls(company_html, base_url)
        except Exception:
            pass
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

    directory = await crawler.fetch(urljoin(base_url.rstrip("/") + "/", "companies"))
    entries = discover_company_entries(directory, base_url)
    matches = [item for item in entries if item["slug"].startswith(wanted)]
    if not matches:
        matches = [item for item in entries if wanted in item["slug"]]
    if require_unique_match:
        exact = [item for item in matches if item["slug"] == wanted]
        matches = exact or matches
        if len(matches) != 1:
            return result

    for entry in matches:
        try:
            html = await crawler.fetch(entry["url"])
            urls = discover_experience_urls(html, base_url)
        except Exception:
            urls = set()
        result.urls.update(urls)
        result.expected_by_company[entry["company"]] = entry["expected_interviews"]
        result.urls_by_company[entry["company"]] = urls
    return result
