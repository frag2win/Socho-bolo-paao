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


class SchedulingRepository(Protocol):
    """Port for scheduling-owned persistence (idempotency and booking audit log)."""

    def get_by_request_id(self, request_id: str) -> dict[str, Any] | None:
        """Return a previously recorded booking for `request_id`, if any."""
        ...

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
        """Persist a confirmed booking record."""
        ...
