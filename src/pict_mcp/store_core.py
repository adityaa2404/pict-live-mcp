from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .models import Interview
from .store_utils import canonicalize_url, classify_role, employment_type, slugify, utc_now


class StoreCore:
    """SQLite schema, upserts, URL state, and content-hash persistence."""

    def __init__(self, database_path: str | Path):
        self.path = Path(database_path).expanduser()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # LangGraph dispatches synchronous nodes to worker threads. SQLite's
        # serialized build can safely serve this sequential graph access when
        # check_same_thread is disabled; every graph node still runs in order.
        self.conn = sqlite3.connect(self.path, timeout=30, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.conn.execute("PRAGMA journal_mode=WAL")
        self._initialize()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()

    def close(self):
        self.conn.close()

    def _initialize(self):
        self.conn.executescript("""
        CREATE TABLE IF NOT EXISTS pages(
            url TEXT PRIMARY KEY,status TEXT NOT NULL,content_hash TEXT,
            fail_count INTEGER NOT NULL DEFAULT 0,last_error TEXT,
            first_seen_at TEXT NOT NULL,last_checked_at TEXT,last_changed_at TEXT
        );
        CREATE TABLE IF NOT EXISTS experiences(
            id TEXT PRIMARY KEY,url TEXT UNIQUE NOT NULL REFERENCES pages(url),
            company TEXT NOT NULL,company_slug TEXT,role TEXT,role_family TEXT,
            employment_type TEXT,batch TEXT,branch TEXT,date TEXT,data_json TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_exp_company ON experiences(company_slug);
        CREATE VIRTUAL TABLE IF NOT EXISTS exp_fts USING fts5(
            id UNINDEXED,company,role,technologies,questions,rounds,tips
        );
        """)
        self.conn.commit()

    def mark_discovered(self, url: str):
        self.conn.execute(
            "INSERT INTO pages(url,status,first_seen_at) VALUES(?,'discovered',?) ON CONFLICT(url) DO NOTHING",
            (canonicalize_url(url), utc_now()),
        )
        self.conn.commit()

    def mark_failed(self, url: str, error: str):
        url = canonicalize_url(url)
        self.mark_discovered(url)
        self.conn.execute(
            "UPDATE pages SET status='failed',fail_count=fail_count+1,last_error=?,last_checked_at=? WHERE url=?",
            ((error or "Unknown fetch error")[:1000], utc_now(), url),
        )
        self.conn.commit()

    def mark_rejected(self, url: str, reason: str | None = None):
        url = canonicalize_url(url)
        self.mark_discovered(url)
        self.conn.execute(
            "UPDATE pages SET status='rejected',fail_count=fail_count+1,last_checked_at=?,last_error=? WHERE url=?",
            (utc_now(), reason[:1000] if reason else None, url),
        )
        self.conn.commit()

    def upsert_experience(self, interview: Interview) -> dict:
        data = interview.model_dump(mode="json")
        url = canonicalize_url(interview.source_url)
        data["source_url"] = url
        data_json = json.dumps(data, ensure_ascii=False, sort_keys=True)
        digest, now = hashlib.sha256(data_json.encode()).hexdigest(), utc_now()
        old = self.conn.execute("SELECT content_hash FROM pages WHERE url=?", (url,)).fetchone()
        status = "created" if old is None or not old["content_hash"] else (
            "unchanged" if old["content_hash"] == digest else "updated"
        )
        self.conn.execute(
            """INSERT INTO pages(url,status,content_hash,first_seen_at,last_checked_at,last_changed_at)
            VALUES(?,'parsed',?,?,?,?)
            ON CONFLICT(url) DO UPDATE SET status='parsed',content_hash=excluded.content_hash,
            last_checked_at=excluded.last_checked_at,
            last_changed_at=CASE WHEN pages.content_hash=excluded.content_hash
                                 THEN pages.last_changed_at ELSE excluded.last_changed_at END,
            fail_count=0,last_error=NULL""",
            (url, digest, now, now, now),
        )
        self.conn.execute(
            """INSERT INTO experiences(id,url,company,company_slug,role,role_family,employment_type,
            batch,branch,date,data_json) VALUES(?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(id) DO UPDATE SET url=excluded.url,company=excluded.company,
            company_slug=excluded.company_slug,role=excluded.role,role_family=excluded.role_family,
            employment_type=excluded.employment_type,batch=excluded.batch,branch=excluded.branch,
            date=excluded.date,data_json=excluded.data_json""",
            (interview.id, url, interview.company, slugify(interview.company), interview.role,
             classify_role(interview.role), employment_type(interview.role), interview.batch,
             interview.branch, interview.date, data_json),
        )
        fts_values = (
            interview.id, interview.company, interview.role or "", " ".join(interview.technologies),
            " ".join(interview.questions),
            " ".join(f"{r.round_name} {r.description} {' '.join(r.questions)}" for r in interview.rounds),
            " ".join(interview.tips),
        )
        self.conn.execute("DELETE FROM exp_fts WHERE id=?", (interview.id,))
        self.conn.execute(
            "INSERT INTO exp_fts(id,company,role,technologies,questions,rounds,tips) VALUES(?,?,?,?,?,?,?)",
            fts_values,
        )
        self.conn.commit()
        return {"status": status, "id": interview.id, "url": url, "content_hash": digest}

    def urls_to_crawl(self, urls: set[str], company: str | None = None,
                      limit: int = 100, revisit_hours: int = 24,
                      seen_store=None) -> list[str]:
        now, requested = datetime.now(timezone.utc), slugify(company or "")
        pending = []
        for raw in urls:
            url = canonicalize_url(raw)
            self.mark_discovered(url)
            # When Redis is configured, its shared state takes precedence. Fall
            # back to this database for URLs not yet mirrored to Redis.
            page = seen_store.get(url) if seen_store is not None else None
            if page is None:
                page = self.conn.execute("SELECT * FROM pages WHERE url=?", (url,)).fetchone()
            def value(name, default=None):
                return page.get(name, default) if isinstance(page, dict) else (
                    page[name] if isinstance(page, sqlite3.Row) else getattr(page, name, default)
                )
            status, failures = value("status"), value("fail_count", 0)
            priority = 0 if requested else 99
            if not requested and status == "discovered":
                priority = 1
            elif not requested and status in {"failed", "rejected"}:
                try:
                    checked = datetime.fromisoformat(value("last_checked_at") or "")
                    if checked.tzinfo is None:
                        checked = checked.replace(tzinfo=timezone.utc)
                    retry_hours = min(24 * 7, 2 ** min(int(failures), 7))
                    priority = 2 if checked < now - timedelta(hours=retry_hours) else 99
                except ValueError:
                    priority = 2
            elif not requested and status == "parsed":
                try:
                    checked = datetime.fromisoformat(value("last_checked_at") or "")
                    if checked.tzinfo is None:
                        checked = checked.replace(tzinfo=timezone.utc)
                    priority = 3 if checked < now - timedelta(hours=revisit_hours) else 99
                except ValueError:
                    priority = 3
            if priority < 99:
                pending.append((priority, url))
        pending.sort()
        return [url for _, url in pending[:max(0, limit)]]

    def get_page(self, url: str) -> dict | None:
        row = self.conn.execute("SELECT * FROM pages WHERE url=?", (canonicalize_url(url),)).fetchone()
        return dict(row) if row else None
