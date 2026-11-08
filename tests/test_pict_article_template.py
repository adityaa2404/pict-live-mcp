from app.parser.extractor import ExtractorEngine


def test_current_pict_article_template_parses_without_h1():
    html = """
    <html>
      <head><title>EQ Technologic Experience | The Interview Room</title></head>
      <body>
        <article>
          <header>
            <div>Interview Experience</div>
            <a href="/profile/swikar">Swikar Jadhav</a>
            <div>EQ Technologic</div>
            <div>SDE</div>
            <div>IT 2026</div>
          </header>
          <section>
            <h2>EQ Technologic - SDE Interview Experience</h2>
            <h3>Interview Rounds</h3>
            <h4>Round 1: Online Assessment</h4>
            <p>The test included aptitude questions and two coding problems.</p>
            <ul><li>Explain the difference between GROUP BY and ORDER BY.</li></ul>
          </section>
          <footer>Related Experiences</footer>
        </article>
      </body>
    </html>
    """

    interview = ExtractorEngine.parse_interview_page(
        html,
        "https://www.pict.live/single/swikar-jadhav-eq-technologic",
    )

    assert interview is not None
    assert interview.company == "EQ Technologic"
    assert interview.role == "SDE"
    assert interview.author == "Swikar Jadhav"
    assert interview.batch == "2026"
    assert interview.branch == "IT"
    assert len(interview.rounds) == 1
    assert interview.rounds[0].round_name == "Round 1: Online Assessment"
    assert any("GROUP BY" in question for question in interview.questions)


def test_non_experience_article_without_h1_is_not_accepted():
    html = """
    <html><body><article><header>Company news</header>
    <section><h2>Quarterly update</h2><p>Company results.</p></section>
    </article></body></html>
    """

    assert ExtractorEngine.parse_interview_page(
        html, "https://www.pict.live/single/not-an-interview"
    ) is None
