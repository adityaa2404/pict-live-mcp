from __future__ import annotations

import json

from .store_utils import canonicalize_url, make_match, slugify


class StoreQueries:
    """Read-side search and company analytics queries over the Store connection."""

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

    def count_experiences(self, company: str) -> int:
        """Return the total number of stored experiences matching a company name."""
        slug = slugify(company)
        row = self.conn.execute(
            "SELECT COUNT(*) FROM experiences WHERE company_slug=? OR company_slug LIKE ?",
            (slug, slug + "%"),
        ).fetchone()
        return int(row[0])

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
