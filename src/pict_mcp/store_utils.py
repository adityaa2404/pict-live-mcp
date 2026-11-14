from __future__ import annotations

import re
from datetime import datetime, timezone
from urllib.parse import urlsplit, urlunsplit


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
