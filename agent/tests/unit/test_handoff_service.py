"""Unit tests for SQLite-backed handoff persistence."""

from __future__ import annotations

import sqlite3
from datetime import datetime

import pytest

from app.contracts.context import RequestContext
from app.contracts.handoff import HandoffRequest, HandoffService
from app.core.errors import ErrorCode
from app.features.handoff import SQLiteHandoffService, UnconfiguredHandoffService
from app.features.handoff.repository import SQLiteHandoffRepository
from app.infrastructure.database.sqlite import SQLiteDatabase


def test_handoff_request_is_persisted(sqlite_db: SQLiteDatabase, unverified_ctx: RequestContext):
    repository = SQLiteHandoffRepository(sqlite_db)
    repository.initialize()
    service = SQLiteHandoffService(repository)
    assert isinstance(service, HandoffService)
    request = HandoffRequest(
        reason="Billing question",
        summary="Caller needs an invoice copy.",
        priority="high",
        callback_contact="+15550101",
    )

    result = service.request_handoff(unverified_ctx, request)

    assert result.ok is True
    assert result.data is not None
    assert result.data["ticket_id"] == "handoff-1"
    assert result.data["status"] == "queued"
    assert result.data["human_online"] is False
    assert "offline" in result.data["message"].lower()
    with sqlite_db.connection() as conn:
        row = conn.execute(
            "SELECT * FROM handoff_requests WHERE request_id = ?",
            (unverified_ctx.request_id,),
        ).fetchone()

    assert row is not None
    assert row["session_id"] == unverified_ctx.session_id
    assert row["caller_id"] == unverified_ctx.caller_id
    assert row["reason"] == request.reason
    assert row["summary"] == request.summary
    assert row["priority"] == "high"
    assert row["callback_contact"] == request.callback_contact
    assert row["status"] == "queued"
    assert datetime.fromisoformat(row["created_at"]).tzinfo is not None


def test_optional_fields_and_default_priority_are_persisted(sqlite_db: SQLiteDatabase):
    ctx = RequestContext(request_id="req-no-optional-fields")
    request = HandoffRequest(reason="Need assistance", summary="Caller requested a person.")
    repository = SQLiteHandoffRepository(sqlite_db)
    repository.initialize()
    service = SQLiteHandoffService(repository)

    result = service.request_handoff(ctx, request)

    assert result.ok is True
    with sqlite_db.connection() as conn:
        row = conn.execute(
            "SELECT session_id, caller_id, priority, callback_contact "
            "FROM handoff_requests WHERE request_id = ?",
            (ctx.request_id,),
        ).fetchone()

    assert row is not None
    assert row["session_id"] is None
    assert row["caller_id"] is None
    assert row["priority"] == "normal"
    assert row["callback_contact"] is None


def test_repository_initialization_is_safe_to_repeat(sqlite_db: SQLiteDatabase):
    repository = SQLiteHandoffRepository(sqlite_db)

    repository.initialize()
    repository.initialize()

    with sqlite_db.connection() as conn:
        migration_count = conn.execute(
            "SELECT COUNT(*) FROM schema_migrations WHERE version = 'handoff_001_init'"
        ).fetchone()[0]
        table_count = conn.execute(
            "SELECT COUNT(*) FROM sqlite_master WHERE type = 'table' AND name = 'handoff_requests'"
        ).fetchone()[0]

    assert migration_count == 1
    assert table_count == 1


def test_service_returns_safe_failure_when_database_write_fails(
    sqlite_db: SQLiteDatabase,
    unverified_ctx: RequestContext,
    monkeypatch: pytest.MonkeyPatch,
):
    repository = SQLiteHandoffRepository(sqlite_db)
    repository.initialize()
    service = SQLiteHandoffService(repository)

    def fail_write(ctx: RequestContext, request: HandoffRequest) -> int:
        raise sqlite3.OperationalError("sensitive database detail")

    monkeypatch.setattr(repository, "create_request", fail_write)

    result = service.request_handoff(
        unverified_ctx,
        HandoffRequest(reason="Billing question", summary="Caller needs an invoice copy."),
    )

    assert result.ok is False
    assert result.error is not None
    assert result.error.code == ErrorCode.INTERNAL_ERROR
    assert "sensitive database detail" not in result.error.message


def test_unconfigured_handoff_service_keeps_existing_unavailable_response(
    unverified_ctx: RequestContext,
):
    result = UnconfiguredHandoffService().request_handoff(
        unverified_ctx,
        HandoffRequest(reason="Billing question", summary="Caller needs an invoice copy."),
    )

    assert result.ok is False
    assert result.error is not None
    assert result.error.code == ErrorCode.EXTERNAL_SERVICE_UNAVAILABLE
    assert result.error.message == "Human handoff routing is not configured yet."
    assert result.error.retryable is False


def test_handoff_persists_after_reopening_file_backed_database(tmp_path):
    db_path = tmp_path / "handoff.db"
    first_db = SQLiteDatabase(db_path)
    first_repository = SQLiteHandoffRepository(first_db)
    first_repository.initialize()
    result = SQLiteHandoffService(first_repository).request_handoff(
        RequestContext(request_id="req-persistent"),
        HandoffRequest(reason="Billing question", summary="Caller needs an invoice copy."),
    )
    first_db.close()

    assert result.ok is True
    reopened_db = SQLiteDatabase(db_path)
    try:
        reopened_repository = SQLiteHandoffRepository(reopened_db)
        reopened_repository.initialize()
        with reopened_db.connection() as conn:
            row = conn.execute(
                "SELECT reason, summary FROM handoff_requests WHERE request_id = ?",
                ("req-persistent",),
            ).fetchone()
        assert row is not None
        assert row["reason"] == "Billing question"
        assert row["summary"] == "Caller needs an invoice copy."
    finally:
        reopened_db.close()
