import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from pict_mcp.models import Interview, RoundDetail
from pict_mcp.prep import build_prep_pack
from pict_mcp.store import Store


def seed(store, ident, questions=None):
    store.upsert_experience(Interview(
        id=ident, source_url=f"https://www.pict.live/single/{ident}", company="Acme",
        role="Backend Engineer", batch="2027",
        rounds=[RoundDetail(round_number=1, round_name="Technical Round",
                            description="Technical discussion.", questions=["Explain indexing."])],
        questions=questions or ["Explain indexing."], technologies=["Python"], tips=["Revise SQL."]))


def test_found_pack_deduplicates_and_has_sources(tmp_path):
    with Store(tmp_path / "p.sqlite") as s:
        seed(s, "a", ["Explain indexing.", "What is a cache?"])
        seed(s, "b", ["EXPLAIN INDEXING.", "What is a cache?"])
        seed(s, "c", ["Explain indexing.", "What is a deadlock?"])
        pack = build_prep_pack(s, "Acme")
    assert pack["status"] == "ok" and pack["experience_count"] == 3
    assert len(pack["rounds"]) == 1 and len(pack["sources"]) == 3
    assert sum(q["text"].casefold() == "explain indexing." for q in pack["questions"]) == 1
    assert all(q["source_url"] in pack["sources"] for q in pack["questions"])


def test_keyword_misses_fall_back_to_company_and_unknown_is_reported(tmp_path):
    with Store(tmp_path / "p.sqlite") as s:
        seed(s, "a")
        pack = build_prep_pack(s, "Acme", "Cloud Architect", "AWS")
        missing = build_prep_pack(s, "Unknown")
    assert [q["query"] for q in pack["queries_tried"]] == ["Cloud Architect AWS", "Cloud Architect", "AWS", ""]
    assert pack["queries_tried"][-1]["hit_count"] == 1
    assert missing["status"] == "not_found" and missing["closest_companies"] == ["Acme"]


def test_experiences_and_questions_are_capped(tmp_path):
    with Store(tmp_path / "p.sqlite") as s:
        for i in range(10): seed(s, f"e{i}", [f"Question {i}-{j}?" for j in range(6)])
        pack = build_prep_pack(s, "Acme", max_experiences=99)
    assert pack["experience_count"] == 8 and len(pack["questions"]) == 40


def test_import_does_not_load_agent_or_crawler_packages():
    env = dict(os.environ, PYTHONPATH=str(Path(__file__).resolve().parents[1] / "src"))
    code = "import sys; import pict_mcp.prep; bad=('crawl4ai','langgraph','langchain'); assert not any(x == p or x.startswith(p+'.') for x in sys.modules for p in bad)"
    subprocess.run([sys.executable, "-c", code], env=env, check=True, capture_output=True, text=True)


@pytest.mark.asyncio
async def test_fastmcp_tool_returns_evidence_pack(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from fastmcp import Client
    import pict_mcp.server as server
    db = tmp_path / "mcp.sqlite"
    with Store(db) as s: seed(s, "tool-exp")
    monkeypatch.setattr(server, "settings", SimpleNamespace(db_path=str(db)))
    async with Client(server.mcp) as client:
        result = await client.call_tool("prepare_for_company", {"company": "Acme"})
    payload = json.loads(result.content[0].text)
    assert not result.is_error and payload["status"] == "ok"
    assert payload["sources"] == ["https://www.pict.live/single/tool-exp"]
