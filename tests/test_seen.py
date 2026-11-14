from datetime import datetime, timedelta, timezone

from pict_mcp.seen import PageState, should_crawl


def test_seen_state_retry_and_revisit_rules():
    now = datetime.now(timezone.utc)
    assert should_crawl(None, now)
    assert should_crawl(PageState(url="x", status="discovered"), now)
    assert should_crawl(PageState(url="x", status="failed", fail_count=2), now)
    assert not should_crawl(PageState(url="x", status="failed", fail_count=3), now)
    assert not should_crawl(PageState(url="x", status="parsed", last_checked_at=now.isoformat()), now)
    old = (now - timedelta(hours=25)).isoformat()
    assert should_crawl(PageState(url="x", status="parsed", last_checked_at=old), now)
