import pytest
from app.models.schemas import Profile, Interview, RoundDetail, Comment, CompanyStats
from app.parser.extractor import ExtractorEngine
from app.services.search import get_search_service
from app.services.compare import AnalyticsService
from app.services.summarizer import SummarizerService
from fastmcp import FastMCP
from app.tools.mcp_tools import register_tools


def test_profile_schema():
    profile = Profile(
        name="Aditya",
        college="PICT",
        branch="Computer Engineering",
        cgpa=9.2,
        email="aditya@pict.edu"
    )
    assert profile.name == "Aditya"
    assert profile.cgpa == 9.2


def test_extractor_dataset():
    interviews = ExtractorEngine.get_all_interviews()
    assert len(interviews) >= 6
    companies = [exp.company for exp in interviews]
    assert "Microsoft" in companies
    assert "Google" in companies
    assert "Amazon" in companies
    assert "Barclays" in companies
    assert "ProdNA" in companies
    assert "Mastercard" in companies


def test_search_engine():
    search_srv = get_search_service()
    
    # Test keyword search
    res = search_srv.search_keyword("Graph")
    assert res.total >= 1

    # Test role search
    sde_res = search_srv.search_by_role("SDE")
    assert len(sde_res) >= 2

    # Test tech search
    redis_res = search_srv.search_by_technology("Redis")
    assert len(redis_res) >= 1


def test_candidate_multi_interviews():
    search_srv = get_search_service()
    aditya_exps = search_srv.get_candidate_interviews("Aditya")
    assert len(aditya_exps) >= 2
    companies = [exp.company for exp in aditya_exps]
    assert "Microsoft" in companies
    assert "Barclays" in companies


def test_company_questions_by_topic():
    search_srv = get_search_service()
    
    # DBMS questions for ProdNA
    prodna_dbms = search_srv.get_company_questions_by_topic("ProdNA", "DBMS")
    assert prodna_dbms["total_questions_found"] >= 1
    assert any("B+ Trees" in q for q in prodna_dbms["questions"])

    # LeetCode questions for Mastercard
    mastercard_lc = search_srv.get_company_questions_by_topic("Mastercard", "LeetCode")
    assert mastercard_lc["total_questions_found"] >= 1


def test_fuzzy_company_check():
    search_srv = get_search_service()
    
    # Test fuzzy match 'procdna' -> 'ProdNA'
    prodna_check = search_srv.check_company_experience("procdna")
    assert prodna_check["exists"] is True
    assert prodna_check["matched_company"] == "ProdNA"

    # Test fuzzy match 'vhsmo' -> 'Veritas (VHSMO)'
    vhsmo_check = search_srv.check_company_experience("vhsmo")
    assert vhsmo_check["exists"] is True
    assert "Veritas" in vhsmo_check["matched_company"]


def test_analytics_service():
    stats = AnalyticsService.get_company_statistics("Microsoft")
    assert stats.company == "Microsoft"
    assert stats.total_interviews >= 1

    comp = AnalyticsService.compare_companies("Google", "Microsoft")
    assert comp.company_a == "Google"
    assert comp.company_b == "Microsoft"


@pytest.mark.asyncio
async def test_summarizer_service():
    all_exp = ExtractorEngine.get_all_interviews()
    summary = await SummarizerService.summarize_interview(all_exp[0])
    assert summary.company == all_exp[0].company
    assert len(summary.key_takeaways) > 0


@pytest.mark.asyncio
async def test_mcp_tool_registration():
    mcp = FastMCP("Test PICT MCP")
    register_tools(mcp)
    tools = await mcp.list_tools()
    tool_names = [t.name for t in tools]
    
    assert "search_company" in tool_names
    assert "get_candidate_interviews" in tool_names
    assert "get_company_questions_by_topic" in tool_names
    assert "check_company_experience" in tool_names
    assert "get_interview" in tool_names
    assert "compare_interviews" in tool_names
    assert "summarize_interview" in tool_names
