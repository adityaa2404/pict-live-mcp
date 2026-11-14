from pict_mcp.analytics import company_overview, compare_companies
from pict_mcp.models import Interview
from pict_mcp.store import Store


def test_company_analytics_use_only_stored_data(tmp_path):
    with Store(tmp_path / "test.sqlite") as store:
        store.upsert_experience(Interview(
            id="a", source_url="https://www.pict.live/single/a", company="Acme",
            role="SDE", technologies=["Python"], questions=["Explain caching."]
        ))
        store.upsert_experience(Interview(
            id="b", source_url="https://www.pict.live/single/b", company="Beta",
            role="Data Analyst", technologies=["Python", "SQL"]
        ))
        assert company_overview(store, "Acme")["experience_count"] == 1
        assert compare_companies(store, "Acme", "Beta")["common_technologies"] == ["Python"]
