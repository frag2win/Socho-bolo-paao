"""Mock and in-memory implementations for independent scheduling tests."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from app.contracts.common import ToolResult
from app.contracts.context import RequestContext
from app.contracts.scheduling import BookAppointmentRequest, CheckAvailabilityRequest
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
                "event_id": "mock-event-1",
                "message": f"Booked: {request.purpose} for {request.name}.",
            }
        )

    def attach_call_summary(self, ctx: RequestContext, event_id: str, summary: str) -> ToolResult:
        self.calls.append(("attach_call_summary", {"event_id": event_id, "summary": summary}))
        if self.fail_with is not None:
            return ToolResult.failure(self.fail_with, "Mock summary failure.")
        return ToolResult.success({"event_id": event_id})
