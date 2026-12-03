"""Google Calendar adapter implementing CalendarGateway."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from app.infrastructure.calendar.google_calendar import GoogleCalendarClient


class GoogleCalendarGateway:
    """Adapts GoogleCalendarClient to the scheduling CalendarGateway port."""

    def __init__(self, client: GoogleCalendarClient) -> None:
        self._client = client

    def busy_intervals(self, start: datetime, end: datetime) -> list[tuple[datetime, datetime]]:
        return self._client.busy_intervals(start, end)

    def create_event(
        self,
        *,
        summary: str,
        start: datetime,
        duration: timedelta,
        description: str = "",
        attendee_email: str | None = None,
    ) -> dict[str, Any]:
        return self._client.create_event(
            summary=summary,
            start=start,
            duration=duration,
            description=description,
            attendee_email=attendee_email,
        )

    def add_call_summary(self, event_id: str, summary: str) -> None:
        self._client.add_call_summary(event_id, summary)

    def update_event(
        self,
        event_id: str,
        *,
        start: datetime,
        duration: timedelta,
    ) -> dict[str, Any]:
        return self._client.update_event(event_id, start=start, duration=duration)

    def delete_event(self, event_id: str) -> None:
        self._client.delete_event(event_id)
