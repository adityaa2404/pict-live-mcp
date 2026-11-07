"""Small dependency-free runtime metrics for stdio MCP deployments."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any


class RuntimeMetrics:
    def __init__(self) -> None:
        self.crawls_started = 0
        self.crawls_completed = 0
        self.last_crawl: dict[str, Any] | None = None

    def started(self) -> None:
        self.crawls_started += 1

    def completed(self, report: dict[str, Any]) -> None:
        self.crawls_completed += 1
        self.last_crawl = {"observed_at": datetime.now(timezone.utc).isoformat(), **report}

    def snapshot(self) -> dict[str, Any]:
        return {
            "crawls_started": self.crawls_started,
            "crawls_completed": self.crawls_completed,
            "last_crawl": self.last_crawl,
        }


runtime_metrics = RuntimeMetrics()
