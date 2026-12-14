from __future__ import annotations

from unittest.mock import Mock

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
