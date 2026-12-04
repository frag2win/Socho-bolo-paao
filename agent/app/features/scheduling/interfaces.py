"""Internal port interfaces for the scheduling feature."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Protocol


class CalendarGateway(Protocol):
    """Port for external calendar operations required by scheduling."""

    def busy_intervals(self, start: datetime, end: datetime) -> list[tuple[datetime, datetime]]:
        """Return busy intervals overlapping [start, end)."""
        ...

    def create_event(
        self,
        *,
        summary: str,
        start: datetime,
        duration: timedelta,
        description: str = "",
        attendee_email: str | None = None,
    ) -> dict[str, Any]:
        """Create a calendar event and return provider metadata including 'id'."""
        ...

    def add_call_summary(self, event_id: str, summary: str) -> None:
        """Append a call summary to an existing event."""
        ...

    def update_event(
        self,
        event_id: str,
        *,
        start: datetime,
        duration: timedelta,
    ) -> dict[str, Any]:
        """Update an existing calendar event's start/end time."""
        ...

    def delete_event(self, event_id: str) -> None:
        """Delete or cancel an existing calendar event."""
        ...


class SchedulingRepository(Protocol):
    """Port for scheduling-owned persistence (idempotency, concurrency, and lifecycle)."""

    def get_by_idempotency_key(self, idempotency_key: str) -> dict[str, Any] | None:
        """Return a previously recorded booking for `idempotency_key`, if any."""
        ...

    def get_by_booking_id(self, booking_id: str) -> dict[str, Any] | None:
        """Return a booking record by `booking_id`, if any."""
        ...

    def list_bookings_for_caller(
        self, caller_id: str, *, status: str | None = None
    ) -> list[dict[str, Any]]:
        """List bookings owned by `caller_id`."""
        ...

    def busy_intervals(self, start: datetime, end: datetime) -> list[tuple[datetime, datetime]]:
        """Return confirmed booking intervals overlapping [start, end)."""
        ...

    def record_booking(
        self,
        *,
        booking_id: str,
        idempotency_key: str,
        request_id: str,
        event_id: str,
        caller_id: str | None,
        caller_name: str,
        provider: str = "Dr. Anil Sharma",
        purpose: str,
        start_at: datetime,
        end_at: datetime,
        attendee_email: str | None,
    ) -> dict[str, Any]:
        """Atomically verify no overlapping confirmed booking exists and insert the booking."""
        ...

    def reschedule_booking(
        self,
        *,
        booking_id: str,
        new_start_at: datetime,
        new_end_at: datetime,
    ) -> dict[str, Any]:
        """Atomically reschedule a confirmed booking if no overlapping booking exists."""
        ...

    def cancel_booking(
        self,
        *,
        booking_id: str,
        reason: str | None = None,
    ) -> dict[str, Any]:
        """Mark a booking as cancelled."""
        ...
