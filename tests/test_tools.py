from unittest.mock import AsyncMock

import pytest
from fastmcp import FastMCP

from app.browser.navigation import NavigationEngine
from app.cache.manager import CacheManager
from app.models.schemas import Interview
from app.parser.extractor import ExtractorEngine
from app.services.compare import AnalyticsService
from app.services.search import SearchEngine
from app.services.summarizer import SummarizerService
from app.source_index import projection_from_interview
from app.tools import mcp_tools
from app.tools.mcp_tools import register_tools


SAMPLE_HTML = """
<html>
<head>
  <link rel="canonical" href="https://www.pict.live/single/test-experience">
</head>
<body>
  <h1>Test Interview Experience</h1>
  <p>Test Candidate</p>
  <p>Monday, September 28, 2026</p>
  <p>Company: Acme</p>
  <p>Role: SDE</p>
  <p>Batch/Year of Graduation: 2027</p>
  <p>Branch: Computer Engineering</p>
  <p>CGPA: 9.2</p>
  <h3>Round 1: Online Assessment</h3>
  <p>The round contained two DSA questions.</p>
  <ul>
    <li>What is binary search?</li>
    <li>What is a heap?</li>
  </ul>
</body>
</html>
"""


ACTUAL_LAYOUT_HTML = """
<html>
<head>
  <link rel="canonical" href="https://www.pict.live/single/example-A1">
</head>
<body>
  <a href="/profile/public/candidate%40example.com">HP</a>
  <h1>Interview Experience</h1>
  <a href="/profile/public/harshwardhan%40gmail.com">Harshwardhan Patil</a>
  <div>Siemens</div>
  <div>Intern</div>
  <a href="/company/siemens">Company page</a>
  <div>CS 2028</div>
  <div>Wednesday, May 6, 2026</div>
  <div>303 reads</div>

  <h3>Technical Interview Round 1</h3>
  <p>Discussed OOP and DBMS concepts.</p>
  <ul>
    <li>Explain inheritance in OOP</li>
    <li>What is relational integrity?</li>
  </ul>

  <h2>Eligibility Criteria</h2>
  <ul>
    <li>CGPA: 8 and above</li>
  </ul>

  <p>Basic Details</p>
  <p>Company: Wrong Article Company</p>
  <p>Role: Wrong Article Role</p>
  <p>CGPA: 9.2</p>
</body>
</html>
"""


def test_parser_extracts_source_fields_without_defaults():
    exp = ExtractorEngine.parse_interview_page(
        SAMPLE_HTML, "https://www.pict.live/single/test-experience"
    )
    assert exp is not None
    assert exp.company == "Acme"
    assert exp.role == "SDE"
    assert exp.batch == "2027"
    assert exp.branch == "Computer Engineering"
    assert exp.cgpa == 9.2
    assert exp.source_url.endswith("/single/test-experience")


def test_parser_matches_current_pict_header_layout_without_avatar_leak():
    exp = ExtractorEngine.parse_interview_page(
        ACTUAL_LAYOUT_HTML, "https://www.pict.live/single/example-A1"
    )
    assert exp is not None
    assert exp.company == "Siemens"
    assert exp.role == "Intern"
    assert exp.author == "Harshwardhan Patil"
    assert exp.batch == "2028"
    assert exp.branch == "CS"
    assert exp.author_profile_url == (
        "https://www.pict.live/profile/public/harshwardhan%40gmail.com"
    )
    assert exp.reads == 303
    assert exp.date == "Wednesday, May 6, 2026"
    assert "Explain inheritance in OOP" in exp.questions
    assert exp.cgpa == 9.2


def test_parser_does_not_turn_eligibility_threshold_into_candidate_cgpa():
    html = ACTUAL_LAYOUT_HTML.replace("<p>CGPA: 9.2</p>", "")
    exp = ExtractorEngine.parse_interview_page(
        html, "https://www.pict.live/single/example-A1"
    )
    assert exp is not None
    assert exp.cgpa is None


def test_parser_rejects_experience_without_company():
    html = SAMPLE_HTML.replace("<p>Company: Acme</p>", "")
    assert (
        ExtractorEngine.parse_interview_page(
            html, "https://www.pict.live/single/test-experience"
        )
        is None
    )


def test_topic_search_never_returns_unrelated_questions():
    exp = Interview(
        id="1",
        source_url="https://www.pict.live/single/1",
        company="Acme",
        role="SDE",
        questions=["How does a hash table work?"],
        technologies=["DSA"],
    )
    result = SearchEngine([exp]).get_company_questions_by_topic("Acme", "DBMS")
    assert result["total_questions_found"] == 0
    assert result["questions"] == []


def test_blank_search_inputs_never_match_everything():
    exp = Interview(
        id="1",
        source_url="https://www.pict.live/single/1",
        company="Acme",
        role="SDE",
        questions=["How does a hash table work?"],
        technologies=["DSA"],
        author="Candidate",
    )
    engine = SearchEngine([exp])
    assert engine.get_candidate_interviews("") == []
    assert engine.search_by_role(" ") == []
    assert engine.search_by_technology("") == []
    assert engine.get_company_questions_by_topic("Acme", "")["questions"] == []
    assert engine.check_company_experience("")["exists"] is False


def test_navigation_rejects_external_hosts():
    assert NavigationEngine._is_allowed_url("https://www.pict.live/single/example")
    assert not NavigationEngine._is_allowed_url("https://example.com/single/example")


def test_parser_rejects_external_canonical_and_profile_urls():
    html = ACTUAL_LAYOUT_HTML.replace(
        "https://www.pict.live/single/example-A1",
        "https://evil.example/fake"
    ).replace(
        "/profile/public/harshwardhan%40gmail.com",
        "https://evil.example/profile"
    )
    exp = ExtractorEngine.parse_interview_page(
        html, "https://www.pict.live/single/example-A1"
    )
    assert exp is not None
    assert exp.source_url == "https://www.pict.live/single/example-A1"
    assert exp.author_profile_url is None


def test_technology_search_uses_round_content():
    exp = Interview(
        id="1",
        source_url="https://www.pict.live/single/1",
        company="Acme",
        role="SDE",
        rounds=[
            {
                "round_number": 1,
                "round_name": "Technical Round",
                "description": "The interview focused on Kubernetes debugging.",
                "questions": [],
            }
        ],
    )
    assert SearchEngine([exp]).search_by_technology("Kubernetes") == [exp]


def test_compare_companies_does_not_overwrite_when_names_resolve_to_same_company():
    exp = Interview(
        id="1",
        source_url="https://www.pict.live/single/1",
        company="BNY Mellon",
        role="Intern",
        rounds=[{
            "round_number": 1,
            "round_name": "Technical Round",
            "description": "DSA",
            "questions": [],
        }],
    )
    result = AnalyticsService.compare_companies([exp], "BNY", "BNY Mellon")
    assert set(result.metrics) == {"company_a", "company_b"}
    assert set(result.asked_topics_comparison) == {"company_a", "company_b"}


def test_summarizer_is_source_grounded():
    exp = Interview(
        id="1",
        source_url="https://www.pict.live/single/1",
        company="Acme",
        role="SDE",
        rounds=[
            {
                "round_number": 1,
                "round_name": "Technical Round",
                "description": "Asked about indexing and joins.",
                "questions": [],
            }
        ],
        technologies=["SQL"],
        tips=[],
    )
    result = SummarizerService.summarize_interview(exp)
    assert "Asked about indexing and joins." in result.technical_round_summary
    assert "Behavioral and leadership evaluation." not in result.behavioral_round_summary
    assert "generic" not in result.behavioral_round_summary.casefold()


@pytest.mark.asyncio
async def test_cache_preserves_falsey_values(monkeypatch):
    cache = CacheManager()

    async def no_redis():
        return None

    monkeypatch.setattr(cache, "_get_redis", no_redis)
    await cache.set("empty-list", [])
    await cache.set("empty-dict", {})
    assert await cache.get("empty-list") == []
    assert await cache.get("empty-dict") == {}


@pytest.mark.asyncio
async def test_mcp_tools_register():
    mcp = FastMCP("Test")
    register_tools(mcp)
    tools = await mcp._tool_manager.get_tools()
    names = set(tools)
    assert {
        "refresh_live_data",
        "search_source_index",
        "source_index_reconcile",
        "get_interview_experience",
        "search_company",
        "get_interview",
        "search_keyword",
        "extract_questions",
    } <= names


@pytest.mark.asyncio
async def test_indexed_company_helper_hydrates_only_matching_projection(monkeypatch):
    acme = Interview(
        id="acme-1",
        source_url="https://www.pict.live/single/acme",
        company="Acme",
        role="SDE",
    )
    siemens = Interview(
        id="siemens-1",
        source_url="https://www.pict.live/single/siemens",
        company="Siemens",
        role="Intern",
    )
    acme_projection = projection_from_interview(acme, source_id="pict-live")
    siemens_projection = projection_from_interview(siemens, source_id="pict-live")

    monkeypatch.setattr(
        mcp_tools.source_index,
        "has_projections",
        AsyncMock(return_value=True),
    )
    monkeypatch.setattr(
        mcp_tools.source_index,
        "list_projections",
        AsyncMock(return_value=[acme_projection, siemens_projection]),
    )
    loader = AsyncMock(return_value=[acme])
    monkeypatch.setattr(mcp_tools.live_client, "load_indexed_projections", loader)
    refresh = AsyncMock()
    monkeypatch.setattr(mcp_tools.live_client, "refresh_company_index", refresh)

    result = await mcp_tools._indexed_company_interviews("Acme")

    assert result == [acme]
    loader.assert_awaited_once_with([acme_projection])
    refresh.assert_not_awaited()


@pytest.mark.asyncio
async def test_indexed_company_helper_uses_bounded_recovery_on_company_miss(monkeypatch):
    acme = Interview(
        id="acme-1",
        source_url="https://www.pict.live/single/acme",
        company="Acme",
        role="SDE",
    )
    acme_projection = projection_from_interview(acme, source_id="pict-live")

    monkeypatch.setattr(
        mcp_tools.source_index,
        "has_projections",
        AsyncMock(return_value=True),
    )
    monkeypatch.setattr(
        mcp_tools.source_index,
        "list_projections",
        AsyncMock(side_effect=[[], [acme_projection]]),
    )
    refresh = AsyncMock(return_value={"records_indexed": 1})
    monkeypatch.setattr(mcp_tools.live_client, "refresh_company_index", refresh)
    loader = AsyncMock(return_value=[acme])
    monkeypatch.setattr(mcp_tools.live_client, "load_indexed_projections", loader)

    result = await mcp_tools._indexed_company_interviews("Acme")

    assert result == [acme]
    refresh.assert_awaited_once_with("Acme")
    loader.assert_awaited_once_with([acme_projection])


@pytest.mark.asyncio
async def test_indexed_interview_id_helper_hydrates_one_source(monkeypatch):
    interview = Interview(
        id="acme-1",
        source_url="https://www.pict.live/single/acme",
        company="Acme",
    )
    projection = projection_from_interview(interview, source_id="pict-live")
    monkeypatch.setattr(
        mcp_tools.source_index,
        "has_projections",
        AsyncMock(return_value=True),
    )
    monkeypatch.setattr(
        mcp_tools.source_index,
        "get_by_interview_id",
        AsyncMock(return_value=projection),
    )
    loader = AsyncMock(return_value=[interview])
    monkeypatch.setattr(mcp_tools.live_client, "load_indexed_projections", loader)

    result = await mcp_tools._indexed_interview_by_id("acme-1")

    assert result == interview
    loader.assert_awaited_once_with([projection])


@pytest.mark.asyncio
async def test_projection_metadata_upgrade_only_hydrates_legacy_projections(monkeypatch):
    current = projection_from_interview(
        Interview(
            id="current-1",
            source_url="https://www.pict.live/single/current",
            company="Current",
        ),
        source_id="pict-live",
    )
    legacy = current.model_copy(update={"schema_version": 1})
    monkeypatch.setattr(
        mcp_tools,
        "_ensure_index_seeded",
        AsyncMock(),
    )
    monkeypatch.setattr(
        mcp_tools.source_index,
        "list_projections",
        AsyncMock(return_value=[legacy, current]),
    )
    loader = AsyncMock(return_value=[])
    monkeypatch.setattr(mcp_tools.live_client, "load_indexed_projections", loader)

    await mcp_tools._ensure_projection_metadata()

    loader.assert_awaited_once_with([legacy])
