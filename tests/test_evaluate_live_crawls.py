from __future__ import annotations

import json
import sys
import zipfile

import pytest

import scripts.evaluate_live_crawls as evaluation

from app.models.schemas import Interview
from app.parser.extractor import ExtractorEngine
from scripts.evaluate_live_crawls import evaluate_pict_html_zip


def test_offline_html_zip_evaluation_reports_deterministic_parse_yield(tmp_path, monkeypatch):
    archive_path = tmp_path / "pict-rejected-html.zip"
    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr("accepted.html", "<html>accepted fixture</html>")
        archive.writestr("rejected.html", "<html>rejected fixture</html>")
        archive.writestr("notes.txt", "not an HTML page")

    def parse(html: str, url: str = ""):
        if "accepted" in html:
            return Interview(
                id="sample-1",
                source_url=url,
                company="ExampleCo",
                role="SDE",
            )
        return None

    monkeypatch.setattr(ExtractorEngine, "parse_interview_page", parse)
    report = evaluate_pict_html_zip(str(archive_path))

    assert report["llm_used"] is False
    assert report["sample_pages"] == 2
    assert report["records_extracted"] == 1
    assert report["rejected_pages"] == 1
    assert report["parse_rate"] == 0.5
    assert report["companies"] == {"ExampleCo": 1}
    assert [item["file"] for item in report["results"]] == [
        "accepted.html",
        "rejected.html",
    ]


@pytest.mark.asyncio
async def test_offline_only_mode_does_not_call_live_sources_or_llm(tmp_path, monkeypatch):
    archive_path = tmp_path / "pict-html.zip"
    output_path = tmp_path / "evaluation.json"
    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr("sample.html", "<html>sample fixture</html>")

    def unexpected(*_args, **_kwargs):
        raise AssertionError("offline-only mode must not contact live services")

    async def unexpected_async(*_args, **_kwargs):
        raise AssertionError("offline-only mode must not contact live services")

    monkeypatch.setattr(sys, "argv", [
        "evaluate_live_crawls.py",
        "--offline-only",
        "--pict-html-zip",
        str(archive_path),
        "--output",
        str(output_path),
    ])
    monkeypatch.setattr(evaluation, "evaluate_pict_samples", unexpected_async)
    monkeypatch.setattr(evaluation, "evaluate_pict_graph", unexpected_async)
    monkeypatch.setattr(evaluation, "evaluate_placed27", unexpected_async)
    monkeypatch.setattr(evaluation, "evaluate_pict_html_zip", lambda path: {
        "llm_used": False,
        "sample_pages": 1,
        "records_extracted": 0,
    })

    await evaluation.main()
    report = json.loads(output_path.read_text(encoding="utf-8"))

    assert set(report["results"]) == {"pict_html_corpus"}
    assert report["results"]["pict_html_corpus"]["llm_used"] is False
