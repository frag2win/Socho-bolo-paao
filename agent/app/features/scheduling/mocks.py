"""Mock and in-memory implementations for independent scheduling tests."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from app.contracts.common import ToolResult
from app.contracts.context import RequestContext
from app.contracts.scheduling import (
    BookAppointmentRequest,
    CancelAppointmentRequest,
    CheckAvailabilityRequest,
    ListBookingsRequest,
    RescheduleAppointmentRequest,
)
from app.core.errors import ErrorCode


class InMemoryCalendarGateway:
    """In-memory CalendarGateway for offline unit and integration tests."""

    def __init__(self, busy: list[tuple[datetime, datetime]] | None = None) -> None:
        self.busy: list[tuple[datetime, datetime]] = list(busy or [])
        self.created: list[dict[str, Any]] = []
        self.summaries: list[tuple[str, str]] = []

    def busy_intervals(self, start: datetime, end: datetime) -> list[tuple[datetime, datetime]]:
        return [(b0, b1) for b0, b1 in self.busy if b0 < end and b1 > start]

    def create_event(
        self,
        *,
        summary: str,
        start: datetime,
        duration: timedelta,
        description: str = "",
        attendee_email: str | None = None,
    ) -> dict[str, Any]:
        event_id = f"mock-event-{len(self.created) + 1}"
        self.created.append(
            {
                "id": event_id,
                "summary": summary,
                "start": start,
                "end": start + duration,
                "description": description,
                "attendee": attendee_email,
            }
        )
        self.busy.append((start, start + duration))
        return {"id": event_id}

    def add_call_summary(self, event_id: str, summary: str) -> None:
        self.summaries.append((event_id, summary))

    def update_event(
        self,
        event_id: str,
        *,
        start: datetime,
        duration: timedelta,
    ) -> dict[str, Any]:
        new_end = start + duration
        for item in self.created:
            if item["id"] == event_id:
                old_pair = (item["start"], item["end"])
                if old_pair in self.busy:
                    self.busy.remove(old_pair)
                item["start"] = start
                item["end"] = new_end
                self.busy.append((start, new_end))
                return {"id": event_id}
        self.busy.append((start, new_end))
        return {"id": event_id}

    def delete_event(self, event_id: str) -> None:
        for idx, item in enumerate(self.created):
            if item["id"] == event_id:
                old_pair = (item["start"], item["end"])
                if old_pair in self.busy:
                    self.busy.remove(old_pair)
                self.created.pop(idx)
                return


class MockSchedulingService:
    """Configurable mock SchedulingService for orchestrator tests."""

    def __init__(self, *, fail_with: ErrorCode | None = None) -> None:
        self.fail_with = fail_with
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def check_availability(
        self, ctx: RequestContext, request: CheckAvailabilityRequest
    ) -> ToolResult:
        self.calls.append(("check_availability", request.model_dump()))
        if self.fail_with is not None:
            return ToolResult.failure(self.fail_with, "Mock scheduling failure.")
        return ToolResult.success({"available": True, "message": f"{request.date} is available."})

    def book_appointment(self, ctx: RequestContext, request: BookAppointmentRequest) -> ToolResult:
        self.calls.append(("book_appointment", request.model_dump()))
        if self.fail_with is not None:
            return ToolResult.failure(self.fail_with, "Mock booking failure.")
        if not request.confirmed:
            return ToolResult.failure(ErrorCode.VALIDATION_ERROR, "Confirmation required.")
        return ToolResult.success(
            {
                "booking_id": "bkg-mock-1",
                "event_id": "mock-event-1",
                "message": f"Booked: {request.purpose} for {request.name}.",
            }
        )

    def list_bookings(self, ctx: RequestContext, request: ListBookingsRequest) -> ToolResult:
        self.calls.append(("list_bookings", request.model_dump()))
        if self.fail_with is not None:
            return ToolResult.failure(self.fail_with, "Mock list failure.")
        if not ctx.is_verified:
            return ToolResult.failure(ErrorCode.AUTHENTICATION_REQUIRED, "Verification required.")
        return ToolResult.success(
            {"bookings": [], "count": 0, "message": "You have no appointments on file."}
        )

    def reschedule_appointment(
        self, ctx: RequestContext, request: RescheduleAppointmentRequest
    ) -> ToolResult:
        self.calls.append(("reschedule_appointment", request.model_dump()))
        if self.fail_with is not None:
            return ToolResult.failure(self.fail_with, "Mock reschedule failure.")
        if not ctx.is_verified:
            return ToolResult.failure(ErrorCode.AUTHENTICATION_REQUIRED, "Verification required.")
        if not request.confirmed:
            return ToolResult.failure(ErrorCode.VALIDATION_ERROR, "Confirmation required.")
        return ToolResult.success(
            {
                "booking_id": request.booking_id,
                "message": f"Rescheduled booking {request.booking_id}.",
            }
        )

    def cancel_appointment(
        self, ctx: RequestContext, request: CancelAppointmentRequest
    ) -> ToolResult:
        self.calls.append(("cancel_appointment", request.model_dump()))
        if self.fail_with is not None:
            return ToolResult.failure(self.fail_with, "Mock cancel failure.")
        if not ctx.is_verified:
            return ToolResult.failure(ErrorCode.AUTHENTICATION_REQUIRED, "Verification required.")
        if not request.confirmed:
            return ToolResult.failure(ErrorCode.VALIDATION_ERROR, "Confirmation required.")
        return ToolResult.success(
            {
                "booking_id": request.booking_id,
                "status": "cancelled",
                "message": f"Cancelled booking {request.booking_id}.",
            }
        )

    def attach_call_summary(self, ctx: RequestContext, event_id: str, summary: str) -> ToolResult:
        self.calls.append(("attach_call_summary", {"event_id": event_id, "summary": summary}))
        if self.fail_with is not None:
            return ToolResult.failure(self.fail_with, "Mock summary failure.")
        return ToolResult.success({"event_id": event_id})
