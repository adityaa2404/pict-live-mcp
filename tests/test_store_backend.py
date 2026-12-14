from __future__ import annotations

from datetime import datetime, timezone
import json
from unittest.mock import Mock

import pytest

from pict_mcp.store import Store, create_store


def test_create_store_defaults_to_sqlite(tmp_path):
    store = create_store(str(tmp_path / "local.sqlite"), None)
    assert isinstance(store, Store)
    store.close()


def test_create_store_selects_postgres_when_database_url_is_set(monkeypatch):
    from pict_mcp import store_postgres

    expected = object()
    monkeypatch.setattr(store_postgres, "PostgresStore", Mock(return_value=expected))

    actual = create_store("unused.sqlite", "postgresql://user:pass@example.test/db")

    assert actual is expected
    store_postgres.PostgresStore.assert_called_once_with(
        "postgresql://user:pass@example.test/db"
    )


@pytest.mark.parametrize("completed", [False, True])
def test_cli_stats_serializes_postgres_run_timestamps(monkeypatch, capsys, completed):
    from pict_mcp import cli
    from pict_mcp.store_postgres import PostgresStore

    started_at = datetime(2026, 12, 14, 8, 0, tzinfo=timezone.utc)
    completed_at = datetime(2026, 12, 14, 8, 1, tzinfo=timezone.utc) if completed else None
    store = PostgresStore.__new__(PostgresStore)
    store.conn = Mock()
    store.conn.execute.return_value.fetchone.side_effect = [
        {"n": 1},
        {"latest": completed_at},
        {"started_at": started_at, "completed_at": completed_at},
    ]
    store.conn.execute.return_value.fetchall.return_value = [{"status": "parsed", "n": 1}]
    monkeypatch.setattr(cli, "create_store", lambda *_: store)
    monkeypatch.setattr("sys.argv", ["pict-mcp", "stats"])

    cli.main()

    report = json.loads(capsys.readouterr().out)
    expected_completion = completed_at.isoformat() if completed_at is not None else None
    assert report["last_run"] == {
        "started_at": started_at.isoformat(),
        "completed_at": expected_completion,
    }
    assert report["last_crawl_at"] == expected_completion
