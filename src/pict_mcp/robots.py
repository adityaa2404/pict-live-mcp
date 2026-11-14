from __future__ import annotations

import asyncio
from urllib.parse import urljoin
from urllib.robotparser import RobotFileParser

from bs4 import BeautifulSoup


class RobotsPolicy:
    """Cached robots policy: 404/410 is unavailable; unreachable responses fail closed."""

    def __init__(self, base_url: str, user_agent: str):
        self.url = urljoin(base_url.rstrip("/") + "/", "robots.txt")
        self.user_agent = user_agent
        self._parser: RobotFileParser | None = None
        self._unavailable = False
        self._loaded = False
        self._load_lock = asyncio.Lock()

    async def _load(self, fetch_robots):
        content = ""
        status = None
        error = None
        for attempt in range(3):
            try:
                content, status = await fetch_robots(self.url)
                if status in {404, 410}:
                    self._unavailable = True
                    self._loaded = True
                    return
                if status is not None and 200 <= status < 300:
                    break
                error = f"robots.txt returned HTTP {status}"
            except Exception as exc:
                error = str(exc)
            if attempt < 2:
                await asyncio.sleep(0.25 * (2 ** attempt))
        if status is None or status >= 500 or status in {401, 403}:
            raise RuntimeError(
                f"Cannot verify robots.txt; refusing to crawl {self.url}: {error or 'unreachable'}"
            )
        if not 200 <= status < 300:
            raise RuntimeError(f"Cannot verify robots.txt; refusing to crawl {self.url}: HTTP {status}")

        text = BeautifulSoup(content or "", "html.parser").get_text("\n")
        parser = RobotFileParser()
        parser.set_url(self.url)
        parser.parse(text.splitlines())
        # RobotFileParser is first-match. RFC robots rules use the most-specific match.
        for entry in [*parser.entries, parser.default_entry]:
            if entry is not None:
                entry.rulelines.sort(
                    key=lambda rule: (len(rule.path), rule.allowance),
                    reverse=True,
                )
        self._parser = parser
        self._loaded = True

    async def allowed(self, target_url: str, fetch_robots) -> bool:
        if not self._loaded:
            async with self._load_lock:
                if not self._loaded:
                    await self._load(fetch_robots)
        if self._unavailable:
            return True
        return bool(self._parser and self._parser.can_fetch(self.user_agent, target_url))
