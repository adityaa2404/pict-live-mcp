from __future__ import annotations

import asyncio
import re
from typing import List, Optional
from urllib.parse import quote

from app.browser.navigation import NavigationEngine
from app.cache.manager import cache_manager
from app.config.settings import settings
from app.models.schemas import Interview, Profile
from app.parser.extractor import ExtractorEngine
from app.utils.logger import logger


class PICTLiveClient:
    """Live PICT Live client with bounded concurrency and TTL caching."""

    URLS_KEY = "pict-live:experience-urls:v1"
    DATA_KEY = "pict-live:experiences:v3"
    PROFILE_KEY = "pict-live:profile:v1:"

    def __init__(self) -> None:
        self.base_url = settings.pict_live_base_url.rstrip("/")

    async def _fetch(self, url: str) -> str:
        return await NavigationEngine.fetch_page_html(url)

    async def discover_urls(self, force_refresh: bool = False) -> List[str]:
        if not force_refresh:
            cached = await cache_manager.get(self.URLS_KEY)
            if cached:
                return cached

        urls = set()
        seeds = [f"{self.base_url}/", f"{self.base_url}/feed", f"{self.base_url}/companies"]

        try:
            sitemap = await self._fetch(f"{self.base_url}/sitemap.xml")
            for match in re.findall(r"<loc>\s*(.*?)\s*</loc>", sitemap, re.I | re.S):
                url = match.strip().rstrip("/")
                if "/single/" in url:
                    urls.add(url)
        except Exception as exc:
            logger.info(f"No usable sitemap: {exc}")

        for seed in seeds:
            try:
                html = await self._fetch(seed)
                urls.update(ExtractorEngine.discover_experience_urls(html, self.base_url))
            except Exception as exc:
                logger.warning(f"Discovery failed for {seed}: {exc}")

        result = sorted(urls)
        await cache_manager.set(self.URLS_KEY, result)
        return result

    async def get_all_interviews(self, force_refresh: bool = False) -> List[Interview]:
        if not force_refresh:
            cached = await cache_manager.get(self.DATA_KEY)
            if cached:
                return [Interview.model_validate(item) for item in cached]

        urls = await self.discover_urls(force_refresh=force_refresh)
        semaphore = asyncio.Semaphore(max(1, settings.max_concurrent_tabs))

        async def load(url: str) -> Optional[Interview]:
            async with semaphore:
                try:
                    html = await self._fetch(url)
                    return ExtractorEngine.parse_interview_page(html, url)
                except Exception as exc:
                    logger.warning(f"Live fetch failed for {url}: {exc}")
                    return None

        parsed = await asyncio.gather(*(load(url) for url in urls))
        interviews = [item for item in parsed if item is not None]
        await cache_manager.set(self.DATA_KEY, [item.model_dump() for item in interviews])
        logger.info(f"Loaded {len(interviews)} live PICT experiences")
        return interviews

    async def find_interviews(self, company: Optional[str] = None, role: Optional[str] = None) -> List[Interview]:
        interviews = await self.get_all_interviews()
        if company:
            needle = company.strip().casefold()
            interviews = [x for x in interviews if needle in x.company.casefold()]
        if role:
            needle = role.strip().casefold()
            interviews = [x for x in interviews if x.role and needle in x.role.casefold()]
        return interviews

    async def get_profile(self, username_or_email: str) -> Profile:
        key = self.PROFILE_KEY + username_or_email.strip().casefold()
        cached = await cache_manager.get(key)
        if cached:
            return Profile.model_validate(cached)

        interviews = await self.get_all_interviews()
        needle = username_or_email.strip().casefold()
        matches = [
            x for x in interviews
            if x.author and needle in x.author.casefold()
        ]

        profile_url = None
        if "@" in username_or_email:
            profile_url = f"{self.base_url}/profile/public/{quote(username_or_email.strip(), safe='')}"
        elif matches:
            profile_url = matches[0].author_profile_url

        if profile_url:
            try:
                html = await self._fetch(profile_url)
                profile = ExtractorEngine.parse_profile(html, username_or_email)
                profile.experience_count = len(matches)
                await cache_manager.set(key, profile.model_dump())
                return profile
            except Exception as exc:
                logger.warning(f"Live profile fetch failed for {profile_url}: {exc}")

        if not matches:
            return Profile(
                name=username_or_email,
                email=username_or_email if "@" in username_or_email else None,
                experience_count=0,
            )

        first = matches[0]
        profile = Profile(
            name=first.author or username_or_email,
            branch=first.branch,
            cgpa=first.cgpa,
            email=username_or_email if "@" in username_or_email else None,
            experience_count=len(matches),
        )
        await cache_manager.set(key, profile.model_dump())
        return profile


live_client = PICTLiveClient()
