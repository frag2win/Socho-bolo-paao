"""Pure slot-calculation and formatting helpers for scheduling."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo


def business_window(
    day: date,
    *,
    tz: ZoneInfo,
    open_hour: int = 9,
    close_hour: int = 17,
    saturday_hours: tuple[int, int] | None = None,
) -> tuple[datetime, datetime] | None:
    """Opening and closing time for a day, or None if closed."""
    if day.weekday() == 6:
        return None
    if day.weekday() == 5:
        if saturday_hours is None:
            return None
        sat_open, sat_close = saturday_hours
        return (
            datetime.combine(day, time(sat_open), tz),
            datetime.combine(day, time(sat_close), tz),
        )
    return (
        datetime.combine(day, time(open_hour), tz),
        datetime.combine(day, time(close_hour), tz),
    )


def free_slots(
    busy: list[tuple[datetime, datetime]],
    window_start: datetime,
    window_end: datetime,
    duration: timedelta,
    *,
    slot_step: timedelta = timedelta(minutes=30),
    not_before: datetime | None = None,
) -> list[datetime]:
    """Start times on a slot_step grid within the window that don't overlap any busy interval."""
    slots: list[datetime] = []
    t = window_start
    while t + duration <= window_end:
        if (not_before is None or t >= not_before) and all(
            t + duration <= b0 or t >= b1 for b0, b1 in busy
        ):
            slots.append(t)
        t += slot_step
    return slots


def parse_slot(day: str, at: str, tz: ZoneInfo) -> datetime:
    """Parse YYYY-MM-DD and 24-hour HH:MM into a timezone-aware datetime."""
    return datetime.combine(
        date.fromisoformat(day),
        datetime.strptime(at, "%H:%M").time(),
        tz,
    )


def format_slot(dt: datetime) -> str:
    """Format a datetime for natural spoken output."""
    return dt.strftime("%A %B %d at %I:%M %p").replace(" 0", " ")
