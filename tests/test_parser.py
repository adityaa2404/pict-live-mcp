from pict_mcp.parser import InterviewParser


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


def test_unrelated_article_is_rejected():
    html = "<html><body><article><header>Company news</header><h2>Quarterly update</h2></article></body></html>"
    assert InterviewParser.parse_interview_page(html, "https://www.pict.live/single/news") is None



def test_candidate_profile_metadata_is_not_part_of_the_stored_model():
    from pict_mcp.models import Interview

    assert "author" not in Interview.model_fields
    assert "email" not in Interview.model_fields
    assert "cgpa" not in Interview.model_fields
