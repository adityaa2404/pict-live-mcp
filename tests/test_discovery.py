from pict_mcp.discovery import discover_company_entries, discover_experience_urls


def test_only_same_host_single_pages_are_discovered():
    html = """
    <a href="/single/a?x=1">A</a>
    <a href="https://www.pict.live/single/b#top">B</a>
    <a href="https://elsewhere.test/single/c">C</a>
    """
    assert discover_experience_urls(html, "https://www.pict.live") == {
        "https://www.pict.live/single/a", "https://www.pict.live/single/b"
    }


def test_company_card_advertised_interview_count_is_captured():
    html = '<a href="/companies/phonepe"><h2>PhonePe</h2><span>7 Interviews</span></a>'
    entries = discover_company_entries(html, "https://www.pict.live")
    assert entries[0]["company"] == "PhonePe"
    assert entries[0]["expected_interviews"] == 7
