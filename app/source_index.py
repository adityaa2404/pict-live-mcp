"""Persistent, source-linked metadata for incremental crawls.

This module deliberately stores an index projection rather than an archive of
the source website.  The source URL remains the authority; the projection only
contains the fields needed to find, classify, rank, and revisit that URL.

The Redis representation uses ordinary JSON strings and sets.  That keeps it
compatible with a local Redis instance and Upstash Redis without making the
MCP tool layer depend on either provider's search API.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from typing import Literal, Optional
from urllib.parse import urlsplit, urlunsplit

import redis.asyncio as aioredis
from pydantic import BaseModel, Field

from app.config.settings import settings
from app.cache.manager import cache_manager
from app.models.schemas import Interview
from app.utils.logger import logger


INDEX_SCHEMA_VERSION = 2
_WHITESPACE = re.compile(r"\s+")
_NON_SLUG = re.compile(r"[^a-z0-9]+")
_GENERIC_RETRIEVAL_QUERIES = {
    "interview",
    "interviews",
    "experience",
    "experiences",
    "interview experience",
    "interview experiences",
}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def canonicalize_url(url: str) -> str:
    """Return one stable key for a public source page.

    PICT experience URLs do not use query parameters to identify a record.
    Dropping fragments and query strings prevents tracking parameters from
    creating duplicate source registry entries.
    """

    parsed = urlsplit(url.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("source URL must be an absolute http(s) URL")
    path = parsed.path.rstrip("/") or "/"
    return urlunsplit((parsed.scheme.casefold(), parsed.netloc.casefold(), path, "", ""))


def slugify(value: Optional[str]) -> Optional[str]:
    if not value or not value.strip():
        return None
    return _NON_SLUG.sub("-", value.casefold()).strip("-") or None


def _clean(value: Optional[str]) -> str:
    return _WHITESPACE.sub(" ", value or "").strip()


def normalize_retrieval_query(value: str) -> str:
    """Drop a generic request label that is not source-page evidence.

    The PICT source projection represents an interview by its structured page
    type, not by requiring the literal words ``interview experience`` inside
    the extracted content.  With a company filter, those phrases mean "list
    this company's records", whereas a topic such as ``system design`` is a
    genuine content constraint.
    """

    cleaned = _clean(value)
    return "" if cleaned.casefold() in _GENERIC_RETRIEVAL_QUERIES else cleaned


class SourceProjection(BaseModel):
    """Searchable metadata retained for one canonical public source URL."""

    schema_version: int = INDEX_SCHEMA_VERSION
    source_id: str
    canonical_url: str
    source_url: str
    interview_id: Optional[str] = None
    author: Optional[str] = None
    date: Optional[str] = None
    round_count: Optional[int] = None
    offer_status: Optional[str] = None
    page_type: Literal["interview"] = "interview"
    company: str
    company_slug: Optional[str] = None
    role: Optional[str] = None
    role_family: Optional[str] = None
    employment_type: Optional[str] = None
    batch: Optional[str] = None
    branch: Optional[str] = None
    technologies: list[str] = Field(default_factory=list)
    searchable_text: str
    technology_search_text: str = ""
    content_hash: str
    last_seen_at: str
    last_checked_at: str
    last_changed_at: str
    extraction_status: Literal["parsed", "recovered"] = "parsed"
    extraction_method: str = "deterministic_parser"
    parser_version: str = "pict-extractor-v1"


class SourceRegistryEntry(BaseModel):
    """Long-lived revisit metadata for a URL, including unparseable pages."""

    schema_version: int = INDEX_SCHEMA_VERSION
    source_id: str
    canonical_url: str
    page_type: Literal["interview", "unknown"] = "interview"
    first_seen_at: str
    last_seen_at: str
    last_checked_at: Optional[str] = None
    last_changed_at: Optional[str] = None
    content_hash: Optional[str] = None
    etag: Optional[str] = None
    last_modified: Optional[str] = None
    extraction_status: Literal["discovered", "parsed", "recovered", "rejected", "fetch_failed"] = "discovered"
    parser_version: Optional[str] = None


class IndexWriteResult(BaseModel):
    canonical_url: str
    status: Literal["created", "updated", "unchanged"]
    projection: SourceProjection


class SourceIndexQuery(BaseModel):
    query: str = ""
    company_slug: Optional[str] = None
    role_family: Optional[str] = None
    employment_type: Optional[str] = None
    batch: Optional[str] = None
    limit: int = 10


def classify_role(role: Optional[str], source_url: str = "") -> tuple[Optional[str], Optional[str]]:
    """Map source labels into conservative filterable role fields.

    The raw role is preserved.  We only infer a canonical family/type when the
    source label or stable URL slug contains an unambiguous token.
    """

    text = f"{role or ''} {source_url}".casefold()
    role_family = None
    if re.search(r"\b(?:sde|software[- ]?development|software[- ]?engineer)\b", text):
        role_family = "sde"
    elif re.search(r"\b(?:data[- ]?scientist|data[- ]?engineer|ml[- ]?engineer)\b", text):
        role_family = "data"
    elif re.search(r"\b(?:qa|quality[- ]?assurance|test(?:ing)?[- ]?engineer)\b", text):
        role_family = "qa"
    elif re.search(r"\b(?:product[- ]?manager|\bpm\b)\b", text):
        role_family = "product"

    employment_type = "intern" if re.search(r"\bintern(?:ship)?\b", text) else None
    if employment_type is None and re.search(r"\b(?:full[- ]?time|fte)\b", text):
        employment_type = "fte"
    return role_family, employment_type


def projection_from_interview(
    interview: Interview,
    *,
    source_id: str,
    extraction_method: str = "deterministic_parser",
    parser_version: str = "pict-extractor-v1",
    observed_at: Optional[str] = None,
) -> SourceProjection:
    observed_at = observed_at or utc_now()
    canonical_url = canonicalize_url(interview.source_url)
    role_family, employment_type = classify_role(interview.role, canonical_url)
    technology_parts = [
        " ".join(interview.technologies),
        " ".join(interview.questions),
        " ".join(round_detail.round_name for round_detail in interview.rounds),
        " ".join(round_detail.description for round_detail in interview.rounds),
        " ".join(interview.tips),
    ]
    technology_search_text = _clean(" ".join(technology_parts))[:32_000]
    searchable_parts = [
        interview.company,
        interview.role or "",
        interview.author or "",
        interview.batch or "",
        interview.branch or "",
        technology_search_text,
    ]
    searchable_text = _clean(" ".join(searchable_parts))[:32_000]
    # A hash of the retained projection prevents volatile page chrome, reads,
    # and comments from creating false changes while retaining search-relevant
    # changes such as questions, rounds, and role metadata.
    fingerprint = {
        "company": interview.company,
        "role": interview.role,
        "author": interview.author,
        "date": interview.date,
        "offer_status": interview.offer_status,
        "batch": interview.batch,
        "branch": interview.branch,
        "technologies": interview.technologies,
        "questions": interview.questions,
        "rounds": [round_detail.model_dump() for round_detail in interview.rounds],
        "tips": interview.tips,
    }
    content_hash = hashlib.sha256(
        json.dumps(fingerprint, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()
    return SourceProjection(
        source_id=source_id,
        canonical_url=canonical_url,
        source_url=interview.source_url,
        interview_id=interview.id,
        author=interview.author,
        date=interview.date,
        round_count=len(interview.rounds),
        offer_status=interview.offer_status,
        company=interview.company,
        company_slug=slugify(interview.company),
        role=interview.role,
        role_family=role_family,
        employment_type=employment_type,
        batch=interview.batch,
        branch=interview.branch,
        technologies=list(dict.fromkeys(interview.technologies)),
        searchable_text=searchable_text,
        technology_search_text=technology_search_text,
        content_hash=content_hash,
        last_seen_at=observed_at,
        last_checked_at=observed_at,
        last_changed_at=observed_at,
        extraction_method=extraction_method,
        parser_version=parser_version,
    )


class SourceIndex:
    """Redis-first source registry with an in-process fallback for local work."""

    def __init__(self, redis_url: Optional[str] = None, prefix: Optional[str] = None) -> None:
        self._redis_url = redis_url if redis_url is not None else settings.index_redis_url
        self._prefix = (prefix if prefix is not None else settings.index_key_prefix).rstrip(":")
        self._redis_client: Optional[aioredis.Redis] = None
        self._redis_retry_at = 0.0
        self._upstash_search_initialized = False
        self._upstash_search_available: Optional[bool] = None
        self._memory: dict[str, SourceProjection] = {}
        self._interview_id_urls: dict[str, str] = {}
        self._registry: dict[str, SourceRegistryEntry] = {}
        self._company_members: dict[str, set[str]] = {}
        self._query_generation = 0

    def _key(self, *parts: str) -> str:
        return ":".join((self._prefix, *parts))

    @staticmethod
    def _url_hash(canonical_url: str) -> str:
        return hashlib.sha256(canonical_url.encode("utf-8")).hexdigest()

    def _interview_id_key(self, interview_id: str) -> str:
        digest = hashlib.sha256(interview_id.encode("utf-8")).hexdigest()
        return self._key("interview-id", digest)

    @staticmethod
    def _stable_interview_id(source_url: str) -> str:
        digest = hashlib.sha1(source_url.encode("utf-8")).hexdigest()[:16]
        return f"pict-{digest}"

    async def _redis(self) -> Optional[aioredis.Redis]:
        if not self._redis_url:
            return None
        if self._redis_client is not None:
            return self._redis_client

        import time

        if time.monotonic() < self._redis_retry_at:
            return None
        try:
            client = aioredis.from_url(
                self._redis_url,
                decode_responses=True,
                socket_connect_timeout=1.5,
                socket_timeout=1.5,
            )
            await client.ping()
            self._redis_client = client
            logger.info("Connected to persistent source index.")
            return client
        except Exception as exc:
            self._redis_retry_at = time.monotonic() + max(1, settings.redis_retry_seconds)
            logger.warning("Persistent source index unavailable ({}); using local fallback.", exc)
            return None

    async def _ensure_upstash_search(self, client: aioredis.Redis) -> None:
        """Create the provider-specific index once when explicitly enabled.

        Normal Redis does not implement SEARCH.*.  A failure therefore leaves
        the portable projection-scan path available instead of breaking a
        crawl.
        """

        if not settings.index_search_enabled or self._upstash_search_initialized:
            return
        try:
            await client.execute_command(
                "SEARCH.CREATE",
                settings.index_search_name,
                "ON",
                "STRING",
                "PREFIX",
                "1",
                self._key("page") + ":",
                "EXISTSOK",
                "SCHEMA",
                "company",
                "TEXT",
                "NOSTEM",
                "company_slug",
                "KEYWORD",
                "role_family",
                "KEYWORD",
                "employment_type",
                "KEYWORD",
                "batch",
                "KEYWORD",
                "technologies",
                "TEXT",
                "searchable_text",
                "TEXT",
                "last_checked_at",
                "DATE",
                "FAST",
            )
            self._upstash_search_initialized = True
            self._upstash_search_available = True
            logger.info("Ensured Upstash Search index {}.", settings.index_search_name)
        except Exception as exc:
            # Keep this disabled for the process after a capability failure;
            # retries happen after a restart/configuration correction.
            self._upstash_search_initialized = True
            self._upstash_search_available = False
            logger.warning("Upstash Search setup unavailable ({}); using projection scan.", exc)

    @staticmethod
    def _upstash_result_projections(raw: object) -> list[SourceProjection]:
        """Decode both redis-py and RESP forms of ``SEARCH.QUERY`` results."""

        if isinstance(raw, str):
            try:
                raw = json.loads(raw)
            except json.JSONDecodeError:
                return []
        if not isinstance(raw, list):
            return []

        results: list[SourceProjection] = []
        for row in raw:
            data: object = None
            if isinstance(row, dict):
                data = row.get("data") or row.get("value") or row.get("document")
            elif isinstance(row, (list, tuple)) and len(row) >= 3:
                # Upstash's RESP response is [key, score, [[path, json]]].
                fields = row[2]
                if isinstance(fields, (list, tuple)) and fields:
                    first = fields[0]
                    if isinstance(first, (list, tuple)) and len(first) >= 2:
                        data = first[1]
            if isinstance(data, str):
                try:
                    data = json.loads(data)
                except json.JSONDecodeError:
                    continue
            if not isinstance(data, dict):
                continue
            try:
                results.append(SourceProjection.model_validate(data))
            except Exception:
                continue
        return results

    async def _search_upstash(
        self, client: aioredis.Redis, query: SourceIndexQuery, limit: int
    ) -> Optional[list[SourceProjection]]:
        """Query Upstash Search when configured, otherwise return ``None``.

        A ``None`` result means capability/transport failure and deliberately
        falls back to the portable Redis projection scan.  An empty list is a
        genuine index miss and must not be mistaken for a failed query.
        """

        await self._ensure_upstash_search(client)
        if not self._upstash_search_available:
            return None
        filters: dict[str, object] = {}
        if query.query.strip():
            filters["searchable_text"] = query.query.strip()
        if query.company_slug:
            filters["company_slug"] = {"$eq": slugify(query.company_slug)}
        if query.role_family:
            filters["role_family"] = {"$eq": query.role_family.casefold().strip()}
        if query.employment_type:
            filters["employment_type"] = {"$eq": query.employment_type.casefold().strip()}
        if query.batch:
            filters["batch"] = {"$eq": query.batch.strip()}
        try:
            raw = await client.execute_command(
                "SEARCH.QUERY", settings.index_search_name, json.dumps(filters), "LIMIT", limit
            )
            return self._upstash_result_projections(raw)
        except Exception as exc:
            logger.warning("Upstash Search query unavailable ({}); using projection scan.", exc)
            self._upstash_search_available = False
            return None
    async def wait_for_search_indexing(self) -> Optional[bool]:
        """Wait once after a recovery batch before an immediate Search retry.

        Upstash Search indexes writes asynchronously. This is a batch-level
        barrier, not something called after every individual projection write.
        None means Search is disabled; False means the barrier was unavailable
        and callers should use the Redis projection-scan fallback.
        """
        if not settings.index_search_enabled:
            return None

        client = await self._redis()
        if client is None:
            return False

        await self._ensure_upstash_search(client)
        if not self._upstash_search_available:
            return False

        try:
            result = await client.execute_command(
                "SEARCH.WAITINDEXING", settings.index_search_name
            )
            if int(result or 0) != 1:
                self._upstash_search_available = False
                logger.warning(
                    "Upstash Search index {} was not ready; using projection scans.",
                    settings.index_search_name,
                )
                return False
            return True
        except Exception as exc:
            # Keep retrieval correct when the immediate Search barrier fails.
            self._upstash_search_available = False
            logger.warning(
                "Upstash Search indexing wait failed ({}); using projection scans.",
                exc,
            )
            return False

    async def get(self, url: str) -> Optional[SourceProjection]:
        canonical_url = canonicalize_url(url)
        key = self._key("url", self._url_hash(canonical_url))
        client = await self._redis()
        if client is not None:
            try:
                raw = await client.get(key)
                if raw is not None:
                    return SourceProjection.model_validate_json(raw)
            except Exception as exc:
                logger.warning("Source-index read failed ({}); using local fallback.", exc)
        return self._memory.get(canonical_url)

    async def get_by_interview_id(self, interview_id: str) -> Optional[SourceProjection]:
        """Resolve an interview ID without loading the legacy interview archive."""
        value = interview_id.strip()
        if not value:
            return None

        canonical_url = self._interview_id_urls.get(value)
        client = await self._redis()
        if canonical_url is None and client is not None:
            try:
                canonical_url = await client.get(self._interview_id_key(value))
            except Exception as exc:
                logger.warning("Interview-ID lookup failed ({}); scanning projections.", exc)

        if canonical_url:
            projection = await self.get(canonical_url)
            if projection is not None:
                return projection

        # Compatibility for projections written before the interview-ID
        # reverse map existed. The ID is deterministic from the source URL.
        for projection in await self._all_projections():
            candidate_id = projection.interview_id or self._stable_interview_id(projection.source_url)
            if candidate_id == value:
                return projection
        return None

    async def get_registry(self, url: str) -> Optional[SourceRegistryEntry]:
        canonical_url = canonicalize_url(url)
        key = self._key("registry", self._url_hash(canonical_url))
        client = await self._redis()
        if client is not None:
            try:
                raw = await client.get(key)
                if raw is not None:
                    return SourceRegistryEntry.model_validate_json(raw)
            except Exception as exc:
                logger.warning("Source-registry read failed ({}); using local fallback.", exc)
        return self._registry.get(canonical_url)

    async def update_http_validators(
        self,
        url: str,
        *,
        etag: Optional[str] = None,
        last_modified: Optional[str] = None,
    ) -> None:
        """Persist HTTP validators without changing extraction/freshness status."""
        canonical_url = canonicalize_url(url)
        existing = await self.get_registry(canonical_url)
        now = utc_now()
        entry = SourceRegistryEntry(
            source_id=existing.source_id if existing else "pict-live",
            canonical_url=canonical_url,
            page_type=existing.page_type if existing else "interview",
            first_seen_at=existing.first_seen_at if existing else now,
            last_seen_at=existing.last_seen_at if existing else now,
            last_checked_at=existing.last_checked_at if existing else None,
            last_changed_at=existing.last_changed_at if existing else None,
            content_hash=existing.content_hash if existing else None,
            etag=etag if etag is not None else (existing.etag if existing else None),
            last_modified=(
                last_modified if last_modified is not None
                else (existing.last_modified if existing else None)
            ),
            extraction_status=existing.extraction_status if existing else "discovered",
            parser_version=existing.parser_version if existing else None,
        )
        await self._save_registry(entry)

    async def _save_registry(self, entry: SourceRegistryEntry) -> None:
        canonical_url = entry.canonical_url
        self._registry[canonical_url] = entry
        client = await self._redis()
        if client is None:
            return
        try:
            await client.set(
                self._key("registry", self._url_hash(canonical_url)),
                entry.model_dump_json(),
            )
        except Exception as exc:
            logger.warning("Source-registry write failed ({}); retained local entry.", exc)

    async def observe_urls(
        self,
        urls: list[str],
        *,
        source_id: str,
        page_type: Literal["interview", "unknown"] = "interview",
        observed_at: Optional[str] = None,
    ) -> int:
        """Register discovered URLs without retaining their page content."""

        observed_at = observed_at or utc_now()
        observed = 0
        for url in urls:
            canonical_url = canonicalize_url(url)
            existing = await self.get_registry(canonical_url)
            entry = SourceRegistryEntry(
                source_id=source_id,
                canonical_url=canonical_url,
                page_type=page_type,
                first_seen_at=existing.first_seen_at if existing else observed_at,
                last_seen_at=observed_at,
                last_checked_at=existing.last_checked_at if existing else None,
                last_changed_at=existing.last_changed_at if existing else None,
                content_hash=existing.content_hash if existing else None,
                etag=existing.etag if existing else None,
                last_modified=existing.last_modified if existing else None,
                extraction_status=existing.extraction_status if existing else "discovered",
                parser_version=existing.parser_version if existing else None,
            )
            await self._save_registry(entry)
            observed += 1
        return observed

    async def upsert(self, projection: SourceProjection) -> IndexWriteResult:
        canonical_url = canonicalize_url(projection.canonical_url)
        existing = await self.get(canonical_url)
        status: Literal["created", "updated", "unchanged"]
        if existing is None:
            status = "created"
        elif existing.content_hash == projection.content_hash:
            status = "unchanged"
            projection.last_changed_at = existing.last_changed_at
        else:
            status = "updated"

        if existing is not None:
            if existing.interview_id and existing.interview_id != projection.interview_id:
                if self._interview_id_urls.get(existing.interview_id) == canonical_url:
                    self._interview_id_urls.pop(existing.interview_id, None)
            if existing.company_slug and existing.company_slug != projection.company_slug:
                members = self._company_members.get(existing.company_slug)
                if members is not None:
                    members.discard(canonical_url)
                    if not members:
                        self._company_members.pop(existing.company_slug, None)

        self._memory[canonical_url] = projection
        if projection.interview_id:
            self._interview_id_urls[projection.interview_id] = canonical_url
        if projection.company_slug:
            self._company_members.setdefault(projection.company_slug, set()).add(canonical_url)

        client = await self._redis()
        if client is not None:
            try:
                await self._ensure_upstash_search(client)
                key = self._key("url", self._url_hash(canonical_url))
                payload = projection.model_dump_json()
                # The page document is the source of truth. The URL map,
                # company membership, and interview-ID map are derived indexes.
                async with client.pipeline(transaction=True) as pipe:
                    pipe.set(key, payload)
                    pipe.set(self._key("page", self._url_hash(canonical_url)), payload)
                    pipe.sadd(self._key("page-keys"), self._url_hash(canonical_url))
                    if existing is not None:
                        if existing.company_slug and existing.company_slug != projection.company_slug:
                            pipe.srem(self._key("company", existing.company_slug), canonical_url)
                        if existing.interview_id and existing.interview_id != projection.interview_id:
                            old_id_hash = hashlib.sha256(existing.interview_id.encode("utf-8")).hexdigest()
                            pipe.delete(self._interview_id_key(existing.interview_id))
                            pipe.srem(self._key("interview-id-keys"), old_id_hash)
                    if projection.company_slug:
                        pipe.sadd(self._key("company", projection.company_slug), canonical_url)
                        pipe.sadd(self._key("company-keys"), projection.company_slug)
                    if projection.interview_id:
                        new_id_hash = hashlib.sha256(projection.interview_id.encode("utf-8")).hexdigest()
                        pipe.set(self._interview_id_key(projection.interview_id), canonical_url)
                        pipe.sadd(self._key("interview-id-keys"), new_id_hash)
                    await pipe.execute()
            except Exception as exc:
                logger.warning("Source-index write failed ({}); retained local projection.", exc)
        if status != "unchanged":
            self._query_generation += 1
            if client is not None:
                try:
                    self._query_generation = int(await client.incr(self._key("query-generation")))
                except Exception as exc:
                    logger.warning("Source-index generation update failed ({}).", exc)
        prior_registry = await self.get_registry(canonical_url)
        await self._save_registry(
            SourceRegistryEntry(
                source_id=projection.source_id,
                canonical_url=canonical_url,
                first_seen_at=(prior_registry.first_seen_at if prior_registry else projection.last_seen_at),
                last_seen_at=projection.last_seen_at,
                last_checked_at=projection.last_checked_at,
                last_changed_at=projection.last_changed_at,
                content_hash=projection.content_hash,
                etag=prior_registry.etag if prior_registry else None,
                last_modified=prior_registry.last_modified if prior_registry else None,
                extraction_status=("recovered" if projection.extraction_method != "deterministic_parser" else "parsed"),
                parser_version=projection.parser_version,
            )
        )
        return IndexWriteResult(canonical_url=canonical_url, status=status, projection=projection)

    @staticmethod
    def _matches_query(projection: SourceProjection, query: SourceIndexQuery) -> bool:
        if query.company_slug and projection.company_slug != slugify(query.company_slug):
            return False
        if query.role_family and projection.role_family != query.role_family.casefold().strip():
            return False
        if query.employment_type and projection.employment_type != query.employment_type.casefold().strip():
            return False
        if query.batch and projection.batch != query.batch.strip():
            return False
        return all(token in projection.searchable_text.casefold() for token in _clean(query.query).casefold().split())

    async def _all_projections(self) -> list[SourceProjection]:
        values = dict(self._memory)
        client = await self._redis()
        if client is not None:
            try:
                hashes = await client.smembers(self._key("page-keys"))
                keys = [self._key("page", value) for value in hashes]
                if keys:
                    for raw in await client.mget(keys):
                        if raw is None:
                            continue
                        projection = SourceProjection.model_validate_json(raw)
                        values[projection.canonical_url] = projection
            except Exception as exc:
                logger.warning("Source-index projection scan failed ({}).", exc)
        return list(values.values())

    async def list_projections(self) -> list[SourceProjection]:
        """Return searchable metadata only; source-page bodies remain on demand."""
        return await self._all_projections()

    async def has_projections(self) -> bool:
        """Check whether the durable projection set is populated without scanning it."""
        client = await self._redis()
        if client is not None:
            try:
                return bool(await client.scard(self._key("page-keys")))
            except Exception as exc:
                logger.warning("Could not count source-index projections ({}).", exc)
        return bool(self._memory)

    async def search(self, query: SourceIndexQuery) -> list[SourceProjection]:
        """Search persistent projections without loading interview archives.

        The local/standard-Redis fallback performs a bounded projection scan.
        Production Upstash deployments can enable SEARCH.* separately; the
        stored `page:*` documents and schema are intentionally compatible.
        """

        effective_query = query.model_copy(update={"query": normalize_retrieval_query(query.query)})
        limit = max(1, min(effective_query.limit, 100))
        client = await self._redis()
        generation = self._query_generation
        if client is not None:
            try:
                generation = int(await client.get(self._key("query-generation")) or 0)
            except Exception:
                pass
        query_payload = effective_query.model_dump()
        query_payload["limit"] = limit
        cache_hash = hashlib.sha256(
            json.dumps({"generation": generation, **query_payload}, sort_keys=True).encode("utf-8")
        ).hexdigest()
        cache_key = f"pict-query:v1:{cache_hash}"
        cached = await cache_manager.get(cache_key)
        # Ignore empty entries written by an older implementation: they can
        # hide documents that have since become visible to the Search index.
        if isinstance(cached, list) and cached:
            try:
                return [SourceProjection.model_validate(item) for item in cached]
            except Exception:
                pass
        matches = await self._search_upstash(client, effective_query, limit) if client is not None else None
        if matches is None:
            matches = [item for item in await self._all_projections() if self._matches_query(item, effective_query)]
        tokens = _clean(effective_query.query).casefold().split()
        matches.sort(
            key=lambda item: (
                sum(item.searchable_text.casefold().count(token) for token in tokens),
                item.last_checked_at,
            ),
            reverse=True,
        )
        result = matches[:limit]
        # Negative search results are cheap to recompute and must not become
        # sticky false negatives during eventual Search-index visibility.
        if result:
            await cache_manager.set(
                cache_key,
                [item.model_dump() for item in result],
                ttl=settings.query_cache_ttl_seconds,
            )
        return result

    async def crawl_priority(self, url: str, requested_company: Optional[str] = None) -> int:
        """Prioritize unknown/failed/stale URLs and an explicitly requested company."""

        registry = await self.get_registry(url)
        projection = await self.get(url)
        if registry is None or projection is None or registry.extraction_status == "discovered":
            priority = 1000
        elif registry.extraction_status in {"fetch_failed", "rejected"}:
            priority = 850
        else:
            priority = 100
        requested_slug = slugify(requested_company)
        if requested_slug and ((projection and projection.company_slug == requested_slug) or requested_slug in canonicalize_url(url)):
            priority += 1000
        return priority

    async def should_revisit(self, url: str, requested_company: Optional[str] = None) -> tuple[bool, str]:
        registry = await self.get_registry(url)
        projection = await self.get(url)
        requested_slug = slugify(requested_company)
        if requested_slug and ((projection and projection.company_slug == requested_slug) or requested_slug in canonicalize_url(url)):
            return True, "requested_company"
        # A registry observation alone never proves a usable extraction.  A
        # crash between registry/status writes must therefore be retried.
        if registry is None or projection is None or registry.extraction_status == "discovered":
            return True, "new"
        if registry.extraction_status in {"fetch_failed", "rejected"}:
            return True, "retry"
        checked = registry.last_checked_at
        if not checked:
            return True, "never_checked"
        try:
            checked_at = datetime.fromisoformat(checked)
            # Treat legacy naive timestamps as UTC.
            if checked_at.tzinfo is None:
                checked_at = checked_at.replace(tzinfo=timezone.utc)
            age = (datetime.now(timezone.utc) - checked_at).total_seconds()
        except (TypeError, ValueError):
            return True, "invalid_freshness"
        return age >= settings.source_revisit_seconds, "stale" if age >= settings.source_revisit_seconds else "fresh"

    async def health(self) -> dict[str, object]:
        client = await self._redis()
        if client is not None:
            await self._ensure_upstash_search(client)
        return {
            "backend": "redis" if client is not None else "memory",
            "configured": bool(self._redis_url),
            "key_prefix": self._prefix,
            "upstash_search_enabled": settings.index_search_enabled,
            "upstash_search_available": self._upstash_search_available,
            "local_projection_count": len(self._memory),
        }

    async def reconcile(self) -> dict[str, object]:
        """Repair secondary Redis indexes from the durable page projections.

        The page:* documents plus page-keys set are authoritative. Company
        membership, interview-ID reverse mappings, URL aliases, and registry
        status are rebuilt or corrected from those projections.
        """
        client = await self._redis()
        if client is None:
            return {
                "backend": "memory",
                "reconciled": False,
                "reason": "persistent_index_unavailable",
                "local_projection_count": len(self._memory),
            }

        hashes = sorted(await client.smembers(self._key("page-keys")))
        page_keys = [self._key("page", value) for value in hashes]
        raw_pages = await client.mget(page_keys) if page_keys else []
        projections: list[SourceProjection] = []
        missing_page_hashes: list[str] = []
        invalid_page_hashes: list[str] = []
        for digest, raw in zip(hashes, raw_pages):
            if raw is None:
                missing_page_hashes.append(str(digest))
                continue
            try:
                projections.append(SourceProjection.model_validate_json(raw))
            except Exception as exc:
                invalid_page_hashes.append(str(digest))
                logger.warning("Removing invalid source projection {} during reconciliation: {}", digest, exc)

        expected_companies: dict[str, set[str]] = {}
        expected_ids: dict[str, str] = {}
        expected_registries: dict[str, SourceRegistryEntry] = {}
        repaired_url_mappings = 0
        repaired_registry_entries = 0

        async with client.pipeline(transaction=True) as pipe:
            for digest in [*missing_page_hashes, *invalid_page_hashes]:
                pipe.srem(self._key("page-keys"), digest)
                pipe.delete(self._key("page", digest))

            for projection in projections:
                canonical_url = canonicalize_url(projection.canonical_url)
                url_key = self._key("url", self._url_hash(canonical_url))
                expected_payload = projection.model_dump_json()
                current_payload = await client.get(url_key)
                if current_payload != expected_payload:
                    pipe.set(url_key, expected_payload)
                    repaired_url_mappings += 1

                if projection.company_slug:
                    expected_companies.setdefault(projection.company_slug, set()).add(canonical_url)

                if projection.interview_id:
                    id_hash = hashlib.sha256(projection.interview_id.encode("utf-8")).hexdigest()
                    expected_ids[id_hash] = canonical_url
                    current_url = await client.get(self._interview_id_key(projection.interview_id))
                    if current_url != canonical_url:
                        pipe.set(self._interview_id_key(projection.interview_id), canonical_url)

                registry_key = self._key("registry", self._url_hash(canonical_url))
                current_registry_raw = await client.get(registry_key)
                try:
                    current_registry = (
                        SourceRegistryEntry.model_validate_json(current_registry_raw)
                        if current_registry_raw else None
                    )
                except Exception:
                    current_registry = None
                expected_registry = SourceRegistryEntry(
                    source_id=projection.source_id,
                    canonical_url=canonical_url,
                    first_seen_at=(
                        current_registry.first_seen_at
                        if current_registry else projection.last_seen_at
                    ),
                    last_seen_at=projection.last_seen_at,
                    last_checked_at=projection.last_checked_at,
                    last_changed_at=projection.last_changed_at,
                    content_hash=projection.content_hash,
                    etag=current_registry.etag if current_registry else None,
                    last_modified=current_registry.last_modified if current_registry else None,
                    extraction_status=(
                        "recovered"
                        if projection.extraction_method != "deterministic_parser"
                        else "parsed"
                    ),
                    parser_version=projection.parser_version,
                )
                expected_registries[canonical_url] = expected_registry
                if current_registry != expected_registry:
                    pipe.set(registry_key, expected_registry.model_dump_json())
                    repaired_registry_entries += 1

            # Repair company membership in both directions. company-keys lets
            # this repair remove stale memberships left by interrupted writes.
            actual_company_keys = {
                str(value) for value in await client.smembers(self._key("company-keys"))
            }
            company_slugs = actual_company_keys | set(expected_companies)
            repaired_company_memberships_added = 0
            repaired_company_memberships_removed = 0
            for slug in sorted(company_slugs):
                membership_key = self._key("company", slug)
                actual = {str(value) for value in await client.smembers(membership_key)}
                desired = expected_companies.get(slug, set())
                stale = actual - desired
                missing = desired - actual
                if stale:
                    pipe.srem(membership_key, *sorted(stale))
                    repaired_company_memberships_removed += len(stale)
                if missing:
                    pipe.sadd(membership_key, *sorted(missing))
                    repaired_company_memberships_added += len(missing)
                if desired:
                    pipe.sadd(self._key("company-keys"), slug)
                else:
                    pipe.delete(membership_key)
                    pipe.srem(self._key("company-keys"), slug)

            actual_id_hashes = {
                str(value) for value in await client.smembers(self._key("interview-id-keys"))
            }
            repaired_interview_ids_added = 0
            repaired_interview_ids_removed = 0
            for id_hash in sorted(actual_id_hashes - set(expected_ids)):
                pipe.delete(self._key("interview-id", id_hash))
                pipe.srem(self._key("interview-id-keys"), id_hash)
                repaired_interview_ids_removed += 1
            for id_hash, canonical_url in expected_ids.items():
                actual_url = await client.get(self._key("interview-id", id_hash))
                if actual_url != canonical_url:
                    pipe.set(self._key("interview-id", id_hash), canonical_url)
                    repaired_interview_ids_added += 1
                pipe.sadd(self._key("interview-id-keys"), id_hash)

            await pipe.execute()

        self._memory = {item.canonical_url: item for item in projections}
        self._company_members = expected_companies
        self._registry = expected_registries
        self._interview_id_urls = {
            item.interview_id: item.canonical_url
            for item in projections if item.interview_id
        }

        changed = bool(
            missing_page_hashes
            or invalid_page_hashes
            or repaired_url_mappings
            or repaired_registry_entries
            or repaired_company_memberships_added
            or repaired_company_memberships_removed
            or repaired_interview_ids_added
            or repaired_interview_ids_removed
        )
        if changed:
            try:
                await client.incr(self._key("query-generation"))
            except Exception as exc:
                logger.warning("Could not bump query generation after reconciliation: {}", exc)

        synchronized = await self.wait_for_search_indexing()
        return {
            "backend": "redis",
            "reconciled": True,
            "projections_scanned": len(projections),
            "missing_page_documents_removed": len(missing_page_hashes),
            "invalid_page_documents_removed": len(invalid_page_hashes),
            "url_mappings_repaired": repaired_url_mappings,
            "registry_entries_repaired": repaired_registry_entries,
            "company_memberships_added": repaired_company_memberships_added,
            "company_memberships_removed": repaired_company_memberships_removed,
            "interview_id_mappings_added_or_repaired": repaired_interview_ids_added,
            "interview_id_mappings_removed": repaired_interview_ids_removed,
            "search_index_synchronized": synchronized,
            "changed": changed,
        }

    async def index_interviews(
        self,
        interviews: list[Interview],
        *,
        source_id: str,
        extraction_method: str = "deterministic_parser",
        parser_version: str = "pict-extractor-v1",
    ) -> dict[str, int]:
        counts = {"created": 0, "updated": 0, "unchanged": 0}
        for interview in interviews:
            projection = projection_from_interview(
                interview,
                source_id=source_id,
                extraction_method=extraction_method,
                parser_version=parser_version,
            )
            result = await self.upsert(projection)
            counts[result.status] += 1
        return counts


source_index = SourceIndex()
