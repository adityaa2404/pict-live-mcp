from __future__ import annotations

import asyncio
import hashlib
import re
import uuid
from typing import List, Optional
from urllib.parse import quote, urljoin, urlparse
from xml.etree import ElementTree

from app.browser.navigation import NavigationEngine
from app.cache.manager import cache_manager
from app.config.settings import settings
from app.models.schemas import Interview, Profile
from app.observability import runtime_metrics
from app.parser.extractor import ExtractorEngine
from app.services.search import SearchEngine
from app.source_index import INDEX_SCHEMA_VERSION, SourceIndexQuery, SourceProjection, slugify, source_index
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
        self.last_discovery_report: dict = {}
        self.last_crawl_report: dict = {}

    @staticmethod
    def _page_cache_key(url: str) -> str:
        return f"pict-live:page:v1:{hashlib.sha256(url.encode('utf-8')).hexdigest()}"

    async def _fetch(self, url: str) -> str:
        """Fetch page HTML, revalidating cached experience pages with HTTP validators."""
        cache_key = self._page_cache_key(url)
        cached_html = await cache_manager.get(cache_key)
        request_headers: dict[str, str] = {}
        is_experience = urlparse(url).path.startswith("/single/")

        # Only durable PICT detail pages belong in the interview source registry.
        # Directory, feed, sitemap, and profile pages must not pollute it.
        registry = await source_index.get_registry(url) if is_experience else None
        if is_experience and isinstance(cached_html, str) and cached_html:
            if registry and registry.etag:
                request_headers["If-None-Match"] = registry.etag
            if registry and registry.last_modified:
                request_headers["If-Modified-Since"] = registry.last_modified

        response = await NavigationEngine.fetch_page_response(
            url,
            request_headers=request_headers,
            not_modified_html=(
                cached_html if isinstance(cached_html, str) and cached_html else None
            ),
        )
        html = response.html

        if is_experience:
            await source_index.update_http_validators(
                url,
                etag=response.headers.get("etag"),
                last_modified=response.headers.get("last-modified"),
            )

        await cache_manager.set(
            cache_key,
            html,
            ttl=settings.page_cache_ttl_seconds,
        )
        return html

    async def _fetch_cached(self, url: str) -> str:
        """Use a TTL page cache only for non-forced, ordinary reads."""
        cache_key = self._page_cache_key(url)
        cached = await cache_manager.get(cache_key)
        if isinstance(cached, str) and cached:
            return cached
        html = await self._fetch(url)
        await cache_manager.set(cache_key, html, ttl=settings.page_cache_ttl_seconds)
        return html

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

        # Sitemap and listing discovery are independent. Run them concurrently so
        # a slow sitemap cannot serialize three more browser navigations.
        seeds = [
            f"{self.base_url}/",
            f"{self.base_url}/feed",
            f"{self.base_url}/companies",
        ]

        async def load_sitemap() -> set[str]:
            started = asyncio.get_running_loop().time()
            try:
                found = await self._discover_from_sitemap(f"{self.base_url}/sitemap.xml")
                logger.info(
                    "PICT sitemap discovery finished: {} URLs in {:.1f}s",
                    len(found),
                    asyncio.get_running_loop().time() - started,
                )
                return found
            except Exception as exc:
                logger.warning("PICT sitemap discovery failed: {}", exc)
                return set()

        async def load_seed(seed: str) -> tuple[str, str | None]:
            started = asyncio.get_running_loop().time()
            try:
                html = await self._fetch(seed)
                logger.info(
                    "PICT listing discovery fetched {} in {:.1f}s",
                    seed,
                    asyncio.get_running_loop().time() - started,
                )
                return seed, html
            except Exception as exc:
                logger.warning("Discovery failed for {}: {}", seed, exc)
                return seed, None

        sitemap_task = asyncio.create_task(load_sitemap())
        seed_results = await asyncio.gather(*(load_seed(seed) for seed in seeds))
        sitemap_urls = await sitemap_task
        urls = set(sitemap_urls)
        listing_urls: set[str] = set()
        company_entries: List[dict] = []

        for seed, html in seed_results:
            if html is None:
                continue
            listing_urls.update(
                ExtractorEngine.discover_experience_urls(html, self.base_url)
            )
            if seed.endswith("/companies"):
                company_entries = ExtractorEngine.discover_company_entries(
                    html, self.base_url
                )

        urls.update(listing_urls)

        # Company cards advertise expected experience counts. Use these counts
        # as a coverage signal, not as proof that a record has been extracted.
        semaphore = asyncio.Semaphore(max(1, settings.max_concurrent_tabs))
        company_page_fetch_failures: List[str] = []
        company_page_urls: set[str] = set()

        async def load_company_page(entry: dict, attempt: int = 1) -> set[str]:
            company_url = entry["url"]
            async with semaphore:
                try:
                    html = await self._fetch(company_url)
                    found = set(
                        ExtractorEngine.discover_experience_urls(html, self.base_url)
                    )
                    entry["discovered_urls"] = sorted(
                        set(entry.get("discovered_urls", [])) | found
                    )
                    entry["discovered_count"] = len(entry["discovered_urls"])
                    entry["coverage_gap"] = max(
                        0,
                        entry["expected_interviews"] - entry["discovered_count"],
                    )
                    entry["coverage_attempts"] = attempt
                    company_page_urls.update(found)
                    return found
                except Exception as exc:
                    if company_url not in company_page_fetch_failures:
                        company_page_fetch_failures.append(company_url)
                    logger.warning(
                        f"Company-page discovery failed for {company_url} "
                        f"(attempt {attempt}): {exc}"
                    )
                    return set()

        if company_entries:
            company_results = await asyncio.gather(
                *(load_company_page(entry) for entry in company_entries)
            )
            for discovered in company_results:
                urls.update(discovered)

            # One adaptive re-fetch for cards whose advertised count is not
            # represented by detail-page links. This is deliberately bounded.
            for attempt in range(2, 2 + max(0, settings.coverage_retry_limit)):
                gaps = [
                    entry for entry in company_entries
                    if entry["coverage_gap"] > 0
                ]
                if not gaps:
                    break
                retry_results = await asyncio.gather(
                    *(load_company_page(entry, attempt=attempt) for entry in gaps)
                )
                for discovered in retry_results:
                    urls.update(discovered)

        result = sorted(urls)
        coverage_gaps = [
            {
                "company": entry["company"],
                "company_url": entry["url"],
                "expected_interviews": entry["expected_interviews"],
                "discovered_interviews": entry["discovered_count"],
                "missing_links": entry["coverage_gap"],
                "attempts": entry["coverage_attempts"],
            }
            for entry in company_entries
            if entry["coverage_gap"] > 0
        ]
        self.last_discovery_report = {
            "sitemap_experience_urls": len(sitemap_urls),
            "listing_experience_urls": len(listing_urls),
            "company_pages_discovered": len(company_entries),
            "company_page_experience_urls": len(company_page_urls),
            "company_page_fetch_failures": company_page_fetch_failures,
            "company_coverage": company_entries,
            "coverage_gaps": coverage_gaps,
            "total_experience_urls": len(result),
            "urls_discovered": len(result),
        }
        self.last_discovery_report["source_registry_urls"] = await source_index.observe_urls(
            result,
            source_id="pict-live",
        )
        if result:
            await cache_manager.set(self.urls_key, result)
        return result

    async def refresh_company_index(self, company: str, max_pages: int = 50) -> dict:
        """Discover and index one company without launching a whole-site crawl.

        This is the retrieval recovery path: a source-index miss may mean the
        company has not been crawled yet, not that PICT has no experience.  It
        uses the durable frontier, promotes the requested company's URLs, and
        never fetches more than ``max_pages`` detail pages in one request.
        """

        requested = company.strip()
        requested_slug = slugify(requested)
        if not requested_slug:
            return {"company": company, "reason": "empty_company", "pages_attempted": 0}

        try:
            companies_html = await self._fetch_cached(f"{self.base_url}/companies")
        except Exception as exc:
            return {
                "company": requested,
                "reason": "company_directory_unavailable",
                "error": str(exc)[:500],
                "pages_attempted": 0,
            }

        entries = ExtractorEngine.discover_company_entries(companies_html, self.base_url)
        matches = [
            entry for entry in entries
            if (entry_slug := slugify(entry.get("company")))
            and (entry_slug == requested_slug or entry_slug in requested_slug or requested_slug in entry_slug)
        ]
        if not matches:
            return {
                "company": requested,
                "reason": "company_not_present_in_directory",
                "pages_attempted": 0,
                "directory_companies_checked": len(entries),
            }

        semaphore = asyncio.Semaphore(max(1, settings.max_concurrent_tabs))

        async def discover_entry(entry: dict) -> list[str]:
            async with semaphore:
                try:
                    html = await self._fetch_cached(entry["url"])
                    return ExtractorEngine.discover_experience_urls(html, self.base_url)
                except Exception as exc:
                    logger.warning("Targeted company discovery failed for {}: {}", entry["url"], exc)
                    return []

        url_lists = await asyncio.gather(*(discover_entry(entry) for entry in matches))
        urls = sorted({url for url_list in url_lists for url in url_list})
        await source_index.observe_urls(urls, source_id="pict-live")
        if not urls:
            return {
                "company": requested,
                "matched_companies": [entry["company"] for entry in matches],
                "reason": "no_experience_links_on_company_page",
                "pages_attempted": 0,
            }

        from app.crawl_frontier import crawl_frontier

        # Targeted recovery should respect freshness. Do not pass requested
        # company to should_revisit: that override intentionally forces a
        # revisit in the full refresh path.
        revisit_urls: list[str] = []
        fresh_urls = 0
        for url in urls:
            should_revisit, _reason = await source_index.should_revisit(url)
            if should_revisit:
                revisit_urls.append(url)
            else:
                fresh_urls += 1

        if not revisit_urls:
            return {
                "company": requested,
                "matched_companies": [entry["company"] for entry in matches],
                "urls_discovered": len(urls),
                "urls_eligible": 0,
                "urls_skipped_fresh": fresh_urls,
                "pages_attempted": 0,
                "records_indexed": 0,
                "source_index": {"created": 0, "updated": 0, "unchanged": 0},
                "search_index_synchronized": None,
                "reason": "all_sources_fresh",
                "requeued": 0,
            }

        for url in revisit_urls:
            await crawl_frontier.enqueue(
                url,
                await source_index.crawl_priority(url, requested),
            )
        page_limit = max(1, min(int(max_pages), settings.pict_agent_max_pages, len(revisit_urls)))
        claims = await crawl_frontier.claim_urls(revisit_urls, page_limit)
        target_urls = [claim.url for claim in claims]

        async def load(url: str) -> Optional[Interview]:
            async with semaphore:
                try:
                    html = await self._fetch_cached(url)
                    return ExtractorEngine.parse_interview_page(html, url)
                except Exception as exc:
                    logger.warning("Targeted company page failed for {}: {}", url, exc)
                    return None

        parsed = await asyncio.gather(*(load(url) for url in target_urls))
        interviews = [item for item in parsed if item is not None]
        completed = [item.source_url for item in interviews]
        await crawl_frontier.complete(completed)
        retry = [url for url in target_urls if url not in set(completed)]
        if retry:
            await crawl_frontier.defer(retry, priority=850)
        index_counts = await source_index.index_interviews(interviews, source_id="pict-live")
        search_index_synchronized = (
            await source_index.wait_for_search_indexing() if interviews else None
        )
        return {
            "company": requested,
            "matched_companies": [entry["company"] for entry in matches],
            "urls_discovered": len(urls),
            "urls_eligible": len(revisit_urls),
            "urls_skipped_fresh": fresh_urls,
            "pages_attempted": len(target_urls),
            "records_indexed": len(interviews),
            "source_index": index_counts,
            "search_index_synchronized": search_index_synchronized,
            "requeued": len(retry),
        }

    async def agentic_refresh(
        self,
        max_pages: Optional[int] = None,
        run_id: Optional[str] = None,
        resume: bool = False,
        priority_company: Optional[str] = None,
    ) -> List[Interview]:
        """Run/resume the checkpointed LangGraph crawl for a full PICT refresh."""
        from app.agent.checkpointing import checkpoint_config, open_sqlite_checkpointer
        from app.agent.pict_live_graph import build_pict_live_graph

        selected_run_id = run_id or uuid.uuid4().hex
        if resume and not run_id:
            raise ValueError("run_id is required when resuming a PICT Live crawl.")

        page_limit = max(
            1,
            min(
                max_pages if max_pages is not None else settings.pict_agent_max_pages,
                settings.pict_agent_max_pages,
            ),
        )
        batch_size = max(1, min(settings.crawl_batch_size, 50))
        thread_id = f"pict-live:{selected_run_id}"
        config = checkpoint_config(
            thread_id,
            recursion_limit=max(100, (page_limit // batch_size + 5) * 4),
        )

        async with self._crawl_lock:
            runtime_metrics.started()
            async with open_sqlite_checkpointer(settings.langgraph_checkpoint_db) as saver:
                graph = build_pict_live_graph(checkpointer=saver)
                if resume:
                    snapshot = await graph.aget_state(config)
                    if not snapshot or not snapshot.values:
                        raise ValueError(f"No checkpoint exists for PICT run_id={selected_run_id}.")
                    if not snapshot.next:
                        raise ValueError(f"PICT crawl {selected_run_id} is already complete.")
                    state = await graph.ainvoke(None, config=config)
                else:
                    state = await graph.ainvoke(
                        {
                            "max_pages": page_limit,
                            "urls": [],
                            "cursor": 0,
                            "records": [],
                            "fetch_failed_urls": [],
                            "fetch_failures": [],
                            "parse_rejected_urls": [],
                            "fallback_attempted_urls": [],
                            "fallback_succeeded_urls": [],
                            "fallback_failed_urls": [],
                            "company_coverage": [],
                            "coverage_retry_count": 0,
                            "discovery_truncated": False,
                            "coverage_report": {},
                            "page_latencies_ms": [],
                            "discovery_report": {},
                            "frontier_claimed_urls": [],
                            "priority_company": priority_company.strip() if priority_company else None,
                        },
                        config=config,
                    )

            records_by_url: dict[str, Interview] = {}
            for raw in state.get("records", []):
                try:
                    item = Interview.model_validate(raw)
                    records_by_url[item.source_url] = item
                except Exception as exc:
                    logger.warning(f"Agentic crawl returned an invalid record: {exc}")
            interviews = list(records_by_url.values())
            index_counts = await source_index.index_interviews(
                interviews,
                source_id="pict-live",
            )

            cached = self._validated_cached_interviews(
                await cache_manager.get(self.data_key)
            )
            report = dict(state.get("coverage_report", {}))
            from app.crawl_frontier import crawl_frontier

            completed_urls = [item.source_url for item in interviews]
            claimed_urls = state.get("frontier_claimed_urls", [])
            await crawl_frontier.complete(completed_urls)
            retry_urls = [url for url in claimed_urls if url not in set(completed_urls)]
            if retry_urls:
                await crawl_frontier.defer(retry_urls)
            fetch_failed_urls = state.get("fetch_failed_urls", [])
            unresolved_parse = [
                url for url in state.get("parse_rejected_urls", [])
                if url not in set(state.get("fallback_succeeded_urls", []))
            ]
            partial = (
                bool(fetch_failed_urls)
                or bool(unresolved_parse)
                or not report.get("complete", False)
            )

            if not partial:
                await cache_manager.set(
                    self.data_key,
                    [item.model_dump() for item in interviews],
                    ttl=settings.cache_ttl_seconds,
                )
                cache_action = "agentic_full_refresh_cached"
                returned = interviews
            elif interviews and cached is None:
                await cache_manager.set(
                    self.data_key,
                    [item.model_dump() for item in interviews],
                    ttl=PARTIAL_CACHE_TTL_SECONDS,
                )
                cache_action = "agentic_partial_initial_cached"
                returned = interviews
            elif cached is not None:
                cache_action = "previous_cache_preserved"
                returned = cached
            else:
                cache_action = "partial_without_cache"
                returned = interviews

            self.last_discovery_report = state.get("discovery_report", {})
            self.last_crawl_report = {
                **self.last_discovery_report,
                **report,
                "run_id": selected_run_id,
                "agentic": True,
                "fetch_failures": len(fetch_failed_urls),
                "fetch_failed_urls": fetch_failed_urls,
                "parse_failures": len(unresolved_parse),
                "parse_rejected_urls": state.get("parse_rejected_urls", []),
                "llm_fallback_attempted_urls": state.get("fallback_attempted_urls", []),
                "llm_fallback_succeeded_urls": state.get("fallback_succeeded_urls", []),
                "llm_fallback_failed_urls": state.get("fallback_failed_urls", []),
                "records_parsed": len(interviews),
                "records_returned": len(returned),
                "source_index": index_counts,
                "frontier_claimed": len(claimed_urls),
                "frontier_requeued": len(retry_urls),
                "cache_action": cache_action,
                "resumed": resume,
            }
            runtime_metrics.completed(self.last_crawl_report)
            logger.info(
                "PICT Live agentic crawl {} completed with {} records and {} coverage gaps.",
                selected_run_id,
                len(interviews),
                len(report.get("company_coverage_gaps", [])),
            )
            return returned

    async def resume_agentic_refresh(self, run_id: str) -> List[Interview]:
        return await self.agentic_refresh(run_id=run_id, resume=True)

    async def get_all_interviews(self, force_refresh: bool = False) -> List[Interview]:
        cached_value, cached_is_stale = await cache_manager.get_with_stale(self.data_key)
        cached = self._validated_cached_interviews(cached_value)
        if not force_refresh and cached is not None:
            self.last_crawl_report = {
                "records_returned": len(cached),
                "cache_action": "stale_cache_served" if cached_is_stale else "fresh_cache_served",
                "stale": cached_is_stale,
            }
            return cached

        async with self._crawl_lock:
            # Re-check inside the lock so concurrent first requests share one crawl.
            cached_value, cached_is_stale = await cache_manager.get_with_stale(self.data_key)
            cached = self._validated_cached_interviews(cached_value)
            if not force_refresh and cached is not None:
                self.last_crawl_report = {
                    "records_returned": len(cached),
                    "cache_action": "stale_cache_served" if cached_is_stale else "fresh_cache_served",
                    "stale": cached_is_stale,
                }
                return cached

            urls = await self.discover_urls(force_refresh=force_refresh)
            if not urls:
                logger.warning("No live PICT experience URLs were discovered.")
                self.last_crawl_report = {
                    **self.last_discovery_report,
                    "fetch_failures": 0,
                    "parse_failures": 0,
                    "fetch_failed_urls": [],
                    "parse_rejected_urls": [],
                    "records_parsed": 0,
                    "records_returned": len(cached) if cached is not None else 0,
                    "cache_action": (
                        "preserved_previous_cache"
                        if cached is not None
                        else "no_cache_available"
                    ),
                }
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
            fetch_failed_urls: List[str] = []
            parse_rejected_urls: List[str] = []

            async def load(url: str) -> Optional[Interview]:
                nonlocal fetch_failures, parse_failures
                async with semaphore:
                    try:
                        html = await (self._fetch(url) if force_refresh else self._fetch_cached(url))
                    except Exception as exc:
                        fetch_failures += 1
                        fetch_failed_urls.append(url)
                        logger.warning(f"Live fetch failed for {url}: {exc}")
                        return None

                    try:
                        item = ExtractorEngine.parse_interview_page(html, url)
                    except Exception as exc:
                        parse_failures += 1
                        parse_rejected_urls.append(url)
                        logger.warning(f"Live parse failed for {url}: {exc}")
                        return None

                    if item is None:
                        parse_failures += 1
                        parse_rejected_urls.append(url)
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
            self.last_crawl_report = {
                **self.last_discovery_report,
                "fetch_failures": fetch_failures,
                "parse_failures": parse_failures,
                "fetch_failed_urls": fetch_failed_urls,
                "parse_rejected_urls": parse_rejected_urls,
                "records_parsed": len(interviews),
                "records_returned": len(interviews),
                "cache_action": "pending",
            }

            if failures == 0:
                self.last_crawl_report["cache_action"] = "full_refresh_cached"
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
                self.last_crawl_report["cache_action"] = "partial_initial_cached"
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
                self.last_crawl_report["cache_action"] = (
                    "previous_cache_preserved"
                    if had_valid_cached_dataset
                    else "no_cache_available"
                )
                if had_valid_cached_dataset:
                    self.last_crawl_report["records_returned"] = len(cached)
                logger.warning(
                    f"Live crawl was partial: {failures}/{len(urls)} failures "
                    f"({fetch_failures} fetch, {parse_failures} parse); "
                    f"{len(cached) if cached is not None else 0} previously "
                    "cached experiences preserved."
                )
                if had_valid_cached_dataset:
                    return cached

            self.last_crawl_report["records_returned"] = len(interviews)
            self.last_crawl_report["source_index"] = await source_index.index_interviews(
                interviews,
                source_id="pict-live",
            )
            logger.info(
                f"Loaded {len(interviews)} live PICT experiences "
                f"from {len(urls)} discovered URLs."
            )
            return interviews

    async def load_indexed_projections(
        self, projections: list[SourceProjection]
    ) -> List[Interview]:
        """Fetch full pages only for already-matched source-index projections."""
        if not projections:
            return []

        semaphore = asyncio.Semaphore(max(1, settings.max_concurrent_tabs))

        async def load(projection: SourceProjection) -> Optional[Interview]:
            async with semaphore:
                try:
                    html = await self._fetch_cached(projection.source_url)
                    item = ExtractorEngine.parse_interview_page(html, projection.source_url)
                    if item is None:
                        logger.warning(
                            "Indexed source no longer parses as an interview: {}",
                            projection.source_url,
                        )
                    return item
                except Exception as exc:
                    logger.warning(
                        "Indexed source fetch failed for {}: {}",
                        projection.source_url,
                        exc,
                    )
                    return None

        parsed = await asyncio.gather(*(load(projection) for projection in projections))
        interviews = [item for item in parsed if item is not None]

        # Older projection documents predate author/date/interview-ID metadata.
        # Re-index successful upgrades so subsequent lookups stay index-first.
        legacy_interviews = [
            item
            for projection, item in zip(projections, parsed)
            if item is not None and projection.schema_version < INDEX_SCHEMA_VERSION
        ]
        if legacy_interviews:
            await source_index.index_interviews(
                legacy_interviews,
                source_id="pict-live",
            )
            await source_index.wait_for_search_indexing()

        return interviews

    async def find_interviews(
        self, company: Optional[str] = None, role: Optional[str] = None
    ) -> List[Interview]:
        if company is not None and not company.strip():
            return []
        if role is not None and not role.strip():
            return []

        interviews: List[Interview]
        if company:
            projections = await source_index.search(
                SourceIndexQuery(company_slug=company, limit=100)
            )
            if not projections:
                await self.refresh_company_index(company)
                projections = await source_index.search(
                    SourceIndexQuery(company_slug=company, limit=100)
                )
            if projections:
                interviews = await self.load_indexed_projections(projections)
            else:
                # Preserve compatibility for callers that have just performed
                # a non-agentic crawl in this process.  Do not initiate a
                # whole-site crawl merely because the durable index is empty.
                cached = self._validated_cached_interviews(await cache_manager.get(self.data_key))
                interviews = SearchEngine(cached).search_by_company(company) if cached else []
        else:
            interviews = await self.get_all_interviews()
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
