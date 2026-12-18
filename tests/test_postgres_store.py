from __future__ import annotations

import os
import uuid

import pytest

from pict_mcp.models import Interview
from pict_mcp.seen import PostgresSeenStore
from pict_mcp.store_postgres import PostgresStore


DATABASE_URL = os.getenv("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not DATABASE_URL,
    reason="TEST_DATABASE_URL is only configured by the Postgres integration CI job.",
)


def test_postgres_store_ingestion_search_and_seen_state():
    suffix = uuid.uuid4().hex[:12]
    company = f"Acme Integration {suffix}"
    experience_id = f"pict-ci-{suffix}"
    source_url = f"https://www.pict.live/single/{experience_id}"

    interview = Interview(
        id=experience_id,
        source_url=source_url,
        company=company,
        role="Software Developer",
        batch="2027",
        technologies=["PostgreSQL", "Python"],
        questions=["Explain database deadlocks."],
    )

    with PostgresStore(DATABASE_URL) as store:
        try:
            store.mark_rejected(source_url, "Test parser rejection")
            rejected = store.get_page(source_url)
            assert rejected["status"] == "rejected"
            assert rejected["last_error"] == "Test parser rejection"

            created = store.upsert_experience(interview)
            assert created["status"] == "created"
            recovered = store.get_page(source_url)
            assert recovered["status"] == "parsed"
            assert recovered["fail_count"] == 0
            assert recovered["last_error"] is None

            unchanged = store.upsert_experience(interview)
            assert unchanged["status"] == "unchanged"

            updated = store.upsert_experience(
                interview.model_copy(update={"questions": ["Explain database indexing."]})
            )
            assert updated["status"] == "updated"

            hits = store.search(
                query="indexing",
                company=company,
                role_family="sde",
                batch="2027",
                limit=10,
            )
            assert len(hits) == 1
            assert hits[0]["id"] == experience_id
            assert hits[0]["technologies"] == ["PostgreSQL", "Python"]

            full_record = store.get_experience(experience_id=experience_id)
            assert full_record is not None
            assert full_record["questions"] == ["Explain database indexing."]
            assert store.count_experiences(company) == 1
            assert len(store.experience_records(company, 10)) == 1
            assert any(row["company"] == company for row in store.list_companies())

            # A recently parsed page is not selected for the normal revisit window,
            # but an explicit company crawl can still select it.
            assert store.urls_to_crawl({source_url}, limit=10, revisit_hours=24) == []
            assert store.urls_to_crawl(
                {source_url}, company=company, limit=10, revisit_hours=24
            ) == [source_url]

            seen = PostgresSeenStore(store)
            page = seen.get(source_url)
            assert page is not None and page.status == "parsed"
            seen.put(page)
            assert seen.get(source_url).content_hash == updated["content_hash"]
        finally:
            with store.conn.transaction():
                store.conn.execute(
                    "delete from public.interviews where id = %s", (experience_id,)
                )
                store.conn.execute(
                    "delete from public.pages where url = %s", (source_url,)
                )
