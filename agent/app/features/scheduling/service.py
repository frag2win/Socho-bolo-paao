"""Scheduling service implementation with SQLite concurrency and caller verification."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from app.contracts.common import ToolResult
from app.contracts.context import RequestContext
from app.contracts.scheduling import (
    BookAppointmentRequest,
    CancelAppointmentRequest,
    CheckAvailabilityRequest,
    ListBookingsRequest,
    RescheduleAppointmentRequest,
)
from app.core.config import get_default_provider
from app.core.errors import ErrorCode
from app.core.exceptions import AppError
from app.core.logging import get_logger
from app.features.scheduling.interfaces import CalendarGateway, SchedulingRepository
from app.features.scheduling.repository import normalize_caller_id
from app.features.scheduling.schemas import business_window, format_slot, free_slots, parse_slot

logger = get_logger(__name__)


class DefaultSchedulingService:
    """Implements SchedulingService with explicit confirmation, authz, and atomic persistence."""

    def __init__(
        self,
        *,
        calendar: CalendarGateway | None = None,
        tz: ZoneInfo,
        open_hour: int = 9,
        close_hour: int = 17,
        saturday_hours: tuple[int, int] | None = None,
        slot_minutes: int = 30,
        repository: SchedulingRepository | None = None,
        now_fn: Callable[[ZoneInfo], datetime] | None = None,
    ) -> None:
        self._calendar = calendar
        self._tz = tz
        self._open_hour = open_hour
        self._close_hour = close_hour
        self._saturday_hours = saturday_hours
        self._slot_step = timedelta(minutes=slot_minutes)
        self._repository = repository
        self._now_fn = now_fn or (lambda z: datetime.now(z))

    def _combined_busy_intervals(
        self,
        start: datetime,
        end: datetime,
        *,
        provider: str | None = None,
        exclude_interval: tuple[datetime, datetime] | None = None,
    ) -> list[tuple[datetime, datetime]]:
        busy: list[tuple[datetime, datetime]] = []
        if self._repository is not None:
            try:
                busy.extend(self._repository.busy_intervals(start, end, provider=provider))
            except TypeError:
                busy.extend(self._repository.busy_intervals(start, end))
        if self._calendar is not None and not (
            self._repository is not None
            and getattr(self._calendar, "_repository", None) is self._repository
        ):
            busy.extend(self._calendar.busy_intervals(start, end))
        if exclude_interval is not None:
            ex_s, ex_e = exclude_interval
            busy = [(b0, b1) for b0, b1 in busy if not (b0 == ex_s and b1 == ex_e)]
        return busy

    def _alternatives(
        self,
        day: date,
        duration: timedelta,
        *,
        provider: str | None = None,
        limit: int = 3,
    ) -> list[datetime]:
        now = self._now_fn(self._tz)
        windows: list[tuple[datetime, datetime]] = []
        for offset in range(7):
            window = business_window(
                day + timedelta(days=offset),
                tz=self._tz,
                open_hour=self._open_hour,
                close_hour=self._close_hour,
                saturday_hours=self._saturday_hours,
            )
            if window:
                windows.append(window)
        if not windows:
            return []

        all_busy = self._combined_busy_intervals(windows[0][0], windows[-1][1], provider=provider)
        found: list[datetime] = []
        for w_start, w_end in windows:
            found.extend(
                free_slots(
                    all_busy,
                    w_start,
                    w_end,
                    duration,
                    slot_step=self._slot_step,
                    not_before=now,
                )
            )
            if len(found) >= limit:
                break
        return found[:limit]

    def _evaluate_slot(
        self,
        day_str: str,
        time_str: str | None,
        duration_minutes: int,
        *,
        provider: str | None = None,
        exclude_interval: tuple[datetime, datetime] | None = None,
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
                d,
                tz=self._tz,
                open_hour=self._open_hour,
                close_hour=self._close_hour,
                saturday_hours=self._saturday_hours,
            )
            slots = (
                free_slots(
                    self._combined_busy_intervals(*window, provider=provider),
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
            alts = self._alternatives(d, duration, provider=provider, limit=5)
            msg = (
                "No open times that day. Next open times: "
                + "; ".join(format_slot(s) for s in alts)
                if alts
                else "No open times in the next week."
            )
            return False, msg, None

        window = business_window(
            d,
            tz=self._tz,
            open_hour=self._open_hour,
            close_hour=self._close_hour,
            saturday_hours=self._saturday_hours,
        )
        if start < now:
            reason = "That time is in the past."
        elif not window or start < window[0] or start + duration > window[1]:
            reason = "That time is outside business hours."
        elif free_slots(
            self._combined_busy_intervals(
                start,
                start + duration,
                provider=provider,
                exclude_interval=exclude_interval,
            ),
            start,
            start + duration,
            duration,
            slot_step=self._slot_step,
        ):
            return True, f"{format_slot(start)} is available.", start
        else:
            reason = "That time is already booked."

        alts = self._alternatives(d, duration, provider=provider)
        return (
            False,
            f"{reason} Nearest open times: " + "; ".join(format_slot(s) for s in alts),
            None,
        )

    def _require_verified_caller(self, ctx: RequestContext) -> ToolResult | None:
        if not ctx.is_verified:
            return ToolResult.failure(
                ErrorCode.AUTHENTICATION_REQUIRED,
                "Caller verification is required before viewing or modifying bookings.",
            )
        if not ctx.caller_id:
            return ToolResult.failure(
                ErrorCode.AUTHORIZATION_DENIED,
                "Verified caller identity is required.",
            )
        return None

    def check_availability(
        self,
        ctx: RequestContext,
        request: CheckAvailabilityRequest,
    ) -> ToolResult:
        try:
            available, message, start = self._evaluate_slot(
                request.date,
                request.time,
                request.duration_minutes,
                provider=request.provider,
            )
            offered_slots: list[dict[str, str]] = []
            if available and start is not None:
                offered_slots.append(
                    {
                        "date": start.date().isoformat(),
                        "time": start.strftime("%H:%M"),
                        "label": format_slot(start),
                    }
                )
            else:
                try:
                    parsed_day = date.fromisoformat(request.date)
                except ValueError:
                    return ToolResult.failure(ErrorCode.VALIDATION_ERROR, message)
                alts = self._alternatives(
                    parsed_day,
                    timedelta(minutes=request.duration_minutes),
                    provider=request.provider,
                    limit=4,
                )
                offered_slots = [
                    {
                        "date": s.date().isoformat(),
                        "time": s.strftime("%H:%M"),
                        "label": format_slot(s),
                    }
                    for s in alts
                ]
            return ToolResult.success(
                {
                    "available": available,
                    "message": message,
                    "slots": offered_slots,
                }
            )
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

        idem_key = request.idempotency_key or ctx.request_id
        if self._repository is not None:
            existing = self._repository.get_by_idempotency_key(idem_key)
            if existing is not None:
                return ToolResult.success(
                    {
                        "booking_id": existing["booking_id"],
                        "event_id": existing["event_id"],
                        "message": f"Appointment already booked for {existing['caller_name']}.",
                        "duplicate": True,
                    }
                )

        try:
            available, message, start = self._evaluate_slot(
                request.date,
                request.time,
                request.duration_minutes,
                provider=request.provider,
            )
            if not available or start is None:
                if self._repository is not None:
                    existing = self._repository.get_by_idempotency_key(idem_key)
                    if existing is not None:
                        return ToolResult.success(
                            {
                                "booking_id": existing["booking_id"],
                                "event_id": existing["event_id"],
                                "message": f"Appointment already booked for {existing['caller_name']}.",
                                "duplicate": True,
                            }
                        )
                return ToolResult.failure(ErrorCode.RESOURCE_CONFLICT, f"Not booked. {message}")

            duration = timedelta(minutes=request.duration_minutes)
            booking_id = f"bkg-{uuid.uuid4().hex[:12]}"

            if self._calendar is not None:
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
            else:
                event_id = f"local-{uuid.uuid4().hex[:12]}"

            duplicate = False
            if self._repository is not None:
                recorded = self._repository.record_booking(
                    booking_id=booking_id,
                    idempotency_key=idem_key,
                    request_id=ctx.request_id,
                    event_id=event_id,
                    caller_id=ctx.caller_id,
                    caller_name=request.name,
                    provider=request.provider or get_default_provider(),
                    purpose=request.purpose,
                    start_at=start,
                    end_at=start + duration,
                    attendee_email=request.email,
                )
                booking_id = str(recorded["booking_id"])
                event_id = str(recorded["event_id"])
                duplicate = bool(recorded.get("_duplicate", False))

            invite = f" An invite was sent to {request.email}." if request.email else ""
            return ToolResult.success(
                {
                    "booking_id": booking_id,
                    "event_id": event_id,
                    "message": f"Booked: {request.purpose} for {request.name} on {format_slot(start)}.{invite}",
                    "duplicate": duplicate,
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

    def list_bookings(
        self,
        ctx: RequestContext,
        request: ListBookingsRequest,
    ) -> ToolResult:
        auth_err = self._require_verified_caller(ctx)
        if auth_err is not None:
            return auth_err
        if self._repository is None:
            return ToolResult.failure(
                ErrorCode.EXTERNAL_SERVICE_UNAVAILABLE,
                "Booking storage is unavailable.",
            )
        assert ctx.caller_id is not None
        bookings = self._repository.list_bookings_for_caller(ctx.caller_id, status=request.status)
        if not bookings:
            message = "You have no appointments on file."
        else:
            parts = [
                f"{b['purpose']} ({b['booking_id']}) on {format_slot(datetime.fromisoformat(b['start_at']))} [{b['status']}]"
                for b in bookings
            ]
            message = "Your appointments: " + "; ".join(parts) + "."
        return ToolResult.success(
            {"bookings": bookings, "count": len(bookings), "message": message}
        )

    def _caller_matches_booking(current: dict[str, Any], caller_id: str | None) -> bool:
        norm_ctx = normalize_caller_id(caller_id or "")
        if not norm_ctx:
            return False
        if normalize_caller_id(current.get("caller_id") or "") == norm_ctx:
            return True
        attendee_email = str(current.get("attendee_email") or "").strip()
        return bool(attendee_email and normalize_caller_id(attendee_email) == norm_ctx)

    def reschedule_appointment(
        self,
        ctx: RequestContext,
        request: RescheduleAppointmentRequest,
    ) -> ToolResult:
        auth_err = self._require_verified_caller(ctx)
        if auth_err is not None:
            return auth_err
        if not request.confirmed:
            return ToolResult.failure(
                ErrorCode.VALIDATION_ERROR,
                "Caller confirmation is required before rescheduling an appointment.",
            )
        if self._repository is None:
            return ToolResult.failure(
                ErrorCode.EXTERNAL_SERVICE_UNAVAILABLE,
                "Booking storage is unavailable.",
            )

        current = self._repository.get_by_booking_id(request.booking_id)
        if current is None:
            return ToolResult.failure(
                ErrorCode.RESOURCE_NOT_FOUND,
                f"Booking '{request.booking_id}' was not found.",
            )
        if not DefaultSchedulingService._caller_matches_booking(current, ctx.caller_id):
            return ToolResult.failure(
                ErrorCode.AUTHORIZATION_DENIED,
                "You are not authorized to modify this booking.",
            )

        cur_start = datetime.fromisoformat(current["start_at"])
        cur_end = datetime.fromisoformat(current["end_at"])
        duration_minutes = request.duration_minutes or int(
            (cur_end - cur_start).total_seconds() // 60
        )

        try:
            available, message, new_start = self._evaluate_slot(
                request.new_date,
                request.new_time,
                duration_minutes,
                provider=current.get("provider"),
                exclude_interval=(cur_start, cur_end),
            )
            if not available or new_start is None:
                return ToolResult.failure(
                    ErrorCode.RESOURCE_CONFLICT, f"Not rescheduled. {message}"
                )

            updated = self._repository.reschedule_booking(
                booking_id=request.booking_id,
                new_start_at=new_start,
                new_end_at=new_start + timedelta(minutes=duration_minutes),
            )
            if self._calendar is not None and current.get("event_id"):
                ev_id = str(current["event_id"])
                if not ev_id.startswith("local-"):
                    try:
                        self._calendar.update_event(
                            ev_id,
                            start=new_start,
                            duration=timedelta(minutes=duration_minutes),
                        )
                    except Exception:
                        # Roll back SQLite if Google Calendar update fails
                        self._repository.reschedule_booking(
                            booking_id=request.booking_id,
                            new_start_at=cur_start,
                            new_end_at=cur_end,
                        )
                        raise
            return ToolResult.success(
                {
                    "booking_id": updated["booking_id"],
                    "event_id": updated.get("event_id"),
                    "caller_name": updated.get("caller_name", current.get("caller_name", "")),
                    "purpose": updated.get("purpose", current.get("purpose", "")),
                    "start_at": updated["start_at"],
                    "end_at": updated["end_at"],
                    "message": f"Rescheduled booking {updated['booking_id']} to {format_slot(new_start)}.",
                }
            )
        except AppError as exc:
            return ToolResult.from_exception(exc)
        except Exception as exc:
            return ToolResult.from_exception(exc)

    def cancel_appointment(
        self,
        ctx: RequestContext,
        request: CancelAppointmentRequest,
    ) -> ToolResult:
        auth_err = self._require_verified_caller(ctx)
        if auth_err is not None:
            return auth_err
        if not request.confirmed:
            return ToolResult.failure(
                ErrorCode.VALIDATION_ERROR,
                "Caller confirmation is required before cancelling an appointment.",
            )
        if self._repository is None:
            return ToolResult.failure(
                ErrorCode.EXTERNAL_SERVICE_UNAVAILABLE,
                "Booking storage is unavailable.",
            )

        current = self._repository.get_by_booking_id(request.booking_id)
        if current is None:
            return ToolResult.failure(
                ErrorCode.RESOURCE_NOT_FOUND,
                f"Booking '{request.booking_id}' was not found.",
            )
        if not DefaultSchedulingService._caller_matches_booking(current, ctx.caller_id):
            return ToolResult.failure(
                ErrorCode.AUTHORIZATION_DENIED,
                "You are not authorized to cancel this booking.",
            )

        try:
            cancelled = self._repository.cancel_booking(
                booking_id=request.booking_id,
                reason=request.reason,
            )
            if (
                self._calendar is not None
                and current.get("event_id")
                and not bool(cancelled.get("_already_cancelled", False))
            ):
                ev_id = str(current["event_id"])
                if not ev_id.startswith("local-"):
                    self._calendar.delete_event(ev_id)
            return ToolResult.success(
                {
                    "booking_id": cancelled["booking_id"],
                    "event_id": cancelled.get("event_id"),
                    "caller_name": cancelled.get("caller_name", current.get("caller_name", "")),
                    "purpose": cancelled.get("purpose", current.get("purpose", "")),
                    "start_at": cancelled.get("start_at", current.get("start_at", "")),
                    "end_at": cancelled.get("end_at", current.get("end_at", "")),
                    "status": cancelled["status"],
                    "already_cancelled": bool(cancelled.get("_already_cancelled", False)),
                    "message": f"Cancelled booking {cancelled['booking_id']}.",
                }
            )
        except AppError as exc:
            return ToolResult.from_exception(exc)
        except Exception as exc:
            return ToolResult.from_exception(exc)

    def attach_call_summary(
        self,
        ctx: RequestContext,
        event_id: str,
        summary: str,
    ) -> ToolResult:
        if not event_id.strip():
            return ToolResult.failure(ErrorCode.VALIDATION_ERROR, "event_id is required.")
        if self._calendar is None:
            return ToolResult.success({"event_id": event_id, "skipped": True})
        try:
            self._calendar.add_call_summary(event_id, summary)
            return ToolResult.success({"event_id": event_id})
        except AppError as exc:
            return ToolResult.from_exception(exc)
        except Exception as exc:
            return ToolResult.from_exception(exc)
