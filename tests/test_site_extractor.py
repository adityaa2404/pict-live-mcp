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
