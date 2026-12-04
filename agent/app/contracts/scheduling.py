"""Public contracts for the appointment scheduling feature."""

from __future__ import annotations

from typing import Literal, Protocol, runtime_checkable

from pydantic import BaseModel, Field

from app.contracts.common import ToolResult
from app.contracts.context import RequestContext

BookingStatus = Literal["confirmed", "cancelled"]


class CheckAvailabilityRequest(BaseModel):
    """Input for checking slot availability or listing open times on a date."""

    date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    time: str | None = Field(default=None, pattern=r"^\d{2}:\d{2}$")
    duration_minutes: int = Field(default=30, ge=5, le=240)
    provider: str | None = Field(default=None, max_length=120)


class BookAppointmentRequest(BaseModel):
    """Input for booking a confirmed appointment."""

    name: str = Field(min_length=1, max_length=120)
    date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    time: str = Field(pattern=r"^\d{2}:\d{2}$")
    purpose: str = Field(min_length=1, max_length=200)
    duration_minutes: int = Field(default=30, ge=5, le=240)
    email: str | None = Field(default=None, max_length=254)
    provider: str | None = Field(default=None, max_length=120)
    confirmed: bool = False
    idempotency_key: str | None = Field(default=None, min_length=1, max_length=128)


class ListBookingsRequest(BaseModel):
    """Input for listing bookings belonging to the verified caller."""

    status: BookingStatus | None = None


class RescheduleAppointmentRequest(BaseModel):
    """Input for rescheduling an existing confirmed booking."""

    booking_id: str = Field(min_length=1, max_length=128)
    new_date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    new_time: str = Field(pattern=r"^\d{2}:\d{2}$")
    duration_minutes: int | None = Field(default=None, ge=5, le=240)
    confirmed: bool = False


class CancelAppointmentRequest(BaseModel):
    """Input for cancelling an existing booking."""

    booking_id: str = Field(min_length=1, max_length=128)
    reason: str | None = Field(default=None, max_length=500)
    confirmed: bool = False


@runtime_checkable
class SchedulingService(Protocol):
    """Public interface for appointment scheduling."""

    def check_availability(
        self,
        ctx: RequestContext,
        request: CheckAvailabilityRequest,
    ) -> ToolResult:
        """Check whether a specific slot is available or list open slots for a day."""
        ...

    def book_appointment(
        self,
        ctx: RequestContext,
        request: BookAppointmentRequest,
    ) -> ToolResult:
        """Book an appointment after explicit caller confirmation."""
        ...

    def list_bookings(
        self,
        ctx: RequestContext,
        request: ListBookingsRequest,
    ) -> ToolResult:
        """List bookings for a verified caller."""
        ...

    def reschedule_appointment(
        self,
        ctx: RequestContext,
        request: RescheduleAppointmentRequest,
    ) -> ToolResult:
        """Reschedule an existing booking for a verified caller."""
        ...

    def cancel_appointment(
        self,
        ctx: RequestContext,
        request: CancelAppointmentRequest,
    ) -> ToolResult:
        """Cancel an existing booking for a verified caller."""
        ...

    def attach_call_summary(
        self,
        ctx: RequestContext,
        event_id: str,
        summary: str,
    ) -> ToolResult:
        """Attach a post-call summary to a booked appointment."""
        ...
