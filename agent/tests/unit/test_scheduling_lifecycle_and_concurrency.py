"""Unit and concurrency tests for scheduling lifecycle, authz, and SQLite locking."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from app.contracts.context import RequestContext
from app.contracts.scheduling import (
    BookAppointmentRequest,
    CancelAppointmentRequest,
    CheckAvailabilityRequest,
    ListBookingsRequest,
    RescheduleAppointmentRequest,
)
from app.core.errors import ErrorCode
from app.features.scheduling.repository import SQLiteSchedulingRepository
from app.features.scheduling.service import DefaultSchedulingService
from app.infrastructure.database.sqlite import SQLiteDatabase

TZ = ZoneInfo("America/New_York")
FIXED_NOW = datetime(2026, 10, 26, 8, 0, tzinfo=TZ)


def _sqlite_service(db_path: Path | str) -> tuple[DefaultSchedulingService, SQLiteDatabase]:
    db = SQLiteDatabase(db_path, busy_timeout_ms=5000)
    repo = SQLiteSchedulingRepository(db)
    repo.initialize()
    svc = DefaultSchedulingService(
        calendar=None,
        tz=TZ,
        repository=repo,
        now_fn=lambda _: FIXED_NOW,
    )
    return svc, db


def test_lifecycle_create_list_reschedule_cancel_without_calendar(
    tmp_path: Path, verified_ctx: RequestContext
):
    svc, db = _sqlite_service(tmp_path / "lifecycle.db")
    try:
        booked = svc.book_appointment(
            verified_ctx,
            BookAppointmentRequest(
                name="Shubham",
                date="2026-10-27",
                time="10:00",
                purpose="Dental checkup",
                confirmed=True,
                idempotency_key="idem-life-1",
            ),
        )
        assert booked.ok is True
        assert booked.data is not None
        booking_id = booked.data["booking_id"]

        listed = svc.list_bookings(verified_ctx, ListBookingsRequest(status="confirmed"))
        assert listed.ok is True
        assert listed.data is not None
        assert listed.data["count"] == 1
        assert listed.data["bookings"][0]["booking_id"] == booking_id

        rescheduled = svc.reschedule_appointment(
            verified_ctx,
            RescheduleAppointmentRequest(
                booking_id=booking_id,
                new_date="2026-10-27",
                new_time="14:00",
                confirmed=True,
            ),
        )
        assert rescheduled.ok is True

        # Original 10:00 slot is now free
        old_slot = svc.check_availability(
            verified_ctx, CheckAvailabilityRequest(date="2026-10-27", time="10:00")
        )
        assert old_slot.ok is True
        assert old_slot.data is not None and old_slot.data["available"] is True

        cancelled = svc.cancel_appointment(
            verified_ctx,
            CancelAppointmentRequest(
                booking_id=booking_id,
                reason="Caller requested cancellation",
                confirmed=True,
            ),
        )
        assert cancelled.ok is True
        assert cancelled.data is not None and cancelled.data["status"] == "cancelled"

        # 14:00 slot is free again after cancellation
        freed_slot = svc.check_availability(
            verified_ctx, CheckAvailabilityRequest(date="2026-10-27", time="14:00")
        )
        assert freed_slot.ok is True
        assert freed_slot.data is not None and freed_slot.data["available"] is True

        # Cancelled booking cannot be rescheduled
        resched_cancelled = svc.reschedule_appointment(
            verified_ctx,
            RescheduleAppointmentRequest(
                booking_id=booking_id,
                new_date="2026-10-28",
                new_time="11:00",
                confirmed=True,
            ),
        )
        assert resched_cancelled.ok is False
        assert resched_cancelled.error is not None
        assert resched_cancelled.error.code == ErrorCode.RESOURCE_CONFLICT
    finally:
        db.close()


def test_authorization_requires_verified_caller_and_ownership(
    tmp_path: Path,
    unverified_ctx: RequestContext,
    verified_ctx: RequestContext,
):
    svc, db = _sqlite_service(tmp_path / "authz.db")
    try:
        booked = svc.book_appointment(
            verified_ctx,
            BookAppointmentRequest(
                name="Owner",
                date="2026-10-27",
                time="11:00",
                purpose="Consultation",
                confirmed=True,
            ),
        )
        assert booked.ok is True and booked.data is not None
        booking_id = booked.data["booking_id"]

        # Unverified caller (even with caller_id set) is rejected
        for result in (
            svc.list_bookings(unverified_ctx, ListBookingsRequest()),
            svc.reschedule_appointment(
                unverified_ctx,
                RescheduleAppointmentRequest(
                    booking_id=booking_id,
                    new_date="2026-10-28",
                    new_time="11:00",
                    confirmed=True,
                ),
            ),
            svc.cancel_appointment(
                unverified_ctx,
                CancelAppointmentRequest(booking_id=booking_id, confirmed=True),
            ),
        ):
            assert result.ok is False
            assert result.error is not None
            assert result.error.code == ErrorCode.AUTHENTICATION_REQUIRED

        # Different verified caller cannot modify another caller's booking
        other_verified = RequestContext(
            request_id="req-other",
            session_id="sess-2",
            caller_id="+15559999",
            verification_status="verified",
        )
        resched_other = svc.reschedule_appointment(
            other_verified,
            RescheduleAppointmentRequest(
                booking_id=booking_id,
                new_date="2026-10-28",
                new_time="11:00",
                confirmed=True,
            ),
        )
        assert resched_other.ok is False
        assert resched_other.error is not None
        assert resched_other.error.code == ErrorCode.AUTHORIZATION_DENIED

        cancel_other = svc.cancel_appointment(
            other_verified,
            CancelAppointmentRequest(booking_id=booking_id, confirmed=True),
        )
        assert cancel_other.ok is False
        assert cancel_other.error is not None
        assert cancel_other.error.code == ErrorCode.AUTHORIZATION_DENIED
    finally:
        db.close()


def test_concurrent_booking_prevents_double_booking(tmp_path: Path):
    svc, db = _sqlite_service(tmp_path / "concurrent.db")
    try:

        def attempt_book(idx: int) -> bool:
            ctx = RequestContext(
                request_id=f"req-concurrent-{idx}",
                session_id=f"sess-{idx}",
                caller_id=f"+1555000{idx}",
                verification_status="verified",
            )
            res = svc.book_appointment(
                ctx,
                BookAppointmentRequest(
                    name=f"Caller {idx}",
                    date="2026-10-27",
                    time="15:00",
                    purpose="Haircut",
                    confirmed=True,
                    idempotency_key=f"idem-concurrent-{idx}",
                ),
            )
            return res.ok

        with ThreadPoolExecutor(max_workers=8) as pool:
            outcomes = list(pool.map(attempt_book, range(8)))

        assert outcomes.count(True) == 1
        assert outcomes.count(False) == 7
    finally:
        db.close()


def test_concurrent_same_idempotency_key_returns_single_booking(tmp_path: Path):
    svc, db = _sqlite_service(tmp_path / "idem_concurrent.db")
    try:

        def attempt_same_key(idx: int) -> str:
            ctx = RequestContext(
                request_id=f"req-idem-{idx}",
                session_id="sess-idem",
                caller_id="+15550100",
                verification_status="verified",
            )
            res = svc.book_appointment(
                ctx,
                BookAppointmentRequest(
                    name="Shubham",
                    date="2026-10-28",
                    time="10:00",
                    purpose="Review",
                    confirmed=True,
                    idempotency_key="shared-idem-key",
                ),
            )
            assert res.ok is True and res.data is not None
            return str(res.data["booking_id"])

        with ThreadPoolExecutor(max_workers=6) as pool:
            booking_ids = list(pool.map(attempt_same_key, range(6)))

        assert len(set(booking_ids)) == 1
    finally:
        db.close()
