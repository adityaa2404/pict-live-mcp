from __future__ import annotations

import asyncio
import hashlib
import json
import re
from typing import Dict, List, Optional
from urllib.parse import urlparse

from pydantic import BaseModel, Field

from app.config.settings import settings
from app.models.schemas import Interview
from app.parser.site_extractor import CrawledPage


class GroundedFact(BaseModel):
    label: str
    value: str
    evidence: str


class PageInsight(BaseModel):
    page_type: str = "unknown"
    summary: str = ""
    facts: List[GroundedFact] = Field(default_factory=list)


class InterviewMetadataFallback(BaseModel):
    """Metadata-only fallback. Values must be backed by exact page evidence."""

    company: str
    role: Optional[str] = None
    author: Optional[str] = None
    batch: Optional[str] = None
    branch: Optional[str] = None
    mode: Optional[str] = None
    location: Optional[str] = None
    date: Optional[str] = None
    cgpa: Optional[str] = None
    reads: Optional[str] = None
    offer_status: Optional[str] = None
    evidence: Dict[str, str] = Field(default_factory=dict)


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
    def _model(cls, *, reasoning: bool | None = None):
        cls._validate_local_endpoint()
        from langchain_ollama import ChatOllama

        return ChatOllama(
            base_url=settings.ollama_base_url,
            model=settings.ollama_model,
            temperature=0,
            num_ctx=settings.ollama_num_ctx,
            num_predict=512,
            keep_alive="60s",
            reasoning=reasoning,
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


    async def extract_interview_metadata(self, page: CrawledPage) -> Optional[Interview]:
        """Recover PICT metadata only when every accepted value has exact evidence."""
        if not settings.local_llm_enabled or not await self.is_available():
            return None

        prompt = (
            "Return exactly one JSON object and no markdown. The object must contain "
            "these fields: company (required string), role, author, batch, branch, "
            "mode, location, date, cgpa, reads, offer_status (optional strings or "
            "null), and evidence (object mapping each non-null field to an exact "
            "short quote from SOURCE TEXT). Extract ONLY fields explicitly present "
            "in SOURCE TEXT. Never infer a company from a URL, guess missing metadata, "
            "or invent interview rounds. If a field cannot be quoted exactly, set it "
            "to null. For cgpa and reads, return source-formatted text.\n\n"
            f"URL: {page.url}\nTITLE: {page.title}\n"
            f"SOURCE TEXT:\n{page.retrieval_text()[:10000]}"
        )
        # Qwen 3.5 can spend its output budget in the thinking channel and
        # leave message.content empty. Disable reasoning for this extraction call.
        # Its Ollama JSON-format enforcement is not reliable with thinking
        # disabled, so request JSON in the prompt and validate it ourselves.
        response = await self._model(reasoning=False).ainvoke(prompt)
        raw = response.content
        if isinstance(raw, list):
            raw = "\n".join(
                item.get("text", "") if isinstance(item, dict) else str(item)
                for item in raw
            )
        if not isinstance(raw, str) or not raw.strip():
            raise ValueError(
                "Ollama returned empty metadata content with reasoning disabled. "
                "Check the configured model and Ollama version."
            )

        candidate = raw.strip()
        if candidate[:7].casefold() == "```json":
            candidate = candidate[7:].strip()
        elif candidate.startswith("```"):
            candidate = candidate[3:].strip()
        if candidate.endswith("```"):
            candidate = candidate[:-3].strip()
        start, end = candidate.find("{"), candidate.rfind("}")
        if start < 0 or end <= start:
            raise ValueError(
                f"Ollama metadata response contained no JSON object: {raw[:240]}"
            )
        try:
            extracted = InterviewMetadataFallback.model_validate(
                json.loads(candidate[start:end + 1])
            )
        except Exception as exc:
            raise ValueError(
                "Ollama metadata JSON/schema validation failed: "
                f"{exc}; output={candidate[:240]}"
            ) from exc

        source = self._normalise(page.retrieval_text())

        def grounded(field: str, value: Optional[str]) -> Optional[str]:
            if not value:
                return None
            evidence = extracted.evidence.get(field, "")
            normal_value = self._normalise(value)
            normal_evidence = self._normalise(evidence)
            if (
                not evidence
                or normal_evidence not in source
                or normal_value not in normal_evidence
            ):
                return None
            return value.strip()

        company = grounded("company", extracted.company)
        if not company:
            return None

        def parse_number(value: Optional[str]) -> Optional[float]:
            if not value:
                return None
            match = re.search(r"\d+(?:\.\d+)?", value.replace(",", ""))
            return float(match.group(0)) if match else None

        reads_value = grounded("reads", extracted.reads)
        reads_match = re.search(r"[\d,]+", reads_value or "")
        reads = int(reads_match.group(0).replace(",", "")) if reads_match else None
        source_hash = hashlib.sha1(page.url.encode("utf-8")).hexdigest()[:16]

        return Interview(
            id=f"pict-{source_hash}",
            source_url=page.url,
            company=company,
            role=grounded("role", extracted.role),
            author=grounded("author", extracted.author),
            batch=grounded("batch", extracted.batch),
            branch=grounded("branch", extracted.branch),
            mode=grounded("mode", extracted.mode),
            location=grounded("location", extracted.location),
            date=grounded("date", extracted.date),
            cgpa=parse_number(grounded("cgpa", extracted.cgpa)),
            reads=reads,
            offer_status=grounded("offer_status", extracted.offer_status),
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
