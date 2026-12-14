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
