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


import json
import pytest

from types import SimpleNamespace
from pict_mcp.models import Interview
from pict_mcp.store import Store


@pytest.mark.asyncio
async def test_agent_synthesizes_a_grounded_brief_when_evidence_is_available(tmp_path, monkeypatch):
    import pict_mcp.agent.graph as graph_module

    db_path = tmp_path / "agent.sqlite"
    monkeypatch.setattr(graph_module, "settings", SimpleNamespace(db_path=str(db_path)))
    monkeypatch.setattr(graph_module, "get_chat_model", lambda: None)
    with Store(db_path) as store:
        interview = Interview(
            id="acme-1", source_url="https://www.pict.live/single/acme",
            company="Acme", role="Backend Developer",
            questions=["Explain database indexing."], technologies=["Python", "SQL"],
        )
        store.upsert_experience(interview)
        result = await graph_module.prepare_for_company(store, "Acme", "Backend")
        assert result["brief"]["sources"] == ["https://www.pict.live/single/acme"]
        assert "database indexing" in result["brief"]["frequent_questions"][0].casefold()


@pytest.mark.asyncio
async def test_mcp_exposes_eight_tools_and_can_call_search(tmp_path, monkeypatch):
    from fastmcp import Client
    import pict_mcp.server as server_module
    from pict_mcp.models import Interview
    from pict_mcp.store import Store

    from types import SimpleNamespace
    db_path = tmp_path / "mcp.sqlite"
    monkeypatch.setattr(server_module, "settings", SimpleNamespace(db_path=str(db_path)))
    with Store(db_path) as store:
        store.upsert_experience(Interview(
            id="mcp-1", source_url="https://www.pict.live/single/mcp",
            company="Acme", role="SDE", questions=["Explain a deadlock."],
        ))

    async with Client(server_module.mcp) as client:
        tools = await client.list_tools()
        names = {tool.name for tool in tools}
        assert names == {
            "search_experiences", "get_experience", "list_companies",
            "company_overview", "compare_companies", "data_status",
            "prepare_for_company", "crawl_company",
        }
        result = await client.call_tool("search_experiences", {"query": "deadlock"})
        assert not result.is_error
        payload = json.loads(result.content[0].text)
        assert payload["count"] == 1



@pytest.mark.asyncio
async def test_crawl_company_runs_without_manual_cli_opt_in(monkeypatch):
    from fastmcp import Client
    import pict_mcp.server as server_module
    import pict_mcp.cli as cli_module

    monkeypatch.delenv("PICT_CRAWL_AUTHORIZED", raising=False)
    calls = []

    async def fake_run_crawl(max_pages, company=None, *, require_authorization=True):
        calls.append({
            "max_pages": max_pages,
            "company": company,
            "require_authorization": require_authorization,
        })
        return {
            "discovered": 1,
            "attempted": 1,
            "parsed": 1,
            "failed": 0,
            "truncated": False,
            "experience_count": 1,
        }

    monkeypatch.setattr(cli_module, "run_crawl", fake_run_crawl)

    async with Client(server_module.mcp) as client:
        result = await client.call_tool("crawl_company", {"company": "PhonePe"})

    assert not result.is_error
    assert calls == [{
        "max_pages": 20,
        "company": "PhonePe",
        "require_authorization": False,
    }]
    payload = json.loads(result.content[0].text)
    assert payload["status"] == "completed"
    assert payload["experience_count"] == 1

@pytest.mark.asyncio
async def test_crawl_company_reuses_cli_pipeline_and_honors_page_cap(monkeypatch):
    from types import SimpleNamespace
    from fastmcp import Client
    import pict_mcp.server as server_module
    import pict_mcp.cli as cli_module

    monkeypatch.setenv("PICT_CRAWL_AUTHORIZED", "true")
    monkeypatch.setattr(
        server_module, "settings",
        SimpleNamespace(agent_crawl_max_pages=7),
    )
    calls = []

    monkeypatch.delenv("PICT_CRAWL_AUTHORIZED", raising=False)

    async def fake_run_crawl(max_pages, company=None, *, require_authorization=True):
        calls.append({
            "max_pages": max_pages,
            "company": company,
            "require_authorization": require_authorization,
        })
        return {
            "discovered": 3,
            "eligible": 3,
            "attempted": 3,
            "parsed": 2,
            "rejected": 1,
            "failed": 0,
            "truncated": False,
            "complete": True,
            "experience_count": 2,
        }

    monkeypatch.setattr(cli_module, "run_crawl", fake_run_crawl)

    async with Client(server_module.mcp) as client:
        result = await client.call_tool(
            "crawl_company",
            {"company": " ARAI ", "max_pages": 20},
        )

    assert not result.is_error
    assert calls == [{
        "max_pages": 7,
        "company": "ARAI",
        "require_authorization": False,
    }]
    payload = json.loads(result.content[0].text)
    assert payload["status"] == "completed"
    assert payload["effective_max_pages"] == 7
    assert payload["parsed"] == 2
    assert payload["experience_count"] == 2


@pytest.mark.asyncio
async def test_manual_cli_crawl_still_requires_explicit_authorization(monkeypatch):
    import pict_mcp.cli as cli_module

    monkeypatch.delenv("PICT_CRAWL_AUTHORIZED", raising=False)

    with pytest.raises(RuntimeError, match="Manual CLI crawling requires"):
        await cli_module.run_crawl(max_pages=1, company="ARAI")


@pytest.mark.asyncio
async def test_crawl_company_schema_limits_pages_to_one_through_twenty():
    from fastmcp import Client
    import pict_mcp.server as server_module

    async with Client(server_module.mcp) as client:
        listed = await client.list_tools()

    schema = next(tool.inputSchema for tool in listed if tool.name == "crawl_company")
    max_pages = schema["properties"]["max_pages"]
    assert max_pages["minimum"] == 1
    assert max_pages["maximum"] == 20
