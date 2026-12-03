"""SQLite persistence for human handoff requests."""

from __future__ import annotations

from datetime import UTC, datetime

from app.contracts.context import RequestContext
from app.contracts.handoff import HandoffRequest
from app.infrastructure.database.sqlite import Migration, SQLiteDatabase

HANDOFF_MIGRATIONS = [
    Migration(
        version="handoff_001_init",
        description="Create handoff_requests table",
        sql="""
        CREATE TABLE IF NOT EXISTS handoff_requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            request_id TEXT NOT NULL,
            session_id TEXT,
            caller_id TEXT,
            reason TEXT NOT NULL,
            summary TEXT NOT NULL,
            priority TEXT NOT NULL CHECK (priority IN ('low', 'normal', 'high', 'urgent')),
            callback_contact TEXT,
            status TEXT NOT NULL DEFAULT 'queued',
            created_at TEXT NOT NULL
        );
        """,
    )
]


class SQLiteHandoffRepository:
    """Stores handoff requests in a handoff-owned SQLite table."""

    def __init__(self, db: SQLiteDatabase) -> None:
        self._db = db

    def initialize(self) -> None:
        """Apply handoff feature migrations."""
        self._db.apply_migrations(HANDOFF_MIGRATIONS)

    def create_request(self, ctx: RequestContext, request: HandoffRequest) -> int:
        """Insert a handoff request and return its database ID."""
        created_at = datetime.now(UTC).isoformat()
        with self._db.transaction() as conn:
            cursor = conn.execute(
                """
                INSERT INTO handoff_requests (
                    request_id,
                    session_id,
                    caller_id,
                    reason,
                    summary,
                    priority,
                    callback_contact,
                    created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    ctx.request_id,
                    ctx.session_id,
                    ctx.caller_id,
                    request.reason,
                    request.summary,
                    request.priority,
                    request.callback_contact,
                    created_at,
                ),
            )
            if cursor.lastrowid is None:
                raise RuntimeError("SQLite did not return the handoff request ID.")
            return cursor.lastrowid
