from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


@dataclass(frozen=True)
class Settings:
    pict_base_url: str = "https://www.pict.live"
    crawl_user_agent: str = "PICTInterviewMCPBot/0.1"
    crawl_concurrency: int = 2
    crawl_min_delay_seconds: float = 0.5
    crawl_timeout_ms: int = 30_000
    revisit_hours: int = 24
    db_path: str = "data/pict.sqlite"
    checkpoint_db_path: str = "data/checkpoints/langgraph.sqlite3"
    redis_url: str | None = None
    mcp_transport: str = "stdio"
    host: str = "127.0.0.1"
    port: int = 8000
    mcp_auth_token: str | None = None
    agent_crawl_max_pages: int = 20
    agent_crawl_timeout_seconds: int = 60
    llm_provider: str | None = None
    llm_model: str | None = None

    @classmethod
    def from_env(cls) -> "Settings":
        load_dotenv()
        return cls(
            pict_base_url=os.getenv("PICT_BASE_URL", cls.pict_base_url),
            crawl_user_agent=os.getenv("CRAWL_USER_AGENT", cls.crawl_user_agent),
            crawl_concurrency=max(1, int(os.getenv("CRAWL_CONCURRENCY", "2"))),
            crawl_min_delay_seconds=max(0.0, float(os.getenv("CRAWL_MIN_DELAY_SECONDS", "0.5"))),
            crawl_timeout_ms=max(1000, int(os.getenv("CRAWL_TIMEOUT_MS", "30000"))),
            revisit_hours=max(1, int(os.getenv("REVISIT_HOURS", "24"))),
            db_path=os.getenv("DB_PATH", cls.db_path),
            checkpoint_db_path=os.getenv(
                "CHECKPOINT_DB_PATH", cls.checkpoint_db_path
            ),
            redis_url=os.getenv("REDIS_URL") or None,
            mcp_transport=os.getenv("MCP_TRANSPORT", "stdio").casefold(),
            host=os.getenv("HOST", "127.0.0.1"),
            port=int(os.getenv("PORT", "8000")),
            mcp_auth_token=os.getenv("MCP_AUTH_TOKEN") or None,
            agent_crawl_max_pages=max(1, min(100, int(os.getenv("AGENT_CRAWL_MAX_PAGES", "20")))),
            agent_crawl_timeout_seconds=max(5, int(os.getenv("AGENT_CRAWL_TIMEOUT_SECONDS", "60"))),
            llm_provider=os.getenv("LLM_PROVIDER") or None,
            llm_model=os.getenv("LLM_MODEL") or None,
        )

    def ensure_data_dir(self) -> None:
        Path(self.db_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        Path(self.checkpoint_db_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
