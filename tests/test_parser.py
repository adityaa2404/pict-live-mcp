from pict_mcp.parser import Parser


def test_current_pict_article_template_parses_without_h1_and_omits_personal_fields():
    html = """
    <html><head><title>EQ Technologic Experience</title></head><body>
      <article><header><div>Interview Experience</div>
        <a href="/profile/swikar">Swikar Jadhav</a><div>EQ Technologic</div>
        <div>SDE</div><div>IT 2026</div></header>
        <section><h2>EQ Technologic - SDE Interview Experience</h2>
          <h3>Interview Rounds</h3><h4>Round 1: Online Assessment</h4>
          <p>The test included aptitude questions and two coding problems.</p>
          <ul><li>Explain the difference between GROUP BY and ORDER BY.</li></ul>
        </section></article></body></html>
    """
    interview = Parser.parse_interview_page(
        html, "https://www.pict.live/single/swikar-jadhav-eq-technologic"
    )
    assert interview is not None
    assert interview.company == "EQ Technologic"
    assert interview.role == "SDE"
    assert interview.batch == "2026"
    assert interview.branch == "IT"
    assert interview.rounds[0].round_name == "Round 1: Online Assessment"
    assert any("GROUP BY" in question for question in interview.questions)
    assert "author" not in interview.model_dump()
    assert "cgpa" not in interview.model_dump()


def test_non_experience_article_without_h1_is_rejected():
    html = "<html><body><article><header>Company news</header><h2>Quarterly update</h2></article></body></html>"
    assert Parser.parse_interview_page(html, "https://www.pict.live/single/news") is None


def test_discovery_rejects_external_and_canonicalizes_urls():
    html = '<a href="/single/one/?source=home#top">one</a><a href="https://evil.test/single/two">two</a>'
    assert Parser.discover_experience_urls(html, "https://www.pict.live") == [
        "https://www.pict.live/single/one"
    ]
