"""Unit tests for core config, errors, logging, contracts, and SQLite database."""

from __future__ import annotations

import pytest
from pydantic import ValidationError as PydanticValidationError

from app.contracts.common import ToolResult
from app.contracts.context import RequestContext
from app.core.config import AppSettings, Settings
from app.core.errors import ErrorCode
from app.core.exceptions import ConfigurationError, ExternalServiceTimeoutError
from app.core.logging import sanitize_log_data
from app.infrastructure.database.sqlite import Migration, SQLiteDatabase


def test_tool_result_enforces_valid_envelope():
    ok_res = ToolResult.success({"id": "1"})
    assert ok_res.ok is True
    assert ok_res.error is None

    err_res = ToolResult.failure(ErrorCode.VALIDATION_ERROR, "Bad input")
    assert err_res.ok is False
    assert err_res.error is not None
    assert err_res.error.retryable is False

    with pytest.raises(PydanticValidationError):
        ToolResult(ok=True, error={"code": ErrorCode.INTERNAL_ERROR, "message": "x"})  # type: ignore[arg-type]

    with pytest.raises(PydanticValidationError):
        ToolResult(ok=False)


def test_tool_result_from_exception_hides_raw_trace():
    raw_exc = RuntimeError("secret database password=12345")
    res = ToolResult.from_exception(raw_exc)
    assert res.ok is False
    assert res.error is not None
    assert res.error.code == ErrorCode.INTERNAL_ERROR
    assert "12345" not in res.error.message

    timeout_res = ToolResult.from_exception(ExternalServiceTimeoutError("Timed out"))
    assert timeout_res.error is not None
    assert timeout_res.error.code == ErrorCode.EXTERNAL_SERVICE_TIMEOUT
    assert timeout_res.error.retryable is True


def test_request_context_caller_id_does_not_imply_verified():
    ctx = RequestContext(request_id="r1", caller_id="caller-123")
    assert ctx.caller_id == "caller-123"
    assert ctx.is_verified is False

    verified = RequestContext(
        request_id="r2", caller_id="caller-123", verification_status="verified"
    )
    assert verified.is_verified is True


def test_production_settings_require_livekit_secrets():
    prod = Settings(app=AppSettings(env="production"))
    with pytest.raises(ConfigurationError) as exc_info:
        prod.validate_production_secrets()
    assert "LIVEKIT_URL" in str(exc_info.value)


def test_sanitize_log_data_redacts_secrets_and_emails():
    cleaned = sanitize_log_data(
        {
            "api_key": "super-secret",
            "email": "alice@example.com",
            "nested": {"token": "abc"},
        }
    )
    assert cleaned["api_key"] == "[REDACTED]"
    assert cleaned["nested"]["token"] == "[REDACTED]"
    assert "alice@example.com" not in cleaned["email"]


def test_sqlite_migrations_and_transaction_rollback(sqlite_db: SQLiteDatabase):
    migrations = [
        Migration(
            version="001_test",
            description="Create sample table",
            sql="CREATE TABLE items (id INTEGER PRIMARY KEY, name TEXT NOT NULL);",
        )
    ]
    assert sqlite_db.apply_migrations(migrations) == ["001_test"]
    assert sqlite_db.apply_migrations(migrations) == []

    with pytest.raises(RuntimeError):
        with sqlite_db.transaction() as conn:
            conn.execute("INSERT INTO items (name) VALUES ('rolled-back')")
            raise RuntimeError("abort")

    with sqlite_db.connection() as conn:
        rows = conn.execute("SELECT name FROM items").fetchall()
        assert rows == []
