import pytest
from fastmcp import FastMCP

from app.models.schemas import Interview
from app.parser.extractor import ExtractorEngine
from app.services.search import SearchEngine
from app.tools.mcp_tools import register_tools

SAMPLE_HTML = """
<html><head><link rel="canonical" href="https://www.pict.live/single/test-experience"></head>
<body>
<h1>Test Interview Experience</h1>
<p>Test Candidate</p><p>Monday, September 28, 2026</p>
<p>Company: Acme</p><p>Role: SDE</p><p>Batch/Year of Graduation: 2027</p>
<p>Branch: Computer Engineering</p><p>CGPA: 9.2</p>
<h3>Round 1: Online Assessment</h3><p>The round contained two DSA questions.</p>
<ul><li>What is binary search?</li><li>What is a heap?</li></ul>
</body></html>
"""

def test_parser_extracts_source_fields_without_defaults():
    exp = ExtractorEngine.parse_interview_page(SAMPLE_HTML, "https://www.pict.live/single/test-experience")
    assert exp is not None
    assert exp.company == "Acme"
    assert exp.role == "SDE"
    assert exp.batch == "2027"
    assert exp.branch == "Computer Engineering"
    assert exp.cgpa == 9.2
    assert exp.source_url.endswith("/single/test-experience")

def test_topic_search_never_returns_unrelated_questions():
    exp = Interview(id="1", source_url="https://www.pict.live/single/1", company="Acme", role="SDE",
                    questions=["How does a hash table work?"], technologies=["DSA"])
    result = SearchEngine([exp]).get_company_questions_by_topic("Acme", "DBMS")
    assert result["total_questions_found"] == 0
    assert result["questions"] == []

@pytest.mark.asyncio
async def test_mcp_tools_register():
    mcp = FastMCP("Test")
    register_tools(mcp)
    tools = await mcp.list_tools()
    names = {tool.name for tool in tools}
    assert {"refresh_live_data", "search_company", "get_interview", "search_keyword", "extract_questions"} <= names
