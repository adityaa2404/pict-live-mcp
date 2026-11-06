from __future__ import annotations

import asyncio
from typing import List
from urllib.parse import urlparse

from pydantic import BaseModel, Field

from app.config.settings import settings
from app.parser.site_extractor import CrawledPage


class GroundedFact(BaseModel):
    label: str
    value: str
    evidence: str


class PageInsight(BaseModel):
    page_type: str = "unknown"
    summary: str = ""
    facts: List[GroundedFact] = Field(default_factory=list)


class LocalLLMService:
    """LangChain model adapter that only permits a loopback Ollama endpoint."""

    @staticmethod
    def _validate_local_endpoint() -> tuple[str, int]:
        parsed = urlparse(settings.ollama_base_url)
        host = (parsed.hostname or "").casefold()
        if parsed.scheme not in {"http", "https"} or host not in {
            "localhost", "127.0.0.1", "::1"
        }:
            raise ValueError(
                "Local-only policy: OLLAMA_BASE_URL must point to localhost or 127.0.0.1."
            )
        return host, parsed.port or (443 if parsed.scheme == "https" else 80)

    @classmethod
    async def is_available(cls, timeout: float = 0.45) -> bool:
        host, port = cls._validate_local_endpoint()
        writer = None
        try:
            _, writer = await asyncio.wait_for(
                asyncio.open_connection(host, port),
                timeout=timeout,
            )
            return True
        except (OSError, asyncio.TimeoutError):
            return False
        finally:
            if writer is not None:
                writer.close()
                try:
                    await writer.wait_closed()
                except OSError:
                    pass

    @classmethod
    def _model(cls):
        cls._validate_local_endpoint()
        from langchain_ollama import ChatOllama

        return ChatOllama(
            base_url=settings.ollama_base_url,
            model=settings.ollama_model,
            temperature=0,
            num_ctx=settings.ollama_num_ctx,
            num_predict=512,
            keep_alive="60s",
        )

    @staticmethod
    def _normalise(value: str) -> str:
        return " ".join(value.casefold().split())

    async def inspect_page(self, page: CrawledPage) -> PageInsight:
        model = self._model().with_structured_output(
            PageInsight,
            method="json_schema",
        )
        prompt = (
            "Classify and summarize this page. Extract only facts directly supported "
            "by the page text. Every fact must include an exact, short evidence quote "
            "copied from the source. Do not infer missing placement figures, people, "
            "companies, salaries, dates, or outcomes. Return an empty facts list when "
            "the page does not explicitly support facts.\n\n"
            f"URL: {page.url}\nTITLE: {page.title}\n"
            f"SOURCE TEXT:\n{page.retrieval_text()[:12000]}"
        )
        insight = await model.ainvoke(prompt)
        source = self._normalise(page.retrieval_text())
        grounded = [
            fact for fact in insight.facts
            if (
                fact.evidence
                and fact.value
                and self._normalise(fact.evidence) in source
                and self._normalise(fact.value) in self._normalise(fact.evidence)
            )
        ]
        return PageInsight(
            page_type=insight.page_type,
            summary=insight.summary,
            facts=grounded,
        )

    async def answer(self, question: str, pages: List[CrawledPage]) -> str:
        if not pages:
            raise ValueError("No indexed Placed-27 pages are available for this question.")

        context_parts = []
        remaining = 12000
        for index, page in enumerate(pages, start=1):
            block = (
                f"[SOURCE {index}]\nURL: {page.url}\nTITLE: {page.title}\n"
                f"CONTENT:\n{page.retrieval_text()[: min(3500, remaining)]}\n"
            )
            if remaining <= 0:
                break
            context_parts.append(block)
            remaining -= len(block)

        prompt = (
            "Answer the user's question using only the source material below. "
            "Do not use outside knowledge or invent missing values. When the sources "
            "do not contain the answer, say so. Cite supporting sources inline as "
            "[SOURCE 1], [SOURCE 2], etc.\n\n"
            f"QUESTION:\n{question}\n\nSOURCE MATERIAL:\n"
            + "\n".join(context_parts)
        )
        response = await self._model().ainvoke(prompt)
        content = response.content
        if isinstance(content, str):
            return content.strip()
        if isinstance(content, list):
            return "\n".join(
                item.get("text", "") if isinstance(item, dict) else str(item)
                for item in content
            ).strip()
        return str(content).strip()


local_llm = LocalLLMService()
