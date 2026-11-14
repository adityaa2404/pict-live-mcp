import pytest

from pict_mcp.agent.graph import build_prep_graph
from pict_mcp.models import Interview, RoundDetail
from pict_mcp.store import Store


def seed(store):
    store.upsert_experience(Interview(
        id="pict-z1",
        source_url="https://www.pict.live/single/zensar-backend",
        company="Zensar Technologies",
        role="Backend Developer",
        batch="2026",
        rounds=[RoundDetail(
            round_number=1,
            round_name="Technical Round",
            description="Discussed REST APIs, databases and backend architecture.",
        )],
        technologies=["Python", "FastAPI", "SQL"],
        questions=["How does a REST API handle authentication?"],
        tips=["Revise DBMS and API fundamentals."],
    ))


@pytest.mark.asyncio
async def test_agent_retrieves_evidence_and_synthesizes_sources(tmp_path):
    store = Store(str(tmp_path / "pict.sqlite"))
    seed(store)
    graph = build_prep_graph(store)
    result = await graph.ainvoke({
        "company": "Zensar",
        "role": "backend",
        "allow_crawl": False,
    })
    assert result["verdict"] == "enough"
    assert result["attempts"] <= 3
    assert result["brief"]["sources"] == ["https://www.pict.live/single/zensar-backend"]
    assert result["brief"]["frequent_questions"]
    store.close()


@pytest.mark.asyncio
async def test_agent_runs_at_most_one_bounded_company_crawl(tmp_path):
    store = Store(str(tmp_path / "pict.sqlite"))
    calls = []

    async def bounded_crawl(company):
        calls.append(company)
        return {"records_extracted": 0}

    graph = build_prep_graph(store, crawl_company=bounded_crawl)
    result = await graph.ainvoke({"company": "UnknownCo"})
    assert calls == ["UnknownCo"]
    assert result["crawled"] is True
    assert result["brief"]["sources"] == []
    assert result["verdict"] == "give_up"
    store.close()
