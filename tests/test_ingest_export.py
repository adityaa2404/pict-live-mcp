import json

from pict_mcp.ingest_export import import_jsonl


class FakeStore:
    def __init__(self):
        self.records = []

    def upsert_experience(self, interview):
        self.records.append(interview)
        return {"status": "created"}


def test_import_jsonl_validates_redacts_and_removes_comments(tmp_path):
    export = tmp_path / "approved.jsonl"
    record = {
        "id": "exp-1",
        "source_url": "https://www.pict.live/single/exp-1",
        "company": "Example Systems",
        "role": "SDE",
        "questions": ["Email candidate@example.com or call +91 9876543210"],
        "comments": [{"text": "user comment"}],
    }
    export.write_text(json.dumps(record) + "\n", encoding="utf-8")
    store = FakeStore()

    result = import_jsonl(store, export)

    assert result["processed"] == 1
    assert result["created"] == 1
    assert result["failed"] == 0
    assert store.records[0].comments == []
    assert store.records[0].questions == [
        "Email [redacted-email] or call [redacted-phone]"
    ]


def test_import_jsonl_reports_bad_rows_without_echoing_payload(tmp_path):
    export = tmp_path / "mixed.jsonl"
    export.write_text(
        '{"id":"bad","email":"secret@example.com"}\nnot-json\n',
        encoding="utf-8",
    )
    store = FakeStore()

    result = import_jsonl(store, export)

    assert result["processed"] == 2
    assert result["failed"] == 2
    assert result["errors"] == [
        {"line": 1, "error": "ValidationError"},
        {"line": 2, "error": "JSONDecodeError"},
    ]
    assert store.records == []
