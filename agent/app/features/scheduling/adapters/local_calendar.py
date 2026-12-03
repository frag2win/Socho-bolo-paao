"""Built-in SQLite-backed CalendarGateway used when Google Calendar OAuth is not configured."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta
from typing import Any

from app.features.scheduling.interfaces import SchedulingRepository


class LocalCalendarGateway:
    """Implements CalendarGateway directly against the local SQLite scheduling repository."""

    def __init__(self, repository: SchedulingRepository) -> None:
        self._repository = repository

    def busy_intervals(self, start: datetime, end: datetime) -> list[tuple[datetime, datetime]]:
        return self._repository.busy_intervals(start, end)

    def create_event(
        self,
        *,
        summary: str,
        start: datetime,
        duration: timedelta,
        description: str = "",
        attendee_email: str | None = None,
    ) -> dict[str, Any]:
        del summary, start, duration, description, attendee_email
        return {"id": f"local-{uuid.uuid4().hex[:12]}"}

    def add_call_summary(self, event_id: str, summary: str) -> None:
        del event_id, summary

    def update_event(
        self,
        event_id: str,
        *,
        start: datetime,
        duration: timedelta,
    ) -> dict[str, Any]:
        del start, duration
        return {"id": event_id}

    def delete_event(self, event_id: str) -> None:
        del event_id
