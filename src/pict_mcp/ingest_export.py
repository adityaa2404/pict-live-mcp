from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from .models import Interview

_EMAIL_RE = re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.IGNORECASE)
_INDIAN_PHONE_RE = re.compile(r"(?<!\d)(?:\+?91[\s-]?)?[6-9]\d{9}(?!\d)")


def _redact(value: Any) -> Any:
    if isinstance(value, str):
        value = _EMAIL_RE.sub("[redacted-email]", value)
        return _INDIAN_PHONE_RE.sub("[redacted-phone]", value)
    if isinstance(value, list):
        return [_redact(item) for item in value]
    if isinstance(value, dict):
        return {key: _redact(item) for key, item in value.items()}
    return value


def import_jsonl(store, path: str | Path, *, max_line_bytes: int = 2_000_000) -> dict[str, Any]:
    """Validate and idempotently import an owner-provided JSONL export.

    Each line must be one Interview-shaped JSON object. Records are committed
    independently so an interrupted import can be safely rerun.
    """
    source = Path(path).expanduser()
    if not source.is_file():
        raise FileNotFoundError(f"Export file does not exist: {source}")

    counts = {"created": 0, "updated": 0, "unchanged": 0}
    errors: list[dict[str, Any]] = []
    processed = 0
    with source.open("rb") as handle:
        for line_number, raw_line in enumerate(handle, start=1):
            if not raw_line.strip():
                continue
            processed += 1
            if len(raw_line) > max_line_bytes:
                errors.append({"line": line_number, "error": "line_too_large"})
                continue
            try:
                payload = json.loads(raw_line)
                if not isinstance(payload, dict):
                    raise ValueError("record_must_be_a_json_object")
                payload.pop("comments", None)
                interview = Interview.model_validate(_redact(payload))
                outcome = store.upsert_experience(interview)
                status = outcome.get("status")
                if status not in counts:
                    raise ValueError("store_returned_unknown_status")
                counts[status] += 1
            except (json.JSONDecodeError, ValidationError, ValueError, TypeError) as exc:
                errors.append({"line": line_number, "error": type(exc).__name__})

    return {
        "source_file": source.name,
        "processed": processed,
        **counts,
        "failed": len(errors),
        "errors": errors[:100],
        "truncated_errors": len(errors) > 100,
    }
