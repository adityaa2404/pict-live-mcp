from __future__ import annotations

from dataclasses import dataclass, field
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

from pict_mcp.parser import Parser
from pict_mcp.store import canonicalize_url, slugify


@dataclass
class DiscoveryResult:
    urls: set[str] = field(default_factory=set)
    company_urls: dict[str, list[str]] = field(default_factory=dict)
    expected_by_company: dict[str, int] = field(default_factory=dict)
    company_names: dict[str, str] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)
    company_pages_total: int = 0
    company_pages_truncated: bool = False


def _same_host(url: str, base_url: str) -> bool:
    parsed, base = urlparse(url), urlparse(base_url)
    return parsed.scheme in {"http", "https"} and parsed.netloc.casefold() == base.netloc.casefold()


async def _company_listing(crawler, base_url: str) -> tuple[list[dict], list[str]]:
    try:
        html = await crawler.fetch(urljoin(base_url.rstrip("/") + "/", "companies"))
        return Parser.discover_company_entries(html, base_url), []
    except Exception as exc:
        return [], [f"companies listing: {exc}"]


async def discover_company(crawler, base_url: str, company: str) -> dict:
    """Discover only one selected company's experience URLs for the bounded agent crawl."""
    entries, errors = await _company_listing(crawler, base_url)
    wanted = slugify(company)
    exact = [item for item in entries if slugify(item["company"]) == wanted]
    matches = exact or [
        item for item in entries
        if slugify(item["company"]).startswith(wanted) or wanted.startswith(slugify(item["company"]))
    ]
    if len(matches) != 1:
        return {
            "company": None, "urls": [], "expected": None, "errors": errors,
            "known_companies": sorted(item["company"] for item in entries),
            "error": f"No unique company listing matched {company!r}.",
        }
    entry = matches[0]
    try:
        html = await crawler.fetch(entry["url"])
        urls = Parser.discover_experience_urls(html, base_url)
    except Exception as exc:
        urls = []
        errors.append(f"company page {entry['company']}: {exc}")
    return {
        "company": entry["company"], "urls": urls,
        "expected": entry["expected_interviews"], "errors": errors,
        "known_companies": sorted(item["company"] for item in entries),
    }


async def discover(crawler, base_url: str, max_company_pages: int = 150) -> DiscoveryResult:
    """Find experience URLs through sitemaps and company detail pages."""
    result = DiscoveryResult()
    base = base_url.rstrip("/")
    try:
        sitemap_html = await crawler.fetch(urljoin(base + "/", "sitemap.xml"))
        sitemap_urls = [
            loc.get_text(strip=True)
            for loc in BeautifulSoup(sitemap_html, "xml").find_all("loc")
        ]
        nested = [url for url in sitemap_urls if "sitemap" in urlparse(url).path.casefold()]
        result.urls.update(
            canonicalize_url(url) for url in sitemap_urls
            if "/single/" in urlparse(url).path and _same_host(url, base)
        )
        for nested_url in nested[:20]:
            if not _same_host(nested_url, base):
                continue
            try:
                nested_html = await crawler.fetch(nested_url)
                soup = BeautifulSoup(nested_html, "xml")
                result.urls.update(
                    canonicalize_url(loc.get_text(strip=True))
                    for loc in soup.find_all("loc")
                    if "/single/" in loc.get_text(strip=True)
                    and _same_host(loc.get_text(strip=True), base)
                )
            except Exception as exc:
                result.errors.append(f"sitemap {nested_url}: {exc}")
    except Exception as exc:
        result.errors.append(f"sitemap: {exc}")

    entries, listing_errors = await _company_listing(crawler, base)
    result.errors.extend(listing_errors)
    result.company_pages_total = len(entries)
    result.company_pages_truncated = len(entries) > max_company_pages
    for entry in entries[:max_company_pages]:
        name, key = entry["company"], slugify(entry["company"])
        result.expected_by_company[key] = entry["expected_interviews"]
        result.company_names[key] = name
        try:
            html = await crawler.fetch(entry["url"])
            urls = Parser.discover_experience_urls(html, base)
            result.company_urls[key] = urls
            result.urls.update(urls)
        except Exception as exc:
            result.company_urls[key] = []
            result.errors.append(f"company page {name}: {exc}")
    return result


def company_match(discovery: DiscoveryResult, company: str) -> tuple[str | None, list[str]]:
    wanted = slugify(company)
    if wanted in discovery.company_urls:
        return discovery.company_names.get(wanted, company), discovery.company_urls[wanted]
    matches = [
        key for key in discovery.company_urls
        if key.startswith(wanted) or wanted.startswith(key)
    ]
    if len(matches) == 1:
        key = matches[0]
        return discovery.company_names.get(key, company), discovery.company_urls[key]
    return None, []
