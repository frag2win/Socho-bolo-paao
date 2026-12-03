"""Backward-compatible Google Calendar facade over app.features.scheduling and app.infrastructure.calendar.

Run `uv run python calendar_client.py` once to sign in; it saves token.json.
"""

from __future__ import annotations

import os
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from app.core.config import GoogleCalendarSettings
from app.features.scheduling.schemas import business_window as _business_window
from app.features.scheduling.schemas import free_slots as _free_slots
from app.infrastructure.calendar.google_calendar import SCOPES, GoogleCalendarClient

HERE = Path(__file__).parent
TOKEN_FILE = HERE / "token.json"
CREDENTIALS_FILE = HERE / "credentials.json"

TZ = ZoneInfo(os.getenv("TIMEZONE", "America/New_York"))
CALENDAR_ID = os.getenv("CALENDAR_ID", "primary")
OPEN_HOUR, CLOSE_HOUR = 9, 17
SLOT_STEP = timedelta(minutes=30)

_default_client: GoogleCalendarClient | None = None


def _get_client() -> GoogleCalendarClient:
    global _default_client
    if _default_client is None:
        _default_client = GoogleCalendarClient(
            GoogleCalendarSettings(
                timezone=TZ.key,
                calendar_id=CALENDAR_ID,
                credentials_file=CREDENTIALS_FILE,
                token_file=TOKEN_FILE,
                open_hour=OPEN_HOUR,
                close_hour=CLOSE_HOUR,
                slot_minutes=int(SLOT_STEP.total_seconds() // 60),
            )
        )
    return _default_client


def _credentials():
    return _get_client().get_credentials()


def business_window(day: date) -> tuple[datetime, datetime] | None:
    """Opening and closing time for a day, or None if closed (weekends)."""
    return _business_window(day, tz=TZ, open_hour=OPEN_HOUR, close_hour=CLOSE_HOUR)


def busy_intervals(start: datetime, end: datetime) -> list[tuple[datetime, datetime]]:
    """Busy (non-transparent) event intervals overlapping [start, end)."""
    return _get_client().busy_intervals(start, end)


def free_slots(
    busy: list[tuple[datetime, datetime]],
    window_start: datetime,
    window_end: datetime,
    duration: timedelta,
    not_before: datetime | None = None,
) -> list[datetime]:
    """Start times on a SLOT_STEP grid within the window that don't overlap any busy interval."""
    return _free_slots(
        busy,
        window_start,
        window_end,
        duration,
        slot_step=SLOT_STEP,
        not_before=not_before,
    )


def create_event(
    summary: str,
    start: datetime,
    duration: timedelta,
    description: str = "",
    attendee_email: str | None = None,
) -> dict[str, Any]:
    return _get_client().create_event(
        summary=summary,
        start=start,
        duration=duration,
        description=description,
        attendee_email=attendee_email,
    )


def add_call_summary(event_id: str, summary: str) -> None:
    """Append the post-call summary to an event's description."""
    _get_client().add_call_summary(event_id, summary)


__all__ = [
    "CALENDAR_ID",
    "CLOSE_HOUR",
    "CREDENTIALS_FILE",
    "OPEN_HOUR",
    "SCOPES",
    "SLOT_STEP",
    "TOKEN_FILE",
    "TZ",
    "_credentials",
    "add_call_summary",
    "business_window",
    "busy_intervals",
    "create_event",
    "free_slots",
]


if __name__ == "__main__":
    _credentials()
    now = datetime.now(TZ)
    print(
        f"Signed in. {len(busy_intervals(now, now + timedelta(days=7)))} busy events in the next 7 days."
    )
