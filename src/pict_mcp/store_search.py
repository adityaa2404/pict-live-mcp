from __future__ import annotations

import json
import sqlite3
from typing import Any

from pict_mcp.store_utils import canonicalize_url, make_match, slugify


class SearchMixin:
    """Read-only experience retrieval methods mixed into the Store."""

    conn: sqlite3.Connection

    def search(
        self,
        query: str = "",
        company: str | None = None,
        role_family: str | None = None,
        batch: str | None = None,
        limit: int = 10,
    ) -> list[dict[str, Any]]:
        match = make_match(query)
        where: list[str] = []
        params: list[Any] = []
        if company:
            where.append("e.company_slug = ?")
            params.append(slugify(company))
        if role_family:
            where.append("e.role_family = ?")
            params.append(role_family.casefold())
        if batch:
            where.append("e.batch = ?")
            params.append(batch)
        if match:
            where.append("exp_fts MATCH ?")
            params.append(match)
        return self._run_search(where, params, limit, bool(match), company)

    def _run_search(
        self,
        where: list[str],
        params: list[Any],
        limit: int,
        ranked: bool,
        company_fallback: str | None = None,
    ) -> list[dict[str, Any]]:
        sql = """SELECT e.id,e.url,e.company,e.role,e.batch,e.branch,e.date,e.data_json
                 FROM experiences e JOIN exp_fts ON exp_fts.id=e.id"""
        values = list(params)
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += " ORDER BY " + ("bm25(exp_fts)" if ranked else "COALESCE(e.date,'') DESC")
        sql += " LIMIT ?"
        values.append(max(1, min(limit, 50)))
        rows = self.conn.execute(sql, values).fetchall()

        if not rows and company_fallback:
            clauses = ["e.company_slug LIKE ?"]
            fallback_values: list[Any] = [slugify(company_fallback) + "%"]
            for clause, value in zip(where, params):
                if not clause.startswith("e.company_slug"):
                    clauses.append(clause)
                    fallback_values.append(value)
            sql = """SELECT e.id,e.url,e.company,e.role,e.batch,e.branch,e.date,e.data_json
                     FROM experiences e JOIN exp_fts ON exp_fts.id=e.id
                     WHERE """ + " AND ".join(clauses)
            sql += " ORDER BY " + ("bm25(exp_fts)" if ranked else "COALESCE(e.date,'') DESC")
            sql += " LIMIT ?"
            fallback_values.append(max(1, min(limit, 50)))
            rows = self.conn.execute(sql, fallback_values).fetchall()

        result = []
        for row in rows:
            data = json.loads(row["data_json"])
            result.append({
                "id": row["id"], "url": row["url"], "company": row["company"],
                "role": row["role"], "batch": row["batch"], "branch": row["branch"],
                "date": row["date"], "technologies": data.get("technologies", []),
            })
        return result

    def get_experience(
        self,
        experience_id: str | None = None,
        url: str | None = None,
    ) -> dict[str, Any] | None:
        if not experience_id and not url:
            return None
        if experience_id:
            row = self.conn.execute(
                "SELECT data_json FROM experiences WHERE id=?", (experience_id,)
            ).fetchone()
        else:
            row = self.conn.execute(
                "SELECT data_json FROM experiences WHERE url=?",
                (canonicalize_url(url or ""),),
            ).fetchone()
        return json.loads(row["data_json"]) if row else None

    def list_companies(self, min_count: int = 1, limit: int = 100) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            """SELECT company, company_slug, COUNT(*) AS count
               FROM experiences GROUP BY company_slug,company
               HAVING COUNT(*) >= ? ORDER BY count DESC, company LIMIT ?""",
            (max(1, min_count), max(1, min(limit, 200))),
        ).fetchall()
        return [dict(row) for row in rows]
