from pict_mcp.agent.graph import grade_state, rewrite_query


def test_grading_and_retry_bounds():
    assert grade_state({"hits": [{"id": "1"}, {"id": "2"}, {"id": "3"}], "attempts": 1}) == "enough"
    assert grade_state({"hits": [{"id": "1"}], "attempts": 1}) == "retry"
    assert grade_state({"hits": [], "attempts": 1, "crawled": False}) == "crawl"
    assert grade_state({"hits": [], "attempts": 3, "crawled": True}) == "give_up"


def test_query_rewrite_sequence_is_bounded():
    assert rewrite_query("backend", "system design", 1) == "backend"
    assert rewrite_query("backend", "system design", 2) == "system design"
    assert rewrite_query("backend", "system design", 3) == ""


import pytest

from pict_mcp.agent.graph import build_prep_graph
from pict_mcp.models import Interview
from pict_mcp.store import Store


@pytest.mark.asyncio
async def test_agent_synthesizes_a_grounded_brief_when_evidence_is_available(tmp_path, monkeypatch):
    import pict_mcp.agent.graph as graph_module

    monkeypatch.setattr(graph_module.settings, "llm_provider", None)
    monkeypatch.setattr(graph_module.settings, "llm_model", None)
    with Store(tmp_path / "agent.sqlite") as store:
        interview = Interview(
            id="acme-1", source_url="https://www.pict.live/single/acme",
            company="Acme", role="Backend Developer",
            questions=["Explain database indexing."], technologies=["Python", "SQL"],
        )
        store.upsert_experience(interview)
        graph = build_prep_graph(store).compile()
        result = await graph.ainvoke({"company": "Acme", "role": "Backend"})
        assert result["brief"]["sources"] == ["https://www.pict.live/single/acme"]
        assert "database indexing" in result["brief"]["frequent_questions"][0].casefold()
