import json, os, subprocess, sys
from pathlib import Path

import pytest
from pict_mcp.models import Interview, RoundDetail
from pict_mcp.prep import build_prep_pack
from pict_mcp.store import Store


def seed(store, ident, questions=None):
    store.upsert_experience(Interview(
        id=ident, source_url=f"https://www.pict.live/single/{ident}", company="Acme",
        role="Backend Engineer", batch="2027",
        rounds=[RoundDetail(
            round_number=1, round_name="Technical Round",
            description="Technical discussion.", questions=["Explain indexing."]
        )],
        questions=questions or ["Explain indexing."], technologies=["Python"], tips=["Revise SQL."]))


def test_found_pack_deduplicates_and_preserves_interview_context(tmp_path):
    with Store(tmp_path / "p.sqlite") as store:
        seed(store, "a", ["Explain indexing.", "What is a cache?"])
        seed(store, "b", ["EXPLAIN INDEXING.", "What is a cache?"])
        seed(store, "c", ["Explain indexing.", "What is a deadlock?"])
        pack = build_prep_pack(store, "Acme")

    assert pack["status"] == "ok" and pack["experience_count"] == 3
    assert len(pack["rounds"]) == 1 and len(pack["sources"]) == 3
    assert sum(q["text"].casefold() == "explain indexing." for q in pack["questions"]) == 1
    assert len(pack["questions"][0]["source_urls"]) == 3
    assert all(q["source_url"] in pack["sources"] for q in pack["questions"])
    assert len(pack["evidence"]) == 3
    first = next(item for item in pack["evidence"] if item["experience_id"] == "a")
    assert first["rounds"][0]["name"] == "Technical Round"
    assert "Explain indexing." in first["rounds"][0]["questions"]
    assert first["source_url"] == "https://www.pict.live/single/a"
    assert pack["technology_frequency"] == [{"name": "Python", "experience_count": 3}]


def test_keyword_misses_fall_back_to_company_and_unknown_is_reported(tmp_path):
    with Store(tmp_path / "p.sqlite") as store:
        seed(store, "a")
        pack = build_prep_pack(store, "Acme", "Cloud Architect", "AWS")
        missing = build_prep_pack(store, "Unknown")

    assert [query["query"] for query in pack["queries_tried"]] == [
        "Cloud Architect AWS", "Cloud Architect", "AWS", ""
    ]
    assert pack["queries_tried"][-1]["hit_count"] == 1
    assert missing["status"] == "not_found"
    assert missing["experience_count"] == 0
    assert "No candidate-reported interview experiences" in missing["message"]
    assert "closest_companies" not in missing
    assert "queries_tried" not in missing
    assert "next_step" not in missing
    assert "crawl" not in missing["message"].casefold()


def test_experiences_and_questions_are_capped(tmp_path):
    with Store(tmp_path / "p.sqlite") as store:
        for index in range(10):
            seed(store, f"e{index}", [f"Question {index}-{number}?" for number in range(6)])
        pack = build_prep_pack(store, "Acme", max_experiences=99)

    assert pack["experience_count"] == 8
    assert len(pack["evidence"]) == 8
    assert len(pack["questions"]) == 40


def test_import_does_not_load_agent_or_crawler_packages():
    env = dict(os.environ, PYTHONPATH=str(Path(__file__).resolve().parents[1] / "src"))
    code = (
        "import sys; import pict_mcp.prep; "
        "bad=('crawl4ai','langgraph','langchain'); "
        "assert not any(x == p or x.startswith(p+'.') for x in sys.modules for p in bad)"
    )
    subprocess.run([sys.executable, "-c", code], env=env, check=True, capture_output=True, text=True)


@pytest.mark.asyncio
async def test_fastmcp_tool_returns_evidence_pack(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from fastmcp import Client
    import pict_mcp.server as server

    db = tmp_path / "mcp.sqlite"
    with Store(db) as store:
        seed(store, "tool-exp")
    monkeypatch.setattr(server, "settings", SimpleNamespace(db_path=str(db)))

    async with Client(server.mcp) as client:
        result = await client.call_tool("prepare_for_company", {"company": "Acme"})

    payload = json.loads(result.content[0].text)
    assert not result.is_error
    assert payload["status"] == "ok"
    assert payload["sources"] == ["https://www.pict.live/single/tool-exp"]
    assert payload["evidence"][0]["experience_id"] == "tool-exp"


@pytest.mark.asyncio
async def test_tool_schemas_expose_constraints_and_enum_values():
    from fastmcp import Client
    import pict_mcp.server as server

    async with Client(server.mcp) as client:
        listed = await client.list_tools()

    schemas = {tool.name: tool.inputSchema for tool in listed}
    prep_properties = schemas["prepare_for_company"]["properties"]
    assert prep_properties["company"]["minLength"] == 1
    assert prep_properties["max_experiences"]["minimum"] == 1
    assert prep_properties["max_experiences"]["maximum"] == 8

    search_properties = schemas["search_experiences"]["properties"]
    assert search_properties["limit"]["minimum"] == 1
    assert search_properties["limit"]["maximum"] == 50

    include_schema = schemas["get_experience"]["properties"]["include"]
    assert all(section in json.dumps(include_schema) for section in ("rounds", "questions", "tips", "comments"))
