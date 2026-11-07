import asyncio
import json
from pathlib import Path

from app.parser.extractor import ExtractorEngine
from app.services.live_client import live_client

async def main():
    output = Path("reports/pict-rejected-html")
    output.mkdir(parents=True, exist_ok=True)

    urls = await live_client.discover_urls(force_refresh=True)
    rejected = []

    for index, url in enumerate(urls, start=1):
        try:
            html = await live_client._fetch(url)
            parsed = ExtractorEngine.parse_interview_page(html, url)

            if parsed is None:
                rejected.append({
                    "url": url,
                    "html_file": f"{index}.html",
                    "title": ExtractorEngine._text(
                        __import__("bs4").BeautifulSoup(html, "lxml").find("title")
                    ),
                    "headings": [
                        ExtractorEngine._text(h)
                        for h in __import__("bs4").BeautifulSoup(html, "lxml").find_all(
                            ["h1", "h2", "h3", "h4"]
                        )
                    ],
                })
                (output / f"{index}.html").write_text(
                    html, encoding="utf-8"
                )
        except Exception as exc:
            rejected.append({"url": url, "fetch_error": str(exc)})

    (output / "index.json").write_text(
        json.dumps(rejected, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    print(f"Rejected pages saved: {len(rejected)}")
    print(f"Output directory: {output.resolve()}")

asyncio.run(main())
