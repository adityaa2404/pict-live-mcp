from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone
from typing import Any

from .models import Interview
from .store_utils import canonicalize_url, classify_role, employment_type, slugify


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _as_datetime(value: datetime | str | None) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        parsed = value
    else:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _serialize_timestamps(row: dict[str, Any], *fields: str) -> dict[str, Any]:
    for field in fields:
        value = row.get(field)
        if isinstance(value, datetime):
            row[field] = value.isoformat()
    return row


class PostgresStore:
    """PostgreSQL implementation of the ingestion Store contract.

    The Python crawler uses a privileged database connection (DATABASE_URL).
    The Deno MCP runtime uses a separate read-only Supabase client.
    """

    def __init__(self, database_url: str):
        if not database_url or not database_url.strip():
            raise ValueError("DATABASE_URL is required for PostgresStore.")
        try:
            import psycopg
            from psycopg.rows import dict_row
        except ImportError as exc:
            raise RuntimeError(
                "PostgreSQL ingestion requires psycopg. Install with: pip install -e '.[postgres]'."
            ) from exc

        self.conn = psycopg.connect(
            database_url,
            autocommit=True,
            prepare_threshold=None,
            row_factory=dict_row,
            connect_timeout=15,
        )

    def __enter__(self) -> "PostgresStore":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    def close(self) -> None:
        self.conn.close()

    def start_crawl_run(self, trigger: str = "manual") -> int:
        safe_trigger = trigger if trigger in {"manual", "schedule", "other"} else "other"
        row = self.conn.execute(
            "insert into public.crawl_runs(trigger) values (%s) returning id",
            (safe_trigger,),
        ).fetchone()
        return int(row["id"])

    def finish_crawl_run(
        self,
        run_id: int,
        result: dict[str, Any] | None = None,
        error: str | None = None,
    ) -> None:
        summary = result or {}
        status = "failed" if error or summary.get("failed") or summary.get("truncated") else "succeeded"
        parsed = summary.get("parsed")
        if parsed is None:
            parsed = summary.get("created", 0) + summary.get("updated", 0) + summary.get("unchanged", 0)
        self.conn.execute(
            """update public.crawl_runs
               set completed_at=%s, status=%s, discovered_count=%s, parsed_count=%s,
                   rejected_count=%s, failed_count=%s, error_summary=%s
               where id=%s""",
            (
                _now(), status,
                int(summary.get("discovered", summary.get("processed", 0))),
                int(parsed), int(summary.get("rejected", 0)), int(summary.get("failed", 0)),
                (error or ("Run incomplete or rows failed validation" if status == "failed" else None)),
                run_id,
            ),
        )

    def mark_discovered(self, url: str) -> None:
        self.conn.execute(
            """
            insert into public.pages (url, status, first_seen_at)
            values (%s, 'discovered', %s)
            on conflict (url) do nothing
            """,
            (canonicalize_url(url), _now()),
        )

    def mark_failed(self, url: str, error: str) -> None:
        clean = canonicalize_url(url)
        self.mark_discovered(clean)
        self.conn.execute(
            """
            update public.pages
               set status = 'failed',
                   fail_count = fail_count + 1,
                   last_error = %s,
                   last_checked_at = %s
             where url = %s
            """,
            ((error or "Unknown fetch error")[:1000], _now(), clean),
        )

    def mark_rejected(self, url: str, reason: str | None = None) -> None:
        clean = canonicalize_url(url)
        self.mark_discovered(clean)
        self.conn.execute(
            """
            update public.pages
               set status = 'rejected',
                   fail_count = fail_count + 1,
                   last_error = %s,
                   last_checked_at = %s
             where url = %s
            """,
            (reason[:1000] if reason else None, _now(), clean),
        )

    def get_page(self, url: str) -> dict[str, Any] | None:
        row = self.conn.execute(
            "select * from public.pages where url = %s",
            (canonicalize_url(url),),
        ).fetchone()
        return _serialize_timestamps(dict(row), "first_seen_at", "last_checked_at", "last_changed_at") if row else None

    def all_page_urls(self) -> list[str]:
        rows = self.conn.execute("select url from public.pages order by url").fetchall()
        return [row["url"] for row in rows]

    def put_page_state(self, state: Any) -> None:
        self.conn.execute(
            """
            insert into public.pages (
                url, status, content_hash, fail_count, last_error,
                first_seen_at, last_checked_at, last_changed_at
            ) values (%s, %s, %s, %s, %s, coalesce(%s, now()), %s, %s)
            on conflict (url) do update set
                status = excluded.status,
                content_hash = excluded.content_hash,
                fail_count = excluded.fail_count,
                last_error = excluded.last_error,
                last_checked_at = excluded.last_checked_at,
                last_changed_at = excluded.last_changed_at
            """,
            (
                canonicalize_url(state.url),
                state.status,
                state.content_hash,
                state.fail_count,
                state.last_error,
                _as_datetime(state.first_seen_at),
                _as_datetime(state.last_checked_at),
                _as_datetime(state.last_changed_at),
            ),
        )

    def upsert_experience(self, interview: Interview) -> dict[str, Any]:
        data = interview.model_dump(mode="json")
        url = canonicalize_url(interview.source_url)
        data["source_url"] = url
        data_json = json.dumps(data, ensure_ascii=False, sort_keys=True)
        digest = hashlib.sha256(data_json.encode("utf-8")).hexdigest()
        now = _now()

        old = self.conn.execute(
            "select content_hash from public.pages where url = %s",
            (url,),
        ).fetchone()
        status = "created" if old is None or not old["content_hash"] else (
            "unchanged" if old["content_hash"] == digest else "updated"
        )

        with self.conn.transaction():
            self.conn.execute(
                """
                insert into public.pages as existing_pages (
                    url, status, content_hash, first_seen_at,
                    last_checked_at, last_changed_at, fail_count, last_error
                ) values (%s, 'parsed', %s, %s, %s, %s, 0, null)
                on conflict (url) do update set
                    status = 'parsed',
                    content_hash = excluded.content_hash,
                    last_checked_at = excluded.last_checked_at,
                    last_changed_at = case
                        when existing_pages.content_hash = excluded.content_hash
                        then existing_pages.last_changed_at
                        else excluded.last_changed_at
                    end,
                    fail_count = 0,
                    last_error = null
                """,
                (url, digest, now, now, now),
            )
            self.conn.execute(
                """
                insert into public.interviews (
                    id, source_url, company, company_slug, role, role_family,
                    employment_type, batch, branch, interview_date, published_at,
                    data_json, updated_at
                ) values (
                    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s
                )
                on conflict (id) do update set
                    source_url = excluded.source_url,
                    company = excluded.company,
                    company_slug = excluded.company_slug,
                    role = excluded.role,
                    role_family = excluded.role_family,
                    employment_type = excluded.employment_type,
                    batch = excluded.batch,
                    branch = excluded.branch,
                    interview_date = excluded.interview_date,
                    published_at = excluded.published_at,
                    data_json = excluded.data_json,
                    updated_at = excluded.updated_at
                """,
                (
                    interview.id,
                    url,
                    interview.company,
                    slugify(interview.company),
                    interview.role,
                    classify_role(interview.role),
                    employment_type(interview.role),
                    interview.batch,
                    interview.branch,
                    interview.date,
                    interview.published_at,
                    data_json,
                    now,
                ),
            )

        return {"status": status, "id": interview.id, "url": url, "content_hash": digest}

    def urls_to_crawl(
        self,
        urls: set[str],
        company: str | None = None,
        limit: int = 100,
        revisit_hours: int = 24,
        seen_store=None,
    ) -> list[str]:
        now = _now()
        requested_company = slugify(company or "")
        pending: list[tuple[int, str]] = []

        for raw in urls:
            url = canonicalize_url(raw)
            self.mark_discovered(url)
            page = seen_store.get(url) if seen_store is not None else None
            if page is None:
                page = self.get_page(url)

            def value(name: str, default=None):
                if isinstance(page, dict):
                    return page.get(name, default)
                return getattr(page, name, default) if page is not None else default

            status = value("status")
            failures = value("fail_count", 0) or 0
            priority = 99
            if requested_company:
                priority = 0
            elif status == "discovered":
                priority = 1
            elif status in {"failed", "rejected"}:
                checked_at = _as_datetime(value("last_checked_at"))
                retry_hours = min(24 * 7, 2 ** min(int(failures), 7))
                if checked_at is None or checked_at < now - timedelta(hours=retry_hours):
                    priority = 2
            elif status == "parsed":
                try:
                    checked_at = _as_datetime(value("last_checked_at"))
                    if checked_at is None or checked_at < now - timedelta(hours=revisit_hours):
                        priority = 3
                except (TypeError, ValueError):
                    priority = 3

            if priority < 99:
                pending.append((priority, url))

        pending.sort()
        return [url for _, url in pending[:max(0, limit)]]

    def search(
        self,
        query: str = "",
        company: str | None = None,
        role_family: str | None = None,
        batch: str | None = None,
        limit: int = 10,
    ) -> list[dict[str, Any]]:
        company_slug = slugify(company) if company else None
        rows = self.conn.execute(
            """
            select i.id, i.source_url as url, i.company, i.role, i.batch, i.branch,
                   i.interview_date as date, i.data_json,
                   case when %s = '' then 0::real
                        else ts_rank_cd(i.search_vector, websearch_to_tsquery('english', %s))
                   end as rank
              from public.interviews i
             where (%s = '' or i.search_vector @@ websearch_to_tsquery('english', %s))
               and (%s::text is null or i.company_slug = %s::text
                    or i.company_slug like %s::text || '%%'
                    or i.company OPERATOR(extensions.%%) %s::text)
               and (%s::text is null or i.role_family = lower(%s::text))
               and (%s::text is null or i.batch = %s::text)
             order by rank desc, i.interview_date desc nulls last, i.company
             limit %s
            """,
            (
                query, query, query, query,
                company_slug, company_slug, company_slug, company,
                role_family, role_family,
                batch, batch,
                max(1, min(int(limit), 50)),
            ),
        ).fetchall()
        result = []
        for row in rows:
            item = dict(row)
            data = item.pop("data_json")
            item["technologies"] = data.get("technologies", [])
            result.append(item)
        return result

    def get_experience(
        self,
        experience_id: str | None = None,
        url: str | None = None,
    ) -> dict[str, Any] | None:
        if experience_id:
            row = self.conn.execute(
                "select data_json from public.interviews where id = %s",
                (experience_id,),
            ).fetchone()
        elif url:
            row = self.conn.execute(
                "select data_json from public.interviews where source_url = %s",
                (canonicalize_url(url),),
            ).fetchone()
        else:
            return None
        return row["data_json"] if row else None

    def list_companies(self, min_count: int = 1) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            """
            select company, company_slug, count(*)::bigint as experience_count
              from public.interviews
             group by company, company_slug
            having count(*) >= %s
             order by company
            """,
            (max(1, min_count),),
        ).fetchall()
        return [dict(row) for row in rows]

    def experience_records(self, company: str, limit: int = 20) -> list[dict[str, Any]]:
        slug = slugify(company)
        rows = self.conn.execute(
            """
            select data_json
              from public.interviews
             where company_slug = %s
                or company_slug like %s
                or company OPERATOR(extensions.%%) %s
             order by
                case when company_slug = %s then 0
                     when company_slug like %s then 1 else 2 end,
                interview_date desc nulls last
             limit %s
            """,
            (slug, slug + "%", company, slug, slug + "%", max(1, min(limit, 50))),
        ).fetchall()
        return [row["data_json"] for row in rows]

    def count_experiences(self, company: str) -> int:
        row = self.conn.execute(
            """
            select count(*)::bigint as total
              from public.interviews
             where company_slug = %s
                or company_slug like %s
                or company OPERATOR(extensions.%%) %s
            """,
            (slugify(company), slugify(company) + "%", company),
        ).fetchone()
        return int(row["total"] if row else 0)

    def company_names(self, limit: int = 5) -> list[str]:
        rows = self.conn.execute(
            "select distinct company from public.interviews order by company limit %s",
            (max(1, limit),),
        ).fetchall()
        return [row["company"] for row in rows]

    def page_counts(self) -> dict[str, int]:
        rows = self.conn.execute(
            "select status, count(*)::integer as n from public.pages group by status"
        ).fetchall()
        return {row["status"]: row["n"] for row in rows}

    def data_status(self) -> dict[str, Any]:
        count = self.conn.execute(
            "select count(*)::bigint as n from public.interviews"
        ).fetchone()["n"]
        last = self.conn.execute(
            "select max(completed_at) as latest from public.crawl_runs where status = 'succeeded'"
        ).fetchone()["latest"]
        run = self.conn.execute(
            "select trigger, started_at, completed_at, status, discovered_count, parsed_count, rejected_count, failed_count from public.crawl_runs order by id desc limit 1"
        ).fetchone()
        return {
            "experience_count": int(count),
            "pages_by_status": self.page_counts(),
            "last_crawl_at": last.isoformat() if last else None,
            "last_run": _serialize_timestamps(dict(run), "started_at", "completed_at") if run else None,
        }
