import pytest

from pict_mcp.config import Settings
from pict_mcp.ingest import crawl
from pict_mcp.models import Interview
from pict_mcp.parser import Parser
from pict_mcp.store import Store


class FakeCrawler:
    async def fetch(self, url):
        return """
        <html><body><h1>Interview Experience</h1>
        <p>Company: Zensar</p><p>Role: Backend Developer</p>
        <h2>Technical Round</h2><p>Discussed APIs and database design in detail.</p>
        </body></html>
        """


class FailingCrawler:
    async def fetch(self, url):
        raise RuntimeError("network unavailable")


@pytest.mark.asyncio
async def test_ingest_persists_each_successful_record(tmp_path):
    store = Store(str(tmp_path / "pict.sqlite"))
    report = await crawl(
        store, FakeCrawler(), Parser(),
        ["https://www.pict.live/single/one"],
        settings=Settings(pict_base_url="https://www.pict.live"),
    )
    assert report["pages_attempted"] == 1
    assert report["records_extracted"] == 1
    assert store.get_experience(url="https://www.pict.live/single/one")["company"] == "Zensar"
    store.close()


@pytest.mark.asyncio
async def test_ingest_records_failure_and_retries_on_next_run(tmp_path):
    store = Store(str(tmp_path / "pict.sqlite"))
    url = "https://www.pict.live/single/fails"
    first = await crawl(store, FailingCrawler(), Parser(), [url], max_pages=1)
    assert first["fetch_failures"] == 1
    assert store.get_page(url)["fail_count"] == 1
    second = await crawl(store, FakeCrawler(), Parser(), [url], max_pages=1)
    assert second["pages_attempted"] == 1
    assert second["records_extracted"] == 1
    store.close()
