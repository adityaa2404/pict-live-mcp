from __future__ import annotations

import asyncio
import hashlib
import re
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

    async def refresh(self, force: bool = False, max_pages: int = 25) -> Dict[str, Any]:
        cached = await self._cached_pages()
        if cached and not force:
            return {
                "source_url": self.base_url,
                "pages_indexed": len(cached),
                "cache_hit": True,
                "failed_urls": [],
                "llm_status": self.last_report.get("llm_status", "cached"),
            }

        async with self._refresh_lock:
            cached = await self._cached_pages()
            if cached and not force:
                return {
                    "source_url": self.base_url,
                    "pages_indexed": len(cached),
                    "cache_hit": True,
                    "failed_urls": [],
                    "llm_status": self.last_report.get("llm_status", "cached"),
                }

            graph = build_placed27_graph()
            page_limit = max(1, min(max_pages, settings.agent_max_pages))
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
                },
                config={
                    # Each crawl batch takes a crawl + frontier-expansion step.
                    # Raise LangGraph's default recursion guard for larger bounded crawls.
                    "recursion_limit": max(25, page_limit * 2 + 10),
                },
            )
            pages = [
                CrawledPage.model_validate(item)
                for item in state.get("documents", [])
            ]
            failures = state.get("failures", [])
            cache_action = "no_pages_returned"

            if pages and failures and cached:
                # A partial refresh must not discard previously indexed pages that
                # failed in the current run. Fresh pages replace older versions by URL.
                merged = {page.url: page for page in cached}
                merged.update({page.url: page for page in pages})
                pages = list(merged.values())
                cache_action = "merged_partial_refresh"
            elif pages and failures:
                cache_action = "cached_partial_initial_index"
            elif pages:
                cache_action = "cached_complete_refresh"

            if pages:
                await cache_manager.set(
                    self.cache_key,
                    [page.model_dump() for page in pages],
                    ttl=settings.site_cache_ttl_seconds,
                )
            elif cached:
                pages = cached
                cache_action = "preserved_previous_index"

            self.last_report = {
                "source_url": self.base_url,
                "pages_indexed": len(pages),
                "pages_visited": len(state.get("visited", [])),
                "failed_urls": failures,
                "cache_action": cache_action,
                "llm_status": state.get("llm_status", "not_requested"),
                "llm_enriched_pages": state.get("llm_enriched_pages", []),
            }
            return self.last_report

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

        html = await crawl4ai_runtime.fetch_html(
            target,
            bypass_cache=False,
        )
        page = SiteExtractor.extract(target, html, base_url=self.base_url)
        pages.append(page)
        await cache_manager.set(
            self.cache_key,
            [item.model_dump() for item in pages],
            ttl=settings.site_cache_ttl_seconds,
        )
        return page.model_dump()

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
