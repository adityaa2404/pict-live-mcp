from __future__ import annotations

import zipfile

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
