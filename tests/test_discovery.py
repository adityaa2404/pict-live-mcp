import pytest

from pict_mcp.discovery import discover_company, discover_company_entries, discover_experience_urls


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


@pytest.mark.asyncio
async def test_hosted_company_discovery_prefers_exact_and_skips_ambiguity():
    base = "https://www.pict.live"

    class Crawler:
        def __init__(self):
            self.urls = []

        async def fetch(self, url):
            self.urls.append(url)
            if url == f"{base}/companies":
                return """
                    <a href="/companies/amazon"><h2>Amazon</h2>1 Interview</a>
                    <a href="/companies/amazon-web-services"><h2>Amazon Web Services</h2>1 Interview</a>
                """
            assert url == f"{base}/companies/amazon"
            return '<a href="/single/amazon-intern">Interview</a>'

    crawler = Crawler()
    ambiguous = await discover_company(crawler, base, "Ama", require_unique_match=True)
    assert ambiguous.urls == set()
    assert crawler.urls == [f"{base}/companies"]

    crawler = Crawler()
    exact = await discover_company(crawler, base, "Amazon", require_unique_match=True)
    assert exact.urls == {f"{base}/single/amazon-intern"}
    assert crawler.urls == [f"{base}/companies", f"{base}/companies/amazon"]
    assert exact.css_comparison == {
        "directory": {"pages": 1, "matches": 2, "missing_from_css": 0, "extra_from_css": 0, "errors": 0},
        "interview_listings": {"pages": 1, "matches": 1, "missing_from_css": 0, "extra_from_css": 0, "errors": 0},
    }


@pytest.mark.asyncio
async def test_css_mismatch_does_not_change_company_or_interview_discovery():
    base = "https://www.pict.live"

    class Crawler:
        async def fetch(self, url):
            if url == f"{base}/companies":
                return '<a href="/companies/phonepe"><span>PhonePe</span><span>1 Interview</span></a>'
            assert url == f"{base}/companies/phonepe"
            return '<a href="/single/phonepe">Interview</a><a href="https://elsewhere.test/single/a">Other</a>'

    result = await discover_company(Crawler(), base, "PhonePe", require_unique_match=True)

    assert result.urls == {f"{base}/single/phonepe"}
    assert result.css_comparison["directory"]["missing_from_css"] == 1
    assert result.css_comparison["interview_listings"]["extra_from_css"] == 0
