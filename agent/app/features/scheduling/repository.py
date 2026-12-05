"""SQLite-backed repository owned exclusively by the scheduling feature."""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime
from typing import Any

from app.core.config import get_default_provider
from app.core.exceptions import ResourceConflictError, ResourceNotFoundError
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
    ),
    Migration(
        version="scheduling_002_lifecycle_and_constraints",
        description="Add booking_id, idempotency_key, caller_id, status, and active slot uniqueness",
        sql="""
        ALTER TABLE scheduling_bookings ADD COLUMN booking_id TEXT;
        ALTER TABLE scheduling_bookings ADD COLUMN idempotency_key TEXT;
        ALTER TABLE scheduling_bookings ADD COLUMN caller_id TEXT;
        ALTER TABLE scheduling_bookings ADD COLUMN status TEXT NOT NULL DEFAULT 'confirmed';
        ALTER TABLE scheduling_bookings ADD COLUMN cancel_reason TEXT;
        ALTER TABLE scheduling_bookings ADD COLUMN updated_at TEXT;
        CREATE UNIQUE INDEX IF NOT EXISTS idx_scheduling_bookings_booking_id
            ON scheduling_bookings (booking_id);
        CREATE UNIQUE INDEX IF NOT EXISTS idx_scheduling_bookings_idempotency
            ON scheduling_bookings (idempotency_key);
        CREATE UNIQUE INDEX IF NOT EXISTS idx_scheduling_bookings_active_slot
            ON scheduling_bookings (start_at, end_at)
            WHERE status = 'confirmed';
        CREATE INDEX IF NOT EXISTS idx_scheduling_bookings_caller_id
            ON scheduling_bookings (caller_id);
        """,
    ),
    Migration(
        version="scheduling_003_provider",
        description="Add provider column to scheduling_bookings",
        sql="""
        ALTER TABLE scheduling_bookings ADD COLUMN provider TEXT NOT NULL DEFAULT 'Dr. Anil Sharma';
        """,
    ),
    Migration(
        version="scheduling_004_provider_slot_and_caller_norm",
        description="Scope active slot uniqueness to provider and index normalized caller_id",
        sql="""
        ALTER TABLE scheduling_bookings ADD COLUMN caller_id_norm TEXT;
        DROP INDEX IF EXISTS idx_scheduling_bookings_active_slot;
        CREATE UNIQUE INDEX IF NOT EXISTS idx_scheduling_bookings_active_slot
            ON scheduling_bookings (provider, start_at, end_at)
            WHERE status = 'confirmed';
        CREATE INDEX IF NOT EXISTS idx_scheduling_bookings_caller_id_norm
            ON scheduling_bookings (caller_id_norm);
        """,
    ),
]

_BOOKING_COLUMNS = (
    "booking_id, idempotency_key, request_id, event_id, caller_id, caller_id_norm, "
    "caller_name, provider, purpose, start_at, end_at, attendee_email, status, "
    "cancel_reason, created_at, updated_at"
)


def normalize_caller_id(value: str) -> str:
    """Normalize phone numbers (last 10 digits) or emails for consistent lookup/ownership."""
    cleaned = value.strip().lower().replace(" ", "").replace("-", "").lstrip("+")
    if cleaned.isdigit() and len(cleaned) >= 10:
        return cleaned[-10:]
    return cleaned


class SQLiteSchedulingRepository:
    """Persists scheduling booking records in scheduling-owned SQLite tables."""

    def __init__(self, db: SQLiteDatabase) -> None:
        self._db = db

    def initialize(self) -> None:
        """Apply scheduling feature migrations."""
        self._db.apply_migrations(SCHEDULING_MIGRATIONS)

    def get_by_idempotency_key(self, idempotency_key: str) -> dict[str, Any] | None:
        with self._db.connection() as conn:
            row = conn.execute(
                f"SELECT {_BOOKING_COLUMNS} FROM scheduling_bookings WHERE idempotency_key = ?",
                (idempotency_key,),
            ).fetchone()
            return dict(row) if row is not None else None

    def get_by_booking_id(self, booking_id: str) -> dict[str, Any] | None:
        with self._db.connection() as conn:
            row = conn.execute(
                f"SELECT {_BOOKING_COLUMNS} FROM scheduling_bookings WHERE booking_id = ?",
                (booking_id,),
            ).fetchone()
            return dict(row) if row is not None else None

    def list_bookings_for_caller(
        self, caller_id: str, *, status: str | None = None
    ) -> list[dict[str, Any]]:
        norm = normalize_caller_id(caller_id)
        email_norm = caller_id.strip().lower()
        with self._db.connection() as conn:
            if status is not None:
                rows = conn.execute(
                    f"""
                    SELECT {_BOOKING_COLUMNS}
                    FROM scheduling_bookings
                    WHERE (caller_id_norm = ? OR caller_id = ? OR LOWER(attendee_email) = ?) AND status = ?
                    ORDER BY start_at ASC
                    """,
                    (norm, caller_id, email_norm, status),
                ).fetchall()
            else:
                rows = conn.execute(
                    f"""
                    SELECT {_BOOKING_COLUMNS}
                    FROM scheduling_bookings
                    WHERE caller_id_norm = ? OR caller_id = ? OR LOWER(attendee_email) = ?
                    ORDER BY start_at ASC
                    """,
                    (norm, caller_id, email_norm),
                ).fetchall()
            return [dict(r) for r in rows]

    def busy_intervals(
        self, start: datetime, end: datetime, *, provider: str | None = None
    ) -> list[tuple[datetime, datetime]]:
        with self._db.connection() as conn:
            if provider is not None:
                rows = conn.execute(
                    """
                    SELECT start_at, end_at
                    FROM scheduling_bookings
                    WHERE status = 'confirmed' AND provider = ? AND start_at < ? AND end_at > ?
                    """,
                    (provider, end.isoformat(), start.isoformat()),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT start_at, end_at
                    FROM scheduling_bookings
                    WHERE status = 'confirmed' AND start_at < ? AND end_at > ?
                    """,
                    (end.isoformat(), start.isoformat()),
                ).fetchall()
            return [
                (datetime.fromisoformat(r["start_at"]), datetime.fromisoformat(r["end_at"]))
                for r in rows
            ]

    def record_booking(
        self,
        *,
        booking_id: str,
        idempotency_key: str,
        request_id: str,
        event_id: str,
        caller_id: str | None,
        caller_name: str,
        provider: str | None = None,
        purpose: str,
        start_at: datetime,
        end_at: datetime,
        attendee_email: str | None,
    ) -> dict[str, Any]:
        if start_at.tzinfo is None or end_at.tzinfo is None:
            raise ValueError("start_at and end_at must be timezone-aware datetimes.")
        provider = provider or get_default_provider()
        now_iso = datetime.now(UTC).isoformat()
        start_iso = start_at.isoformat()
        end_iso = end_at.isoformat()

        with self._db.transaction() as conn:
            existing = conn.execute(
                f"SELECT {_BOOKING_COLUMNS} FROM scheduling_bookings WHERE idempotency_key = ?",
                (idempotency_key,),
            ).fetchone()
            if existing is not None:
                data = dict(existing)
                data["_duplicate"] = True
                return data

            overlap = conn.execute(
                """
                SELECT 1
                FROM scheduling_bookings
                WHERE status = 'confirmed' AND provider = ? AND start_at < ? AND end_at > ?
                LIMIT 1
                """,
                (provider, end_iso, start_iso),
            ).fetchone()
            if overlap is not None:
                raise ResourceConflictError("That time slot is already booked.")

            caller_norm = normalize_caller_id(caller_id) if caller_id else None
            try:
                conn.execute(
                    """
                    INSERT INTO scheduling_bookings (
                        booking_id, idempotency_key, request_id, event_id, caller_id, caller_id_norm,
                        caller_name, provider, purpose, start_at, end_at, attendee_email,
                        status, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'confirmed', ?, ?)
                    """,
                    (
                        booking_id,
                        idempotency_key,
                        request_id,
                        event_id,
                        caller_id,
                        caller_norm,
                        caller_name,
                        provider,
                        purpose,
                        start_iso,
                        end_iso,
                        attendee_email,
                        now_iso,
                        now_iso,
                    ),
                )
            except sqlite3.IntegrityError as exc:
                existing_after = conn.execute(
                    f"SELECT {_BOOKING_COLUMNS} FROM scheduling_bookings WHERE idempotency_key = ?",
                    (idempotency_key,),
                ).fetchone()
                if existing_after is not None:
                    data = dict(existing_after)
                    data["_duplicate"] = True
                    return data
                raise ResourceConflictError("That time slot is already booked.") from exc

            row = conn.execute(
                f"SELECT {_BOOKING_COLUMNS} FROM scheduling_bookings WHERE booking_id = ?",
                (booking_id,),
            ).fetchone()
            assert row is not None
            data = dict(row)
            data["_duplicate"] = False
            return data

    def reschedule_booking(
        self,
        *,
        booking_id: str,
        new_start_at: datetime,
        new_end_at: datetime,
    ) -> dict[str, Any]:
        if new_start_at.tzinfo is None or new_end_at.tzinfo is None:
            raise ValueError("new_start_at and new_end_at must be timezone-aware datetimes.")
        now_iso = datetime.now(UTC).isoformat()
        start_iso = new_start_at.isoformat()
        end_iso = new_end_at.isoformat()

        with self._db.transaction() as conn:
            current = conn.execute(
                f"SELECT {_BOOKING_COLUMNS} FROM scheduling_bookings WHERE booking_id = ?",
                (booking_id,),
            ).fetchone()
            if current is None:
                raise ResourceNotFoundError(f"Booking '{booking_id}' was not found.")
            if current["status"] == "cancelled":
                raise ResourceConflictError("Cancelled bookings cannot be rescheduled.")

            cur_provider = (
                current["provider"] if "provider" in current.keys() else get_default_provider()
            )
            overlap = conn.execute(
                """
                SELECT 1
                FROM scheduling_bookings
                WHERE status = 'confirmed'
                  AND booking_id != ?
                  AND provider = ?
                  AND start_at < ?
                  AND end_at > ?
                LIMIT 1
                """,
                (booking_id, cur_provider, end_iso, start_iso),
            ).fetchone()
            if overlap is not None:
                raise ResourceConflictError("The requested new time slot is already booked.")

            try:
                conn.execute(
                    """
                    UPDATE scheduling_bookings
                    SET start_at = ?, end_at = ?, updated_at = ?
                    WHERE booking_id = ?
                    """,
                    (start_iso, end_iso, now_iso, booking_id),
                )
            except sqlite3.IntegrityError as exc:
                raise ResourceConflictError(
                    "The requested new time slot is already booked."
                ) from exc

            updated = conn.execute(
                f"SELECT {_BOOKING_COLUMNS} FROM scheduling_bookings WHERE booking_id = ?",
                (booking_id,),
            ).fetchone()
            assert updated is not None
            return dict(updated)

    def cancel_booking(
        self,
        *,
        booking_id: str,
        reason: str | None = None,
    ) -> dict[str, Any]:
        now_iso = datetime.now(UTC).isoformat()
        with self._db.transaction() as conn:
            current = conn.execute(
                f"SELECT {_BOOKING_COLUMNS} FROM scheduling_bookings WHERE booking_id = ?",
                (booking_id,),
            ).fetchone()
            if current is None:
                raise ResourceNotFoundError(f"Booking '{booking_id}' was not found.")
            if current["status"] == "cancelled":
                data = dict(current)
                data["_already_cancelled"] = True
                return data

            conn.execute(
                """
                UPDATE scheduling_bookings
                SET status = 'cancelled', cancel_reason = ?, updated_at = ?
                WHERE booking_id = ?
                """,
                (reason, now_iso, booking_id),
            )
            updated = conn.execute(
                f"SELECT {_BOOKING_COLUMNS} FROM scheduling_bookings WHERE booking_id = ?",
                (booking_id,),
            ).fetchone()
            assert updated is not None
            data = dict(updated)
            data["_already_cancelled"] = False
            return data
