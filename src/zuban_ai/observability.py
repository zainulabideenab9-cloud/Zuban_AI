"""Safe request tracing and structured JSON logging helpers."""
from __future__ import annotations

import json
import logging
import re
import uuid
from datetime import datetime, timezone
from typing import Any

TRACE_HEADER = "X-Request-ID"
_TRACE_RE = re.compile(r"^[A-Za-z0-9._-]{1,128}$")
_SENSITIVE_KEYS = {
    "authorization", "cookie", "set-cookie", "secret", "token", "signature",
    "x-hub-signature-256", "phone", "phone_number", "sender_id", "message",
    "message_body", "body", "text", "api_key", "password", "recipient", "to",
    "phone_number_id", "business_account_id",
}


def get_trace_id(candidate: str | None = None) -> str:
    """Accept only a short opaque request ID; otherwise create a UUID."""
    if candidate and _TRACE_RE.fullmatch(candidate):
        return candidate
    return str(uuid.uuid4())


def _safe_fields(fields: dict[str, Any]) -> dict[str, Any]:
    """Allow safe scalar metadata only; drop sensitive and complex values."""
    safe: dict[str, Any] = {}
    for key, value in fields.items():
        normalized = key.lower().replace("-", "_")
        if normalized in _SENSITIVE_KEYS or any(
            marker in normalized for marker in ("secret", "token", "signature", "phone", "message", "sender", "recipient")
        ):
            continue
        if isinstance(value, (str, int, float, bool)) or value is None:
            safe[key] = value
    return safe


class JsonFormatter(logging.Formatter):
    """Emit one JSON object per record without serializing arbitrary extras."""

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "event": record.getMessage(),
        }
        extra = getattr(record, "structured_fields", None)
        if isinstance(extra, dict):
            payload.update(_safe_fields(extra))
        return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


def log_event(logger: logging.Logger, level: int, event: str, **fields: Any) -> None:
    """Log safe structured metadata; never pass request contents or headers."""
    logger.log(level, event, extra={"structured_fields": _safe_fields(fields)})
