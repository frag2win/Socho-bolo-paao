"""Unit tests for DefaultSchedulingService covering success and failure modes."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from app.contracts.context import RequestContext
from app.contracts.scheduling import BookAppointmentRequest, CheckAvailabilityRequest
from app.core.errors import ErrorCode
from app.core.exceptions import ExternalServiceTimeoutError, ExternalServiceUnavailableError
from app.features.scheduling.mocks import InMemoryCalendarGateway
from app.features.scheduling.repository import SQLiteSchedulingRepository
from app.features.scheduling.service import DefaultSchedulingService
from app.infrastructure.database.sqlite import SQLiteDatabase

TZ = ZoneInfo("America/New_York")
FIXED_NOW = datetime(2026, 10, 26, 8, 0, tzinfo=TZ)  # Monday 8 AM


class _FailingGateway:
    def __init__(self, exc: Exception | None = None, malformed: bool = False) -> None:
        self._exc = exc
        self._malformed = malformed

    def busy_intervals(self, start: datetime, end: datetime) -> list[tuple[datetime, datetime]]:
        if self._exc:
            raise self._exc
        return []

    def create_event(self, **kwargs: Any) -> dict[str, Any]:
        if self._exc:
            raise self._exc
        if self._malformed:
            return {"status": "ok"}  # missing 'id'
        return {"id": "ev-1"}

    def add_call_summary(self, event_id: str, summary: str) -> None:
        if self._exc:
            raise self._exc

    def update_event(
        self, event_id: str, *, start: datetime, duration: timedelta
    ) -> dict[str, Any]:
        if self._exc:
            raise self._exc
        return {"id": event_id}

    def delete_event(self, event_id: str) -> None:
        if self._exc:
            raise self._exc


def _make_service(gateway: Any, db: SQLiteDatabase | None = None) -> DefaultSchedulingService:
    repo = None
    if db is not None:
        repo = SQLiteSchedulingRepository(db)
        repo.initialize()
    return DefaultSchedulingService(
        calendar=gateway,
        tz=TZ,
        repository=repo,
        now_fn=lambda _: FIXED_NOW,
    )


def test_valid_availability_and_confirmed_booking(
    sqlite_db: SQLiteDatabase, unverified_ctx: RequestContext
):
    gateway = InMemoryCalendarGateway()
    svc = _make_service(gateway, sqlite_db)

    avail = svc.check_availability(
        unverified_ctx, CheckAvailabilityRequest(date="2026-10-27", time="10:00")
    )
    assert avail.ok is True
    assert avail.data is not None and avail.data["available"] is True

    booked = svc.book_appointment(
        unverified_ctx,
        BookAppointmentRequest(
            name="Sam",
            date="2026-10-27",
            time="10:00",
            purpose="Checkup",
            confirmed=True,
        ),
    )
    assert booked.ok is True
    assert booked.data is not None and booked.data["event_id"] == "mock-event-1"
    assert len(gateway.created) == 1

    # Duplicate request_id returns idempotent success without creating a second event
    dup = svc.book_appointment(
        unverified_ctx,
        BookAppointmentRequest(
            name="Sam",
            date="2026-10-27",
            time="10:00",
            purpose="Checkup",
            confirmed=True,
        ),
    )
    assert dup.ok is True
    assert dup.data is not None and dup.data["duplicate"] is True
    assert len(gateway.created) == 1


def test_booking_requires_explicit_confirmation(unverified_ctx: RequestContext):
    svc = _make_service(InMemoryCalendarGateway())
    res = svc.book_appointment(
        unverified_ctx,
        BookAppointmentRequest(
            name="Sam",
            date="2026-10-27",
            time="10:00",
            purpose="Checkup",
            confirmed=False,
        ),
    )
    assert res.ok is False
    assert res.error is not None and res.error.code == ErrorCode.VALIDATION_ERROR


def test_provider_timeout_unavailable_and_malformed_response(unverified_ctx: RequestContext):
    timeout_svc = _make_service(_FailingGateway(ExternalServiceTimeoutError("timed out")))
    res_timeout = timeout_svc.check_availability(
        unverified_ctx, CheckAvailabilityRequest(date="2026-10-27", time="10:00")
    )
    assert res_timeout.ok is False
    assert res_timeout.error is not None
    assert res_timeout.error.code == ErrorCode.EXTERNAL_SERVICE_TIMEOUT
    assert res_timeout.error.retryable is True

    unavail_svc = _make_service(_FailingGateway(ExternalServiceUnavailableError("down")))
    res_unavail = unavail_svc.check_availability(
        unverified_ctx, CheckAvailabilityRequest(date="2026-10-27", time="10:00")
    )
    assert res_unavail.ok is False
    assert res_unavail.error is not None
    assert res_unavail.error.code == ErrorCode.EXTERNAL_SERVICE_UNAVAILABLE

    malformed_svc = _make_service(_FailingGateway(malformed=True))
    res_malformed = malformed_svc.book_appointment(
        unverified_ctx,
        BookAppointmentRequest(
            name="Sam",
            date="2026-10-27",
            time="10:00",
            purpose="Checkup",
            confirmed=True,
        ),
    )
    assert res_malformed.ok is False
    assert res_malformed.error is not None
    assert res_malformed.error.code == ErrorCode.EXTERNAL_SERVICE_UNAVAILABLE


def test_booked_slot_returns_conflict(unverified_ctx: RequestContext):
    taken_start = datetime(2026, 10, 27, 10, 0, tzinfo=TZ)
    gateway = InMemoryCalendarGateway(busy=[(taken_start, taken_start + timedelta(minutes=30))])
    svc = _make_service(gateway)

    res = svc.book_appointment(
        unverified_ctx,
        BookAppointmentRequest(
            name="Sam",
            date="2026-10-27",
            time="10:00",
            purpose="Checkup",
            confirmed=True,
        ),
    )
    assert res.ok is False
    assert res.error is not None and res.error.code == ErrorCode.RESOURCE_CONFLICT
