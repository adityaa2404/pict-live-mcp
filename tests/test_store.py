from pict_mcp.models import Interview, RoundDetail
from pict_mcp.store import Store, make_match, should_crawl


def sample_interview(url="https://www.pict.live/single/zensar-1"):
    return Interview(
        id="pict-1", source_url=url, company="Zensar Technologies",
        role="Backend Developer", batch="2026", branch="ENTC",
        technologies=["Python", "SQL"],
        questions=["Explain GROUP BY and indexes."],
        rounds=[RoundDetail(round_number=1, round_name="Technical Round", description="Discussed APIs and SQL joins.")],
        tips=["Revise DBMS fundamentals."],
    )


def test_store_upsert_is_idempotent_and_fts_searches_question_text(tmp_path):
    store = Store(str(tmp_path / "pict.sqlite"))
    interview = sample_interview()
    assert store.upsert_experience(interview) is True
    assert store.upsert_experience(interview) is False
    assert store.search("GROUP BY", company="Zensar")[0]["company"] == "Zensar Technologies"
    assert store.search("indexes")[0]["id"] == "pict-1"
    assert store.get_experience(experience_id="pict-1")["source_url"] == interview.source_url
    store.close()


def test_fts_query_sanitizes_user_punctuation():
    match = make_match('SQL "GROUP BY": - indexes?')
    assert '"sql"' in match and '"group"' in match and '"indexes"' in match


def test_seen_state_retry_and_revisit_rules():
    assert should_crawl(None)
    assert should_crawl({"status": "discovered"})
    assert should_crawl({"status": "failed", "fail_count": 2})
    assert not should_crawl({"status": "failed", "fail_count": 3})
    assert should_crawl({"status": "parsed", "last_checked_at": "2000-01-01T00:00:00+00:00"})
    assert should_crawl({"status": "parsed", "last_checked_at": "2099-01-01T00:00:00+00:00"}, requested_company=True)
