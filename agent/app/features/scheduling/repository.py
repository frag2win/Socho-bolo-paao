"""SQLite-backed repository owned exclusively by the scheduling feature."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from app.infrastructure.database.sqlite import Migration, SQLiteDatabase

SCHEDULING_MIGRATIONS: list[Migration] = [
    Migration(
        version="scheduling_001_init",
        description="Create scheduling_bookings table for idempotency and audit records",
        sql="""
        CREATE TABLE IF NOT EXISTS scheduling_bookings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            request_id TEXT NOT NULL UNIQUE,
            event_id TEXT NOT NULL,
            caller_name TEXT NOT NULL,
            purpose TEXT NOT NULL,
            start_at TEXT NOT NULL,
            end_at TEXT NOT NULL,
            attendee_email TEXT,
            created_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_scheduling_bookings_start_at
            ON scheduling_bookings (start_at);
        """,
    )
]


class SQLiteSchedulingRepository:
    """Persists scheduling booking records in scheduling-owned SQLite tables."""

    def __init__(self, db: SQLiteDatabase) -> None:
        self._db = db

    def initialize(self) -> None:
        """Apply scheduling feature migrations."""
        self._db.apply_migrations(SCHEDULING_MIGRATIONS)

    def get_by_request_id(self, request_id: str) -> dict[str, Any] | None:
        with self._db.connection() as conn:
            row = conn.execute(
                """
                SELECT request_id, event_id, caller_name, purpose, start_at, end_at, attendee_email, created_at
                FROM scheduling_bookings
                WHERE request_id = ?
                """,
                (request_id,),
            ).fetchone()
            return dict(row) if row is not None else None

    def record_booking(
        self,
        *,
        request_id: str,
        event_id: str,
        caller_name: str,
        purpose: str,
        start_at: datetime,
        end_at: datetime,
        attendee_email: str | None,
    ) -> None:
        if start_at.tzinfo is None or end_at.tzinfo is None:
            raise ValueError("start_at and end_at must be timezone-aware datetimes.")
        created_at = datetime.now(UTC).isoformat()
        with self._db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO scheduling_bookings (
                    request_id, event_id, caller_name, purpose, start_at, end_at, attendee_email, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    request_id,
                    event_id,
                    caller_name,
                    purpose,
                    start_at.isoformat(),
                    end_at.isoformat(),
                    attendee_email,
                    created_at,
                ),
            )
