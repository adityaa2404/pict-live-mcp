from pict_mcp.analytics import company_overview, compare_companies
from pict_mcp.models import Interview, RoundDetail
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


def test_company_overview_reports_total_and_recent_sample_scope(tmp_path):
    with Store(tmp_path / "sample.sqlite") as store:
        for index in range(55):
            store.upsert_experience(Interview(
                id=f"acme-{index}",
                source_url=f"https://www.pict.live/single/acme-{index}",
                company="Acme",
                date=f"2026-{(index % 12) + 1:02d}-{(index % 27) + 1:02d}",
                technologies=["Python"],
                rounds=[RoundDetail(
                    round_number=1, round_name="Architecture", description="",
                    questions=[f"Design service {index}"]
                )],
            ))
        overview = company_overview(store, "Acme")

    assert overview["experience_count"] == 55
    assert overview["records_analyzed"] == 50
    assert overview["company_records_analyzed"] == 50
    assert overview["sample_limit"] == 50
    assert overview["is_sampled"] is True
    assert overview["technology_frequency"] == [{"name": "Python", "experience_count": 50}]
    assert len(overview["questions"]) == 30


def test_company_overview_topic_filter_includes_round_names(tmp_path):
    with Store(tmp_path / "topic.sqlite") as store:
        store.upsert_experience(Interview(
            id="a", source_url="https://www.pict.live/single/a", company="Acme",
            rounds=[RoundDetail(round_number=1, round_name="Managerial Round")],
        ))
        store.upsert_experience(Interview(
            id="b", source_url="https://www.pict.live/single/b", company="Acme",
            rounds=[RoundDetail(round_number=1, round_name="Technical Round")],
        ))
        overview = company_overview(store, "Acme", topic="managerial")

    assert overview["experience_count"] == 2
    assert overview["records_analyzed"] == 1
    assert overview["topic_filter"] == "managerial"
