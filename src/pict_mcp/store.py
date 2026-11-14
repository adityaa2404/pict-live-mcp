from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from .models import Interview


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def canonicalize_url(url: str) -> str:
    parts = urlsplit((url or "").strip())
    scheme = parts.scheme.casefold() or "https"
    host = parts.netloc.casefold()
    path = re.sub(r"/+", "/", parts.path or "/").rstrip("/")
    return urlunsplit((scheme, host, path, "", ""))


def slugify(value: str) -> str:
    return re.sub(r"-+", "-", re.sub(r"[^a-z0-9]+", "-", (value or "").casefold())).strip("-")


def classify_role(role: str | None) -> str | None:
    value = (role or "").casefold()
    if not value:
        return None
    if re.search(r"\b(qa|quality|test|testing)\b", value):
        return "qa"
    if re.search(r"\b(data|analytics|ml|machine learning|ai)\b", value):
        return "data"
    if re.search(r"\b(product|business analyst|product manager)\b", value):
        return "product"
    if re.search(r"\b(sde|software|developer|backend|frontend|full.?stack|engineer|programmer)\b", value):
        return "sde"
    return None


def employment_type(role: str | None) -> str | None:
    value = (role or "").casefold()
    if re.search(r"\b(intern|internship|trainee)\b", value):
        return "intern"
    if re.search(r"\b(full.?time|fte|graduate engineer|get)\b", value):
        return "fte"
    return None


def make_match(query: str) -> str:
    tokens = re.findall(r"\w+", (query or "").casefold())
    return " AND ".join(f'"{token}"' for token in tokens)


class Store:
    """SQLite source of truth for interview records, FTS5, and seen-state."""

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

    def mark_rejected(self, url: str):
        url = canonicalize_url(url)
        self.mark_discovered(url)
        self.conn.execute(
            "UPDATE pages SET status='rejected',fail_count=fail_count+1,last_checked_at=?,last_error=NULL WHERE url=?",
            (utc_now(), url),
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
            elif not requested and status in {"failed", "rejected"} and failures < 3:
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

    def search(self, query: str = "", company: str | None = None,
               role_family: str | None = None, batch: str | None = None,
               limit: int = 10) -> list[dict]:
        limit, match = max(1, min(int(limit), 50)), make_match(query)
        where, params = [], []
        if match:
            where.append("exp_fts MATCH ?")
            params.append(match)
        if company:
            slug = slugify(company)
            where.append("(e.company_slug=? OR e.company_slug LIKE ?)")
            params.extend((slug, slug + "%"))
        if role_family:
            where.append("e.role_family=?")
            params.append(role_family.casefold())
        if batch:
            where.append("e.batch=?")
            params.append(str(batch))
        sql = "SELECT e.id,e.url,e.company,e.role,e.batch,e.branch,e.date,e.data_json FROM experiences e"
        if match:
            sql += " JOIN exp_fts ON exp_fts.id=e.id"
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += " ORDER BY " + ("bm25(exp_fts)" if match else "e.date DESC,e.company") + " LIMIT ?"
        params.append(limit)
        items = []
        for row in self.conn.execute(sql, params).fetchall():
            data = json.loads(row["data_json"])
            items.append({
                "id": row["id"], "url": row["url"], "company": row["company"],
                "role": row["role"], "batch": row["batch"], "branch": row["branch"],
                "date": row["date"], "technologies": data.get("technologies", []),
            })
        return items

    def get_experience(self, experience_id: str | None = None, url: str | None = None) -> dict | None:
        if experience_id:
            row = self.conn.execute("SELECT data_json FROM experiences WHERE id=?", (experience_id,)).fetchone()
        elif url:
            row = self.conn.execute("SELECT data_json FROM experiences WHERE url=?", (canonicalize_url(url),)).fetchone()
        else:
            return None
        return json.loads(row["data_json"]) if row else None

    def list_companies(self, min_count: int = 1) -> list[dict]:
        rows = self.conn.execute(
            "SELECT company,company_slug,COUNT(*) AS experience_count FROM experiences "
            "GROUP BY company_slug,company ORDER BY company COLLATE NOCASE"
        ).fetchall()
        return [dict(row) for row in rows if row["experience_count"] >= max(1, min_count)]

    def experience_records(self, company: str, limit: int = 20) -> list[dict]:
        slug = slugify(company)
        rows = self.conn.execute(
            "SELECT data_json FROM experiences WHERE company_slug=? OR company_slug LIKE ? ORDER BY date DESC LIMIT ?",
            (slug, slug + "%", max(1, min(limit, 50))),
        ).fetchall()
        return [json.loads(row[0]) for row in rows]

    def page_counts(self) -> dict[str, int]:
        return {row["status"]: row["n"] for row in self.conn.execute(
            "SELECT status,COUNT(*) AS n FROM pages GROUP BY status"
        ).fetchall()}

    def data_status(self) -> dict:
        count = self.conn.execute("SELECT COUNT(*) FROM experiences").fetchone()[0]
        last = self.conn.execute("SELECT MAX(last_checked_at) FROM pages").fetchone()[0]
        return {"experience_count": count, "pages_by_status": self.page_counts(), "last_crawl_at": last}

    def company_names(self, limit: int = 5) -> list[str]:
        return [row[0] for row in self.conn.execute(
            "SELECT DISTINCT company FROM experiences ORDER BY company LIMIT ?", (limit,)
        ).fetchall()]
