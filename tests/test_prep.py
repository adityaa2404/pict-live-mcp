import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from pict_mcp.models import Interview, RoundDetail
from pict_mcp.prep import build_prep_pack
from pict_mcp.store import Store


def seed(store, ident, company="Acme", questions=None, technologies=None):
    store.upsert_experience(Interview(
        id=ident, source_url=f"https://www.pict.live/single/{ident}",
        company=company, role="Backend Engineer", batch="2027",
        rounds=[RoundDetail(round_number=1, round_name="Technical Round",
                            description="Technical discussion.", questions=["Explain indexing."])],
        questions=questions or ["Explain indexing."],
        technologies=technologies or ["Python"], tips=["Revise SQL."],
    ))


def test_pack_deduplicates_and_keeps_sources(tmp_path):
    with Store(tmp_path / "prep.sqlite") as store:
        seed(store, "a", questions=["Explain indexing.", "What is a cache?"])
        seed(store, "b", questions=["EXPLAIN INDEXING.", "What is a cache?"],
             technologies=["Python", "SQL"])
        seed(store, "c", questions=["Explain indexing.", "What is a deadlock?"])
        pack = build_prep_pack(store, "Acme")
    assert pack["status"] == "ok" and pack["experience_count"] == 3
    assert len(pack["rounds"]) == 1 and len(pack["sources"]) == 3
    assert [q["text"] for q in pack["questions"]].count("Explain indexing.") == 1
    assert pack["technologies"][:2] == ["Python", "SQL"]
    assert all(q["source_url"] in pack["sources"] for q in pack["questions"])
    assert "Do not invent questions" in pack["model_instructions"]


def test_company_only_fallback_and_unknown_company(tmp_path):
    with Store(tmp_path / "prep.sqlite") as store:
        seed(store, "a")
        pack = build_prep_pack(store, "Acme", role="Cloud Architect", focus="AWS")
        missing = build_prep_pack(store, "Unknown")
    assert pack["status"] == "ok"
    assert [item["query"] for item in pack["queries_tried"]] == [
        "Cloud Architect AWS", "Cloud Architect", "AWS", "",
    ]
    assert pack["queries_tried"][-1]["hit_count"] == 1
    assert missing["status"] == "not_found"
    assert missing["closest_companies"] == ["Acme"]
    assert 'crawl-company "Unknown"' in missing["next_step"]


def test_experience_and_question_limits(tmp_path):
    with Store(tmp_path / "prep.sqlite") as store:
        for i in range(10):
            seed(store, f"exp-{i}", questions=[f"Question {i}-{j}?" for j in range(6)])
        pack = build_prep_pack(store, "Acme", max_experiences=99)
    assert pack["experience_count"] == 8
    assert len(pack["questions"]) == 40


def test_prep_import_does_not_load_agent_or_crawler_packages():
    env = dict(os.environ, PYTHONPATH=str(Path(__file__).resolve().parents[1] / "src"))
    code = (
        "import sys; import pict_mcp.prep; "
        "bad=('crawl4ai','langgraph','langchain'); "
        "assert not any(x == p or x.startswith(p + '.') for x in sys.modules for p in bad)"
    )
    subprocess.run([sys.executable, "-c", code], env=env, check=True, capture_output=True, text=True)


@pytest.mark.asyncio
async def test_mcp_tool_returns_the_evidence_pack(tmp_path, monkeypatch):
    from fastmcp import Client
    from types import SimpleNamespace
    import pict_mcp.server as server

    db = tmp_path / "mcp.sqlite"
    with Store(db) as store:
        seed(store, "tool-exp")
    monkeypatch.setattr(server, "settings", SimpleNamespace(db_path=str(db)))
    async with Client(server.mcp) as client:
        result = await client.call_tool("prepare_for_company", {"company": "Acme"})
    assert not result.is_error
    payload = json.loads(result.content[0].text)
    assert payload["status"] == "ok"
    assert payload["experience_count"] == 1
    assert payload["sources"] == ["https://www.pict.live/single/tool-exp"]
