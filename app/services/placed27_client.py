from __future__ import annotations

import asyncio
from collections import Counter
import hashlib
import re
import uuid
from typing import Any, Dict, List
from urllib.parse import parse_qsl, urlencode, urljoin, urlparse

from rank_bm25 import BM25Okapi

from app.agent.local_llm import local_llm
from app.agent.placed27_graph import build_placed27_graph
from app.browser.crawl4ai_runtime import crawl4ai_runtime
from app.cache.manager import cache_manager
from app.config.settings import settings
from app.parser.site_extractor import CrawledPage, SiteExtractor


class Placed27Client:
    """Indexed, source-grounded access to the Placed-27 public website."""

    def __init__(self) -> None:
        self.base_url = settings.placed27_base_url.rstrip("/")
        self._scope = hashlib.sha1(self.base_url.casefold().encode("utf-8")).hexdigest()[:12]
        self.cache_key = f"placed27:pages:v1:{self._scope}"
        self._refresh_lock = asyncio.Lock()
        self.last_report: Dict[str, Any] = {}

    def _normalise_target(self, path_or_url: str) -> str:
        target = urljoin(self.base_url + "/", path_or_url.strip())
        parsed, base = urlparse(target), urlparse(self.base_url)
        if (
            parsed.scheme not in {"http", "https"}
            or parsed.netloc.casefold() != base.netloc.casefold()
            or parsed.username
            or parsed.password
        ):
            raise ValueError("Placed-27 tools only allow URLs on the configured source host.")
        tracking = {"fbclid", "gclid", "dclid", "msclkid", "mc_cid", "mc_eid"}
        query = urlencode(
            sorted(
                (key, value)
                for key, value in parse_qsl(parsed.query, keep_blank_values=True)
                if not key.casefold().startswith("utm_") and key.casefold() not in tracking
            )
        )
        return parsed._replace(fragment="", query=query).geturl().rstrip("/")

    async def _cached_pages(self) -> List[CrawledPage]:
        raw = await cache_manager.get(self.cache_key)
        if not isinstance(raw, list):
            return []
        pages = []
        for item in raw:
            try:
                pages.append(CrawledPage.model_validate(item))
            except Exception:
                continue
        return pages

    async def refresh(
        self,
        force: bool = False,
        max_pages: int = 25,
        run_id: str | None = None,
        resume: bool = False,
    ) -> Dict[str, Any]:
        from app.agent.checkpointing import checkpoint_config, open_sqlite_checkpointer

        cached = await self._cached_pages()
        if cached and not force and not run_id and not resume:
            return {
                "source_url": self.base_url,
                "pages_indexed": len(cached),
                "cache_hit": True,
                "failed_urls": [],
                "llm_status": self.last_report.get("llm_status", "cached"),
            }

        if resume and not run_id:
            raise ValueError("run_id is required when resuming a Placed-27 crawl.")

        selected_run_id = run_id or uuid.uuid4().hex
        thread_id = f"placed27:{selected_run_id}"

        async with self._refresh_lock:
            cached = await self._cached_pages()
            graph = None
            page_limit = max(1, min(max_pages, settings.agent_max_pages))
            recursion_limit = max(25, page_limit * 2 + 10)
            config = checkpoint_config(thread_id, recursion_limit=recursion_limit)

            async with open_sqlite_checkpointer(settings.langgraph_checkpoint_db) as saver:
                graph = build_placed27_graph(checkpointer=saver)
                if resume:
                    snapshot = await graph.aget_state(config)
                    if not snapshot or not snapshot.values:
                        raise ValueError(f"No checkpoint exists for Placed-27 run_id={selected_run_id}.")
                    if not snapshot.next:
                        raise ValueError(f"Placed-27 crawl {selected_run_id} is already complete.")
                    state = await graph.ainvoke(None, config=config)
                else:
                    state = await graph.ainvoke(
                        {
                            "start_url": self.base_url,
                            "max_pages": page_limit,
                            "force_refresh": force,
                            "frontier": [],
                            "visited": [],
                            "documents": [],
                            "failures": [],
                            "llm_candidate_urls": [],
                            "llm_enriched_pages": [],
                            "llm_status": "not_requested",
                            "recovered_urls": [],
                            "recovery_attempts": 0,
                            "coverage_report": {},
                            "frontier_truncated": False,
                        },
                        config=config,
                    )

            pages = [
                CrawledPage.model_validate(item)
                for item in state.get("documents", [])
            ]
            failures = state.get("failures", [])
            coverage = state.get("coverage_report", {})
            complete = bool(coverage.get("complete", False))
            cache_action = "no_pages_returned"

            if pages and (failures or not complete) and cached:
                # Keep pages fetched in this run while retaining older pages that
                # could not be fetched before interruption, timeout, or budget exhaustion.
                merged = {page.url: page for page in cached}
                merged.update({page.url: page for page in pages})
                pages = list(merged.values())
                cache_action = "merged_partial_refresh"
            elif pages and (failures or not complete):
                cache_action = "cached_partial_initial_index"
            elif pages:
                cache_action = "cached_complete_refresh"

            if pages:
                ttl = (
                    settings.site_cache_ttl_seconds
                    if complete and not failures
                    else min(settings.site_cache_ttl_seconds, 300)
                )
                await cache_manager.set(
                    self.cache_key,
                    [page.model_dump() for page in pages],
                    ttl=ttl,
                )
            elif cached:
                pages = cached
                cache_action = "preserved_previous_index"

            self.last_report = {
                "run_id": selected_run_id,
                "source_url": self.base_url,
                "pages_indexed": len(pages),
                "pages_visited": len(state.get("visited", [])),
                "failed_urls": failures,
                "cache_action": cache_action,
                "llm_status": state.get("llm_status", "not_requested"),
                "llm_enriched_pages": state.get("llm_enriched_pages", []),
                "recovered_urls": state.get("recovered_urls", []),
                "recovery_attempts": state.get("recovery_attempts", 0),
                "coverage_report": coverage,
                "resumed": resume,
                "complete": complete,
            }
            return self.last_report

    async def resume(self, run_id: str) -> Dict[str, Any]:
        return await self.refresh(force=True, run_id=run_id, resume=True)

    async def status(self) -> Dict[str, Any]:
        pages = await self._cached_pages()
        return {
            "source_url": self.base_url,
            "indexed": bool(pages),
            "pages_indexed": len(pages),
            "last_refresh": self.last_report or None,
            "local_llm_enabled": settings.local_llm_enabled,
            "ollama_model": settings.ollama_model if settings.local_llm_enabled else None,
        }

    async def get_page(self, path_or_url: str) -> Dict[str, Any]:
        target = self._normalise_target(path_or_url)
        pages = await self._cached_pages()
        for page in pages:
            if self._normalise_target(page.url) == target:
                return page.model_dump()

        html, markdown = await crawl4ai_runtime.fetch_page(
            target,
            bypass_cache=False,
        )
        page = SiteExtractor.extract(
            target,
            html,
            markdown=markdown,
            base_url=self.base_url,
        )
        pages.append(page)
        await cache_manager.set(
            self.cache_key,
            [item.model_dump() for item in pages],
            ttl=settings.site_cache_ttl_seconds,
        )
        return page.model_dump()

    async def inventory(self, refresh_first: bool = False) -> Dict[str, Any]:
        """Describe the observed site structure without assuming a business schema."""
        pages = await self._cached_pages()
        refresh_report = None
        if refresh_first or not pages:
            refresh_report = await self.refresh(
                force=refresh_first,
                max_pages=settings.agent_max_pages,
            )
            pages = await self._cached_pages()

        page_types = Counter(page.page_type for page in pages)
        route_counts = Counter()
        jsonld_types = Counter()
        table_schemas = []
        headings = Counter()
        for page in pages:
            path = urlparse(page.url).path.strip("/")
            route = path.split("/", 1)[0] if path else "/"
            route_counts[route] += 1
            headings.update(heading for heading in page.headings if heading)
            for item in page.json_ld:
                value = item.get("@type")
                if isinstance(value, list):
                    jsonld_types.update(str(entry) for entry in value)
                elif value:
                    jsonld_types[str(value)] += 1
            for index, table in enumerate(page.tables):
                headers = table[0] if table else []
                table_schemas.append(
                    {
                        "url": page.url,
                        "title": page.title,
                        "table_index": index,
                        "columns": headers,
                        "row_count": max(0, len(table) - 1),
                    }
                )

        return {
            "source_url": self.base_url,
            "pages_indexed": len(pages),
            "page_types": dict(page_types),
            "route_groups": dict(route_counts),
            "json_ld_types": dict(jsonld_types),
            "common_headings": [
                {"heading": heading, "pages": count}
                for heading, count in headings.most_common(50)
            ],
            "table_schemas": table_schemas[:200],
            "refresh_report": refresh_report or self.last_report or None,
            "warning": (
                "This inventory describes observed public markup only. "
                "It does not infer authenticated or hidden application data."
            ),
        }

    async def list_pages(
        self,
        limit: int = 100,
        path_prefix: str = "",
    ) -> Dict[str, Any]:
        pages = await self._cached_pages()
        prefix = path_prefix.strip().casefold().strip("/")
        selected = []
        for page in pages:
            route = urlparse(page.url).path.strip("/").casefold()
            if prefix and not route.startswith(prefix):
                continue
            selected.append(
                {
                    "url": page.url,
                    "title": page.title,
                    "page_type": page.page_type,
                    "headings": page.headings[:20],
                    "internal_links": len(page.links),
                    "table_count": len(page.tables),
                    "json_ld_types": sorted(
                        {
                            str(value)
                            for item in page.json_ld
                            for value in (
                                item.get("@type", [])
                                if isinstance(item.get("@type"), list)
                                else [item.get("@type")]
                            )
                            if value
                        }
                    ),
                    "text_characters": len(page.retrieval_text()),
                }
            )
        cap = max(1, min(limit, 500))
        return {
            "total_matching": len(selected),
            "returned": min(len(selected), cap),
            "pages": selected[:cap],
        }

    async def list_tables(self, path_or_url: str) -> Dict[str, Any]:
        page_data = await self.get_page(path_or_url)
        page = CrawledPage.model_validate(page_data)
        tables = []
        for index, rows in enumerate(page.tables):
            tables.append(
                {
                    "table_index": index,
                    "columns": rows[0] if rows else [],
                    "row_count": max(0, len(rows) - 1),
                    "rows": rows[1:101],
                    "truncated": len(rows) > 101,
                    "headers": rows[0] if rows else [],
                }
            )
        return {
            "url": page.url,
            "title": page.title,
            "tables_found": len(tables),
            "tables": tables,
        }

    @staticmethod
    def _tokens(value: str) -> List[str]:
        return re.findall(r"[a-z0-9]+", value.casefold())

    async def search(self, query: str, limit: int = 5) -> Dict[str, Any]:
        if not query.strip():
            return {"query": query, "total": 0, "pages": []}
        pages = await self._cached_pages()
        if not pages:
            return {
                "query": query,
                "total": 0,
                "pages": [],
                "message": "No Placed-27 index is cached. Run placed27_refresh first.",
            }

        corpus = [
            self._tokens(
                " ".join([page.retrieval_text(), page.summary])
            )
            for page in pages
        ]
        non_empty = [index for index, tokens in enumerate(corpus) if tokens]
        if not non_empty:
            return {"query": query, "total": 0, "pages": []}

        bm25 = BM25Okapi([corpus[index] for index in non_empty])
        scores = bm25.get_scores(self._tokens(query))
        query_tokens = set(self._tokens(query))
        ranked = []
        for position, score in enumerate(scores):
            document_tokens = set(corpus[non_empty[position]])
            overlap = len(query_tokens.intersection(document_tokens))
            # BM25 can legitimately return 0 for rare terms in a tiny corpus.
            # Keep exact lexical matches and use overlap as a deterministic tie-breaker.
            if overlap:
                ranked.append((non_empty[position], float(score), overlap))
        ranked.sort(key=lambda item: (item[1], item[2]), reverse=True)

        results = []
        for index, score, overlap in ranked[: max(1, min(limit, 20))]:
            page = pages[index]
            excerpt_source = page.summary or page.retrieval_text()
            query_terms = self._tokens(query)
            excerpt = excerpt_source[:700]
            for term in query_terms:
                position = excerpt_source.casefold().find(term)
                if position >= 0:
                    start = max(0, position - 180)
                    excerpt = excerpt_source[start : start + 520]
                    break
            results.append(
                {
                    "url": page.url,
                    "title": page.title,
                    "score": round(float(score), 4),
                    "matched_terms": overlap,
                    "excerpt": excerpt,
                    "page_type": page.page_type,
                }
            )
        return {"query": query, "total": len(results), "pages": results}

    async def ask(self, question: str, limit: int = 4) -> Dict[str, Any]:
        if not question.strip():
            raise ValueError("question cannot be empty.")
        results = await self.search(question, limit=limit)
        if not results["pages"]:
            return {
                "question": question,
                "answer": "No indexed Placed-27 pages were found. Run placed27_refresh first.",
                "sources": [],
            }

        all_pages = await self._cached_pages()
        pages_by_url = {page.url: page for page in all_pages}
        selected = [
            pages_by_url[item["url"]]
            for item in results["pages"]
            if item["url"] in pages_by_url
        ]
        if not settings.local_llm_enabled:
            raise RuntimeError(
                "Local Ollama Q&A is disabled. Set LOCAL_LLM_ENABLED=true to enable it."
            )
        if not await local_llm.is_available():
            raise RuntimeError(
                "Local Ollama is not reachable. Start Ollama and pull the configured "
                f"model ({settings.ollama_model}); this tool does not use hosted LLM APIs."
            )
        answer = await local_llm.answer(question, selected)
        return {
            "question": question,
            "answer": answer,
            "sources": [
                {"url": page.url, "title": page.title}
                for page in selected
            ],
            "model": settings.ollama_model,
            "provider": "local_ollama",
        }


placed27_client = Placed27Client()
