from __future__ import annotations

import asyncio
import hashlib
import re
from typing import List, Optional
from urllib.parse import quote, urljoin, urlparse
from xml.etree import ElementTree

from app.browser.navigation import NavigationEngine
from app.cache.manager import cache_manager
from app.config.settings import settings
from app.models.schemas import Interview, Profile
from app.parser.extractor import ExtractorEngine
from app.services.search import SearchEngine
from app.utils.logger import logger


PARTIAL_CACHE_TTL_SECONDS = 180


class PICTLiveClient:
    """Live PICT Live client with bounded concurrency and TTL caching."""

    def __init__(self) -> None:
        self.base_url = settings.pict_live_base_url.rstrip("/")
        parsed = urlparse(self.base_url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("PICT_LIVE_BASE_URL must be a valid http(s) URL.")
        self._scope = hashlib.sha1(self.base_url.casefold().encode("utf-8")).hexdigest()[:12]
        # Bump both keys when discovery/extraction coverage changes so old,
        # incomplete URL lists and interview indexes cannot mask the new crawl.
        self.urls_key = f"pict-live:experience-urls:v3:{self._scope}"
        self.data_key = f"pict-live:experiences:v5:{self._scope}"
        self.profile_key_prefix = f"pict-live:profile:v2:{self._scope}:"
        self._crawl_lock = asyncio.Lock()

    async def _fetch(self, url: str) -> str:
        return await NavigationEngine.fetch_page_html(url)

    @staticmethod
    def _validated_cached_interviews(cached: object) -> Optional[List[Interview]]:
        """Deserialize a non-empty cached dataset, ignoring malformed cache values."""
        if not isinstance(cached, list) or not cached:
            return None
        try:
            return [Interview.model_validate(item) for item in cached]
        except Exception as exc:
            logger.warning(f"Ignoring invalid cached interview data: {exc}")
            return None

    @staticmethod
    def _same_host(url: str, base_url: str) -> bool:
        return urlparse(url).netloc.casefold() == urlparse(base_url).netloc.casefold()

    async def _discover_from_sitemap(self, sitemap_url: str) -> set[str]:
        discovered: set[str] = set()
        queue = [sitemap_url]
        seen: set[str] = set()

        while queue and len(seen) < 100:
            current = queue.pop(0)
            if current in seen:
                continue
            seen.add(current)
            if not self._same_host(current, self.base_url):
                continue

            try:
                xml = await self._fetch(current)
                root = ElementTree.fromstring(xml)
            except Exception as exc:
                logger.info(f"Could not parse sitemap {current}: {exc}")
                continue

            namespace = ""
            if root.tag.startswith("{"):
                namespace = root.tag.split("}", 1)[0] + "}"

            if root.tag.endswith("sitemapindex"):
                for node in root.findall(f"{namespace}sitemap/{namespace}loc"):
                    child = (node.text or "").strip()
                    if child and self._same_host(child, self.base_url):
                        queue.append(child)
                continue

            for node in root.findall(f"{namespace}url/{namespace}loc"):
                url = (node.text or "").strip().rstrip("/")
                if "/single/" in url and self._same_host(url, self.base_url):
                    discovered.add(url)

        return discovered

    async def discover_urls(self, force_refresh: bool = False) -> List[str]:
        if not force_refresh:
            cached = await cache_manager.get(self.urls_key)
            if cached is not None:
                return list(cached)

        urls = await self._discover_from_sitemap(f"{self.base_url}/sitemap.xml")

        seeds = [
            f"{self.base_url}/",
            f"{self.base_url}/feed",
            f"{self.base_url}/companies",
        ]
        company_urls: set[str] = set()
        for seed in seeds:
            try:
                html = await self._fetch(seed)
                urls.update(ExtractorEngine.discover_experience_urls(html, self.base_url))
                if seed.endswith("/companies"):
                    company_urls.update(
                        ExtractorEngine.discover_company_urls(html, self.base_url)
                    )
            except Exception as exc:
                logger.warning(f"Discovery failed for {seed}: {exc}")

        # The directory's company cards lead to pages that list the individual
        # interviews. Sitemap/feed discovery alone can omit older or filtered
        # records, so follow every company card that explicitly reports interviews.
        semaphore = asyncio.Semaphore(max(1, settings.max_concurrent_tabs))

        async def load_company_page(company_url: str) -> set[str]:
            async with semaphore:
                try:
                    html = await self._fetch(company_url)
                    return set(
                        ExtractorEngine.discover_experience_urls(html, self.base_url)
                    )
                except Exception as exc:
                    logger.warning(f"Company-page discovery failed for {company_url}: {exc}")
                    return set()

        if company_urls:
            company_results = await asyncio.gather(
                *(load_company_page(url) for url in sorted(company_urls))
            )
            for discovered in company_results:
                urls.update(discovered)

        result = sorted(urls)
        if result:
            await cache_manager.set(self.urls_key, result)
        return result

    async def get_all_interviews(self, force_refresh: bool = False) -> List[Interview]:
        cached = self._validated_cached_interviews(
            await cache_manager.get(self.data_key)
        )
        if not force_refresh and cached is not None:
            return cached

        async with self._crawl_lock:
            # Re-check inside the lock so concurrent first requests share one crawl.
            cached = self._validated_cached_interviews(
                await cache_manager.get(self.data_key)
            )
            if not force_refresh and cached is not None:
                return cached

            urls = await self.discover_urls(force_refresh=force_refresh)
            if not urls:
                logger.warning("No live PICT experience URLs were discovered.")
                if cached is not None:
                    logger.warning(
                        f"Returning {len(cached)} previously cached experiences "
                        "because discovery returned no URLs."
                    )
                    return cached
                return []

            # A non-empty, validated dataset is worth preserving during a
            # partial refresh. An empty or malformed cache is not.
            had_valid_cached_dataset = cached is not None

            semaphore = asyncio.Semaphore(max(1, settings.max_concurrent_tabs))
            fetch_failures = 0
            parse_failures = 0

            async def load(url: str) -> Optional[Interview]:
                nonlocal fetch_failures, parse_failures
                async with semaphore:
                    try:
                        html = await self._fetch(url)
                    except Exception as exc:
                        fetch_failures += 1
                        logger.warning(f"Live fetch failed for {url}: {exc}")
                        return None

                    try:
                        item = ExtractorEngine.parse_interview_page(html, url)
                    except Exception as exc:
                        parse_failures += 1
                        logger.warning(f"Live parse failed for {url}: {exc}")
                        return None

                    if item is None:
                        parse_failures += 1
                        logger.warning(
                            f"Live parser returned no interview record for {url}; "
                            "the page may lack the minimum title/company content."
                        )
                    return item

            parsed = await asyncio.gather(*(load(url) for url in urls))
            unique: dict[str, Interview] = {}
            for item in parsed:
                if item is not None:
                    unique[item.source_url] = item
            interviews = list(unique.values())
            failures = fetch_failures + parse_failures
            serialized = [item.model_dump() for item in interviews]

            if failures == 0:
                await cache_manager.set(
                    self.data_key,
                    serialized,
                    ttl=settings.cache_ttl_seconds,
                )
                logger.info(
                    f"Cached {len(interviews)} live PICT experiences for "
                    f"{settings.cache_ttl_seconds} seconds."
                )
            elif interviews and not had_valid_cached_dataset:
                # Keep usable first-crawl data briefly. A complete cache remains
                # protected because partial refreshes never enter this branch.
                await cache_manager.set(
                    self.data_key,
                    serialized,
                    ttl=PARTIAL_CACHE_TTL_SECONDS,
                )
                logger.warning(
                    f"Cached {len(interviews)} partial PICT experiences for "
                    f"{PARTIAL_CACHE_TTL_SECONDS} seconds; "
                    f"{fetch_failures} fetch failures and {parse_failures} parse rejections."
                )
            else:
                logger.warning(
                    f"Live crawl was partial: {failures}/{len(urls)} failures "
                    f"({fetch_failures} fetch, {parse_failures} parse); "
                    f"{len(cached) if cached is not None else 0} previously "
                    "cached experiences preserved."
                )
                if had_valid_cached_dataset:
                    return cached

            logger.info(
                f"Loaded {len(interviews)} live PICT experiences "
                f"from {len(urls)} discovered URLs."
            )
            return interviews

    async def find_interviews(
        self, company: Optional[str] = None, role: Optional[str] = None
    ) -> List[Interview]:
        if company is not None and not company.strip():
            return []
        if role is not None and not role.strip():
            return []

        interviews = await self.get_all_interviews()
        if company:
            interviews = SearchEngine(interviews).search_by_company(company)
        if role:
            needle = role.strip().casefold()
            interviews = [x for x in interviews if x.role and needle in x.role.casefold()]
        return interviews

    async def get_profile(self, username_or_email: str) -> Profile:
        value = username_or_email.strip()
        if not value:
            raise ValueError("username_or_email cannot be empty.")

        key = self.profile_key_prefix + value.casefold()
        cached = await cache_manager.get(key)
        if cached is not None:
            return Profile.model_validate(cached)

        interviews = await self.get_all_interviews()
        needle = value.casefold()
        exact_matches = [x for x in interviews if x.author and x.author.casefold() == needle]
        partial_matches = [x for x in interviews if x.author and needle in x.author.casefold()]
        matches = exact_matches or partial_matches

        profile_url = None
        if "@" in value:
            profile_url = f"{self.base_url}/profile/public/{quote(value, safe='')}"
        elif matches and matches[0].author_profile_url:
            profile_url = urljoin(f"{self.base_url}/", matches[0].author_profile_url)

        if profile_url:
            try:
                html = await self._fetch(profile_url)
                profile = ExtractorEngine.parse_profile(html, value)
                profile.experience_count = len(matches)
                await cache_manager.set(key, profile.model_dump())
                return profile
            except Exception as exc:
                logger.warning(f"Live profile fetch failed for {profile_url}: {exc}")

        if not matches:
            return Profile(
                name=value,
                email=value if "@" in value else None,
                experience_count=0,
            )

        names = {x.author for x in matches if x.author}
        branches = {x.branch for x in matches if x.branch}
        cgpas = {x.cgpa for x in matches if x.cgpa is not None}

        profile = Profile(
            name=next(iter(names)) if len(names) == 1 else (matches[0].author or value),
            branch=next(iter(branches)) if len(branches) == 1 else None,
            cgpa=next(iter(cgpas)) if len(cgpas) == 1 else None,
            email=value if "@" in value else None,
            experience_count=len(matches),
        )
        await cache_manager.set(key, profile.model_dump())
        return profile


live_client = PICTLiveClient()
