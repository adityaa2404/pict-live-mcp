from app.parser.site_extractor import SiteExtractor


def test_site_extractor_keeps_source_tables_jsonld_and_only_same_host_links():
    html = """
    <html>
      <head>
        <title>Placement Dashboard</title>
        <script type="application/ld+json">
          {"@type":"Organization","name":"Example Org"}
        </script>
      </head>
      <body>
        <h1>Placement Overview</h1>
        <h2>Companies</h2>
        <a href="/companies/acme">Acme</a>
        <a href="https://evil.example/phishing">External</a>
        <a href="/assets/logo.svg">Asset</a>
        <table><tr><th>Company</th><th>Role</th></tr>
        <tr><td>Acme</td><td>SDE Intern</td></tr></table>
        <p>Public information from the page.</p>
      </body>
    </html>
    """
    page = SiteExtractor.extract(
        "https://placed-27.pages.dev/",
        html,
        markdown="# Placement Overview",
        base_url="https://placed-27.pages.dev",
    )

    assert page.title == "Placement Dashboard"
    assert "Placement Overview" in page.headings
    assert page.links == ["https://placed-27.pages.dev/companies/acme"]
    assert page.tables == [[["Company", "Role"], ["Acme", "SDE Intern"]]]
    assert page.json_ld[0]["name"] == "Example Org"
    assert "Public information from the page." in page.text
    assert page.markdown == "# Placement Overview"
    assert "Example Org" in page.retrieval_text()
    assert "Acme | SDE Intern" in page.retrieval_text()



def test_company_directory_extraction_captures_source_advertised_counts():
    html = """
    <html><body>
      <a href="/companies/phonepe">
        <h2>PhonePe</h2><span>7 Interviews</span><span>View Details</span>
      </a>
      <a href="/companies/no-interviews">
        <h2>Empty Company</h2><span>0 Interviews</span>
      </a>
      <a href="https://other.example/companies/external">
        <h2>External</h2><span>9 Interviews</span>
      </a>
    </body></html>
    """
    entries = SiteExtractor  # Verify the page extractor is separate from PICT parser.
    from app.parser.extractor import ExtractorEngine

    result = ExtractorEngine.discover_company_entries(
        html,
        "https://www.pict.live",
    )

    assert result == [
        {
            "company": "PhonePe",
            "url": "https://www.pict.live/companies/phonepe",
            "expected_interviews": 7,
            "discovered_urls": [],
            "discovered_count": 0,
            "coverage_gap": 7,
            "coverage_attempts": 0,
        }
    ]


def test_site_extractor_assigns_a_conservative_page_type():
    html = """
    <html><head><title>Placement Statistics</title></head>
    <body><h1>Placement Statistics</h1></body></html>
    """
    page = SiteExtractor.extract(
        "https://placed-27.pages.dev/statistics",
        html,
        base_url="https://placed-27.pages.dev",
    )
    assert page.page_type == "statistics"
