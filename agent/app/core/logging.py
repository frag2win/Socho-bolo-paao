"""Structured, correlation-aware logging with secret redaction."""

from __future__ import annotations

import contextvars
import json
import logging
import re
from datetime import UTC, datetime
from typing import Any

_request_id_var: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "request_id", default=None
)
_session_id_var: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "session_id", default=None
)

_SENSITIVE_KEYS = frozenset(
    {
        "api_key",
        "api_secret",
        "authorization",
        "credentials",
        "password",
        "secret",
        "token",
        "token_json",
        "google_token_json",
        "livekit_api_key",
        "livekit_api_secret",
    }
)
_EMAIL_RE = re.compile(r"([a-zA-Z0-9_.+-])[a-zA-Z0-9_.+-]*(@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+)")


def set_correlation_ids(*, request_id: str | None = None, session_id: str | None = None) -> None:
    """Bind correlation IDs to the current async/thread context."""
    _request_id_var.set(request_id)
    _session_id_var.set(session_id)


def get_correlation_ids() -> dict[str, str | None]:
    """Return active correlation IDs."""
    return {
        "request_id": _request_id_var.get(),
        "session_id": _session_id_var.get(),
    }


def sanitize_log_data(data: dict[str, Any], *, redact: bool = True) -> dict[str, Any]:
    """Redact secrets and mask email addresses in structured log fields."""
    if not redact:
        return dict(data)
    cleaned: dict[str, Any] = {}
    for key, value in data.items():
        if key.lower() in _SENSITIVE_KEYS:
            cleaned[key] = "[REDACTED]"
        elif isinstance(value, str):
            cleaned[key] = _EMAIL_RE.sub(r"\1***\2", value)
        elif isinstance(value, dict):
            cleaned[key] = sanitize_log_data(value, redact=redact)
        else:
            cleaned[key] = value
    return cleaned


class StructuredFormatter(logging.Formatter):
    """JSON formatter that attaches timestamp and correlation IDs."""

    def __init__(self, *, redact: bool = True) -> None:
        super().__init__()
        self.redact = redact

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        corr = get_correlation_ids()
        if corr["request_id"]:
            payload["request_id"] = corr["request_id"]
        if corr["session_id"]:
            payload["session_id"] = corr["session_id"]
        extra = getattr(record, "extra_fields", None)
        if isinstance(extra, dict):
            payload.update(sanitize_log_data(extra, redact=self.redact))
        if record.exc_info:
            payload["exception_type"] = (
                record.exc_info[0].__name__ if record.exc_info[0] else "Exception"
            )
        return json.dumps(payload, default=str)


def configure_logging(*, level: str = "INFO", structured: bool = True, redact: bool = True) -> None:
    """Configure root application logging."""
    root = logging.getLogger()
    root.setLevel(getattr(logging, level.upper(), logging.INFO))
    handler = logging.StreamHandler()
    if structured:
        handler.setFormatter(StructuredFormatter(redact=redact))
    else:
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root.handlers.clear()
    root.addHandler(handler)


def get_logger(name: str) -> logging.Logger:
    """Return a named logger."""
    return logging.getLogger(name)
