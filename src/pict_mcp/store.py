from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any, Iterable

from pict_mcp.models import Interview
from pict_mcp.store_search import SearchMixin
from pict_mcp.store_utils import (
    canonicalize_url, classify_role, content_hash, make_match, should_crawl,
    slugify, utc_now,
)


class Store(SearchMixin):
    """SQLite source of truth for page state, parsed records and FTS5 search."""

    def __init__(self, database_path: str):
        path = Path(database_path).expanduser()
        path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self._initialize()

    def _initialize(self) -> None:
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS pages (
                url TEXT PRIMARY KEY, status TEXT NOT NULL, content_hash TEXT,
                fail_count INTEGER NOT NULL DEFAULT 0, last_error TEXT,
                first_seen_at TEXT NOT NULL, last_checked_at TEXT, last_changed_at TEXT
            );
            CREATE TABLE IF NOT EXISTS experiences (
                id TEXT PRIMARY KEY, url TEXT UNIQUE NOT NULL REFERENCES pages(url) ON DELETE CASCADE,
                company TEXT NOT NULL, company_slug TEXT, role TEXT, role_family TEXT,
                employment_type TEXT, batch TEXT, branch TEXT, date TEXT, data_json TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_exp_company ON experiences(company_slug);
            CREATE VIRTUAL TABLE IF NOT EXISTS exp_fts USING fts5(
                id UNINDEXED, company, role, technologies, questions, rounds, tips
            );
            """
        )
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()

    def ensure_discovered(self, url: str) -> None:
        clean, now = canonicalize_url(url), utc_now().isoformat()
        self.conn.execute(
            "INSERT OR IGNORE INTO pages(url,status,first_seen_at) VALUES(?, 'discovered', ?)",
            (clean, now),
        )
        self.conn.commit()

    def get_page(self, url: str) -> dict[str, Any] | None:
        row = self.conn.execute(
            "SELECT * FROM pages WHERE url=?", (canonicalize_url(url),)
        ).fetchone()
        return dict(row) if row else None

    def all_page_urls(self) -> list[str]:
        return [row["url"] for row in self.conn.execute("SELECT url FROM pages")]

    def mark_failed(self, url: str, error: str) -> None:
        clean = canonicalize_url(url)
        self.ensure_discovered(clean)
        self.conn.execute(
            """UPDATE pages SET status='failed',fail_count=fail_count+1,
               last_error=?,last_checked_at=? WHERE url=?""",
            (str(error)[:1000], utc_now().isoformat(), clean),
        )
        self.conn.commit()

    def mark_rejected(self, url: str, reason: str = "Parser returned no interview") -> None:
        clean = canonicalize_url(url)
        self.ensure_discovered(clean)
        self.conn.execute(
            """UPDATE pages SET status='rejected',fail_count=fail_count+1,
               last_error=?,last_checked_at=? WHERE url=?""",
            (reason[:1000], utc_now().isoformat(), clean),
        )
        self.conn.commit()

    def upsert_experience(self, interview: Interview) -> bool:
        url = canonicalize_url(interview.source_url)
        payload = interview.model_dump(mode="json")
        payload["source_url"] = url
        serialized = json.dumps(payload, ensure_ascii=False, sort_keys=True)
        digest, now = content_hash(serialized), utc_now().isoformat()
        previous = self.conn.execute(
            "SELECT content_hash FROM pages WHERE url=?", (url,)
        ).fetchone()
        changed = previous is None or previous["content_hash"] != digest
        with self.conn:
            self.conn.execute(
                """INSERT INTO pages(url,status,content_hash,first_seen_at,last_checked_at,last_changed_at)
                   VALUES(?, 'parsed', ?, ?, ?, ?)
                   ON CONFLICT(url) DO UPDATE SET status='parsed',content_hash=excluded.content_hash,
                     last_checked_at=excluded.last_checked_at,
                     last_changed_at=CASE WHEN pages.content_hash IS NOT excluded.content_hash
                                           THEN excluded.last_changed_at ELSE pages.last_changed_at END,
                     last_error=NULL""",
                (url, digest, now, now, now if changed else None),
            )
            self.conn.execute(
                """INSERT INTO experiences
                   (id,url,company,company_slug,role,role_family,employment_type,batch,branch,date,data_json)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(url) DO UPDATE SET id=excluded.id,company=excluded.company,
                     company_slug=excluded.company_slug,role=excluded.role,
                     role_family=excluded.role_family,batch=excluded.batch,branch=excluded.branch,
                     date=excluded.date,data_json=excluded.data_json""",
                (
                    interview.id, url, interview.company, slugify(interview.company),
                    interview.role, classify_role(interview.role), None,
                    interview.batch, interview.branch, interview.date, serialized,
                ),
            )
            self.conn.execute("DELETE FROM exp_fts WHERE id=?", (interview.id,))
            self.conn.execute(
                "INSERT INTO exp_fts(id,company,role,technologies,questions,rounds,tips) VALUES(?,?,?,?,?,?,?)",
                (
                    interview.id, interview.company, interview.role or "",
                    " ".join(interview.technologies), " ".join(interview.questions),
                    " ".join(f"{r.round_name} {r.description} {' '.join(r.questions)}" for r in interview.rounds),
                    " ".join(interview.tips),
                ),
            )
        return changed

    def summary(self) -> dict[str, Any]:
        counts = {
            row["status"]: row["count"]
            for row in self.conn.execute(
                "SELECT status,COUNT(*) AS count FROM pages GROUP BY status"
            )
        }
        latest = self.conn.execute(
            "SELECT MAX(last_checked_at) AS latest FROM pages"
        ).fetchone()
        total = self.conn.execute(
            "SELECT COUNT(*) AS count FROM experiences"
        ).fetchone()["count"]
        return {
            "experience_count": total, "pages_by_status": counts,
            "pages_seen": sum(counts.values()), "last_crawl_at": latest["latest"],
            "database": "sqlite",
        }
