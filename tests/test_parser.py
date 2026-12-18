from pict_mcp.parser import InterviewParser
from pict_mcp.parser_css import parse_css


def test_current_pict_article_template_without_h1_is_parsed():
    html = """
    <html><body><article><header>
      <div>Interview Experience</div><a href="/profile/swikar">Swikar Jadhav</a>
      <div>EQ Technologic</div><div>SDE</div><div>IT 2026</div>
    </header><section><h2>EQ Technologic - SDE Interview Experience</h2>
    <h3>Interview Rounds</h3><h4>Round 1: Online Assessment</h4>
    <p>The test included aptitude questions and two coding problems.</p>
    <ul><li>Explain the difference between GROUP BY and ORDER BY.</li></ul>
    </section></article></body></html>
    """
    record = InterviewParser.parse_interview_page(html, "https://www.pict.live/single/swikar")
    assert record is not None
    assert record.company == "EQ Technologic"
    assert record.role == "SDE"
    assert record.batch == "2026"
    assert record.branch == "IT"
    assert record.rounds[0].round_name == "Round 1: Online Assessment"
    assert any("GROUP BY" in question for question in record.questions)
    assert parse_css(html, "https://www.pict.live/single/swikar") == record


def test_unrelated_article_is_rejected():
    html = "<html><body><article><header>Company news</header><h2>Quarterly update</h2></article></body></html>"
    assert InterviewParser.parse_interview_page(html, "https://www.pict.live/single/news") is None
    assert parse_css(html, "https://www.pict.live/single/news") is None


def test_css_record_extracts_metadata_rounds_questions_and_tips():
    html = """<html><head><link rel="canonical" href="https://www.pict.live/single/report"></head>
    <body><h1>Interview Experience</h1><p>Company: Example</p><p>Role: SDE</p><p>Branch: IT</p>
    <p>Batch: 2027</p><p>Location: Pune</p><p>Mode: On-campus</p><p>December 15, 2026</p><p>42 reads</p>
    <span class="tech-tag">Python</span><h2>Round 1: Technical</h2><p>The interview lasted 45 minutes.</p>
    <ul><li>Explain how a binary search works.</li></ul><h2>Tips</h2><ul><li>Practice explaining trade-offs.</li></ul>
    </body></html>"""
    record = parse_css(html, "https://www.pict.live/single/requested")
    assert record is not None
    assert record.source_url.endswith("/report")
    assert (record.company, record.role, record.branch, record.batch) == ("Example", "SDE", "IT", "2027")
    assert (record.location, record.mode, record.date, record.reads) == ("Pune", "On-campus", "December 15, 2026", 42)
    assert record.technologies == ["Python"]
    assert record.rounds[0].duration == "45 minutes"
    assert record.rounds[0].questions == ["Explain how a binary search works."]
    assert record.questions == ["Explain how a binary search works."]
    assert record.tips == ["Practice explaining trade-offs."]



def test_candidate_profile_metadata_is_not_part_of_the_stored_model():
    from pict_mcp.models import Interview

    assert "author" not in Interview.model_fields
    assert "email" not in Interview.model_fields
    assert "cgpa" not in Interview.model_fields
