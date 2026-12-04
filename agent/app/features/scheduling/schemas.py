"""Pure slot-calculation and formatting helpers for scheduling."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from math import ceil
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
    merged: list[tuple[datetime, datetime]] = []
    for b0, b1 in sorted(busy, key=lambda item: item[0]):
        if b1 <= window_start or b0 >= window_end:
            continue
        if merged and b0 <= merged[-1][1]:
            if b1 > merged[-1][1]:
                merged[-1] = (merged[-1][0], b1)
        else:
            merged.append((b0, b1))

    slots: list[datetime] = []
    t = window_start
    if not_before is not None and not_before > window_start:
        steps = ceil((not_before - window_start) / slot_step)
        t = window_start + steps * slot_step
    idx = 0
    n_busy = len(merged)
    while t + duration <= window_end:
        while idx < n_busy and merged[idx][1] <= t:
            idx += 1
        if idx < n_busy and merged[idx][0] < t + duration:
            t += slot_step
            continue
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
