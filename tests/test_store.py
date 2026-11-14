from pict_mcp.models import Interview
from pict_mcp.store import Store, canonicalize_url, make_match


def sample(question="Explain deadlock and prevention."):
    return Interview(
        id="pict-test-1", source_url="https://www.pict.live/single/acme/?utm_source=test#rounds",
        company="Acme Technologies", role="SDE Intern", batch="2027",
        technologies=["Python", "SQL"], questions=[question],
    )


def test_canonicalization_fts_and_full_record(tmp_path):
    assert canonicalize_url("https://www.pict.live/single/a/?q=1#x") == "https://www.pict.live/single/a"
    with Store(tmp_path / "test.sqlite") as store:
        assert store.upsert_experience(sample())["status"] == "created"
        assert store.search("deadlock", company="Acme", role_family="sde", batch="2027")[0]["company"] == "Acme Technologies"
        assert store.get_experience(url="https://www.pict.live/single/acme")["company"] == "Acme Technologies"
        assert store.get_experience(experience_id="pict-test-1")["company"] == "Acme Technologies"


def test_content_hash_distinguishes_unchanged_and_updated(tmp_path):
    with Store(tmp_path / "test.sqlite") as store:
        store.upsert_experience(sample())
        assert store.upsert_experience(sample())["status"] == "unchanged"
        assert store.upsert_experience(sample("Explain a wait-for graph."))["status"] == "updated"


def test_make_match_sanitizes_fts_syntax():
    assert make_match('" OR - : foo/bar') == '"or" AND "foo" AND "bar"'



def test_crawl_selection_can_use_shared_seen_state(tmp_path):
    from datetime import datetime, timezone
    from pict_mcp.seen import PageState

    class SharedSeen:
        def get(self, url):
            return PageState(
                url=url, status="parsed",
                last_checked_at=datetime.now(timezone.utc).isoformat(),
            )

    with Store(tmp_path / "test.sqlite") as store:
        urls = {"https://www.pict.live/single/already-seen"}
        assert store.urls_to_crawl(urls, limit=10, seen_store=SharedSeen()) == []
