"""Scheduling service implementation."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from app.contracts.common import ToolResult
from app.contracts.context import RequestContext
from app.contracts.scheduling import BookAppointmentRequest, CheckAvailabilityRequest
from app.core.errors import ErrorCode
from app.core.exceptions import AppError
from app.core.logging import get_logger
from app.features.scheduling.interfaces import CalendarGateway, SchedulingRepository
from app.features.scheduling.schemas import business_window, format_slot, free_slots, parse_slot

logger = get_logger(__name__)


class DefaultSchedulingService:
    """Implements SchedulingService with explicit confirmation and availability checks."""

    def __init__(
        self,
        *,
        calendar: CalendarGateway,
        tz: ZoneInfo,
        open_hour: int = 9,
        close_hour: int = 17,
        slot_minutes: int = 30,
        repository: SchedulingRepository | None = None,
        now_fn: Callable[[ZoneInfo], datetime] | None = None,
    ) -> None:
        self._calendar = calendar
        self._tz = tz
        self._open_hour = open_hour
        self._close_hour = close_hour
        self._slot_step = timedelta(minutes=slot_minutes)
        self._repository = repository
        self._now_fn = now_fn or (lambda z: datetime.now(z))

    def _alternatives(self, day: date, duration: timedelta, *, limit: int = 3) -> list[datetime]:
        now = self._now_fn(self._tz)
        found: list[datetime] = []
        for offset in range(7):
            window = business_window(
                day + timedelta(days=offset),
                tz=self._tz,
                open_hour=self._open_hour,
                close_hour=self._close_hour,
            )
            if not window:
                continue
            busy = self._calendar.busy_intervals(*window)
            found.extend(
                free_slots(
                    busy,
                    *window,
                    duration,
                    slot_step=self._slot_step,
                    not_before=now,
                )
            )
            if len(found) >= limit:
                break
        return found[:limit]

    def _evaluate_slot(
        self, day_str: str, time_str: str | None, duration_minutes: int
    ) -> tuple[bool, str, datetime | None]:
        duration = timedelta(minutes=duration_minutes)
        try:
            d = date.fromisoformat(day_str)
            start = parse_slot(day_str, time_str, self._tz) if time_str else None
        except ValueError:
            return False, "Invalid date or time format. Use YYYY-MM-DD and 24-hour HH:MM.", None

        now = self._now_fn(self._tz)
        if start is None:
            window = business_window(
                d, tz=self._tz, open_hour=self._open_hour, close_hour=self._close_hour
            )
            slots = (
                free_slots(
                    self._calendar.busy_intervals(*window),
                    *window,
                    duration,
                    slot_step=self._slot_step,
                    not_before=now,
                )
                if window
                else []
            )
            if slots:
                ranges: list[str] = []
                first = slots[0]
                for prev, cur in zip(slots, slots[1:] + [None], strict=True):
                    if cur is None or cur - prev != self._slot_step:
                        hm = lambda t: t.strftime("%I:%M %p").lstrip("0")  # noqa: E731
                        ranges.append(hm(first) if first == prev else f"{hm(first)} to {hm(prev)}")
                        first = cur  # type: ignore[assignment]
                return True, f"Open start times on {d:%A %B} {d.day}: " + ", ".join(ranges), None
            alts = self._alternatives(d, duration, limit=5)
            msg = (
                "No open times that day. Next open times: "
                + "; ".join(format_slot(s) for s in alts)
                if alts
                else "No open times in the next week."
            )
            return False, msg, None

        window = business_window(
            d, tz=self._tz, open_hour=self._open_hour, close_hour=self._close_hour
        )
        if start < now:
            reason = "That time is in the past."
        elif not window or start < window[0] or start + duration > window[1]:
            reason = "That time is outside business hours."
        elif free_slots(
            self._calendar.busy_intervals(start, start + duration),
            start,
            start + duration,
            duration,
            slot_step=self._slot_step,
        ):
            return True, f"{format_slot(start)} is available.", start
        else:
            reason = "That time is already booked."

        alts = self._alternatives(d, duration)
        return (
            False,
            f"{reason} Nearest open times: " + "; ".join(format_slot(s) for s in alts),
            None,
        )

    def check_availability(
        self,
        ctx: RequestContext,
        request: CheckAvailabilityRequest,
    ) -> ToolResult:
        try:
            available, message, _ = self._evaluate_slot(
                request.date, request.time, request.duration_minutes
            )
            return ToolResult.success({"available": available, "message": message})
        except AppError as exc:
            logger.warning(
                "availability check failed",
                extra={"extra_fields": {"request_id": ctx.request_id, "code": exc.code}},
            )
            return ToolResult.from_exception(exc)
        except Exception as exc:
            logger.exception(
                "unexpected availability error",
                extra={"extra_fields": {"request_id": ctx.request_id}},
            )
            return ToolResult.from_exception(exc)

    def book_appointment(
        self,
        ctx: RequestContext,
        request: BookAppointmentRequest,
    ) -> ToolResult:
        if not request.confirmed:
            return ToolResult.failure(
                ErrorCode.VALIDATION_ERROR,
                "Caller confirmation is required before booking an appointment.",
            )

        if self._repository is not None:
            existing = self._repository.get_by_request_id(ctx.request_id)
            if existing is not None:
                return ToolResult.success(
                    {
                        "event_id": existing["event_id"],
                        "message": f"Appointment already booked for {existing['caller_name']}.",
                        "duplicate": True,
                    }
                )

        try:
            available, message, start = self._evaluate_slot(
                request.date, request.time, request.duration_minutes
            )
            if not available or start is None:
                return ToolResult.failure(ErrorCode.RESOURCE_CONFLICT, f"Not booked. {message}")

            duration = timedelta(minutes=request.duration_minutes)
            event = self._calendar.create_event(
                summary=f"{request.purpose} - {request.name}",
                start=start,
                duration=duration,
                description=f"Booked by voice assistant for {request.name}.",
                attendee_email=request.email,
            )
            if not isinstance(event, dict) or not event.get("id"):
                return ToolResult.failure(
                    ErrorCode.EXTERNAL_SERVICE_UNAVAILABLE,
                    "Calendar provider returned an invalid booking response.",
                    retryable=True,
                )

            event_id = str(event["id"])
            if self._repository is not None:
                self._repository.record_booking(
                    request_id=ctx.request_id,
                    event_id=event_id,
                    caller_name=request.name,
                    purpose=request.purpose,
                    start_at=start,
                    end_at=start + duration,
                    attendee_email=request.email,
                )

            invite = f" An invite was sent to {request.email}." if request.email else ""
            return ToolResult.success(
                {
                    "event_id": event_id,
                    "message": f"Booked: {request.purpose} for {request.name} on {format_slot(start)}.{invite}",
                    "duplicate": False,
                }
            )
        except AppError as exc:
            logger.warning(
                "booking failed",
                extra={"extra_fields": {"request_id": ctx.request_id, "code": exc.code}},
            )
            return ToolResult.from_exception(exc)
        except Exception as exc:
            logger.exception(
                "unexpected booking error",
                extra={"extra_fields": {"request_id": ctx.request_id}},
            )
            return ToolResult.from_exception(exc)

    def attach_call_summary(
        self,
        ctx: RequestContext,
        event_id: str,
        summary: str,
    ) -> ToolResult:
        if not event_id.strip():
            return ToolResult.failure(ErrorCode.VALIDATION_ERROR, "event_id is required.")
        try:
            self._calendar.add_call_summary(event_id, summary)
            return ToolResult.success({"event_id": event_id})
        except AppError as exc:
            return ToolResult.from_exception(exc)
        except Exception as exc:
            return ToolResult.from_exception(exc)
