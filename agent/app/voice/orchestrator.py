"""Voice conversation orchestrator delegating to feature interfaces."""

from __future__ import annotations

from typing import Any

from pydantic import ValidationError as PydanticValidationError

from app.contracts.common import ToolResult
from app.contracts.context import RequestContext
from app.contracts.handoff import HandoffPriority, HandoffRequest
from app.contracts.knowledge import KnowledgeQueryRequest
from app.contracts.mcp import McpToolCallRequest
from app.contracts.scheduling import (
    BookAppointmentRequest,
    BookingStatus,
    CancelAppointmentRequest,
    CheckAvailabilityRequest,
    ListBookingsRequest,
    RescheduleAppointmentRequest,
)
from app.core.errors import ErrorCode
from app.core.logging import get_logger
from app.dependencies.container import ServiceContainer
from app.voice.state import ConversationState, SupportedLocale

logger = get_logger(__name__)


class VoiceOrchestrator:
    """Coordinates voice tool calls, conversation state, and routing across feature services."""

    def __init__(self, services: ServiceContainer) -> None:
        self._services = services
        self._sessions: dict[str, ConversationState] = {}

    def get_state(self, session_id: str) -> ConversationState:
        """Return or initialize the ConversationState for a voice session."""
        if session_id not in self._sessions:
            self._sessions[session_id] = ConversationState(session_id=session_id)
        return self._sessions[session_id]

    def end_session(self, session_id: str) -> None:
        """Evict conversation state once a voice session shuts down."""
        self._sessions.pop(session_id, None)

    def set_language(self, session_id: str, locale: str) -> SupportedLocale:
        """Switch active conversation language ('en' or 'hi') for the session."""
        return self.get_state(session_id).set_locale(locale)

    def update_booking_draft(
        self,
        session_id: str,
        *,
        name: str | None = None,
        date: str | None = None,
        time: str | None = None,
        purpose: str | None = None,
        duration_minutes: int | None = None,
        email: str | None = None,
    ) -> bool:
        """Update in-progress booking details; returns True on mid-turn correction."""
        return self.get_state(session_id).update_booking_draft(
            name=name,
            date=date,
            time=time,
            purpose=purpose,
            duration_minutes=duration_minutes,
            email=email,
        )

    def build_confirmation_prompt(self, session_id: str) -> str:
        """Build a single-sentence confirmation prompt in the session's active language."""
        state = self.get_state(session_id)
        draft = state.pending_booking
        if not draft.is_complete():
            if state.locale == "hi":
                return "Kripya apna naam, appointment ka kaam, tareekh aur samay batayein."
            return "Please share your name, purpose, preferred date, and time so I can confirm."

        email_part_en = f", with an invite to {draft.email}" if draft.email else ""
        email_part_hi = f", aur email invite {draft.email} par" if draft.email else ""
        if state.locale == "hi":
            return (
                f"Kya main {draft.name} ke liye {draft.date} ko {draft.time} baje "
                f"{draft.purpose} ki appointment book kar doon{email_part_hi}?"
            )
        return (
            f"Just to confirm, should I book {draft.purpose} for {draft.name} "
            f"on {draft.date} at {draft.time}{email_part_en}?"
        )

    def check_availability(
        self,
        ctx: RequestContext,
        *,
        date: str,
        time: str | None = None,
        duration_minutes: int = 30,
        provider: str | None = None,
    ) -> ToolResult:
        if self._services.scheduling is None:
            return ToolResult.failure(
                ErrorCode.EXTERNAL_SERVICE_UNAVAILABLE,
                "Appointment scheduling is currently unavailable.",
                retryable=True,
            )
        try:
            req = CheckAvailabilityRequest(
                date=date,
                time=time,
                duration_minutes=duration_minutes,
                provider=provider,
            )
        except PydanticValidationError:
            return ToolResult.failure(
                ErrorCode.VALIDATION_ERROR,
                "Invalid date or time format. Use YYYY-MM-DD and 24-hour HH:MM.",
            )
        return self._services.scheduling.check_availability(ctx, req)

    def book_appointment(
        self,
        ctx: RequestContext,
        *,
        name: str,
        date: str,
        time: str,
        purpose: str,
        duration_minutes: int = 30,
        email: str | None = None,
        provider: str | None = None,
        confirmed: bool = False,
    ) -> ToolResult:
        if self._services.scheduling is None:
            return ToolResult.failure(
                ErrorCode.EXTERNAL_SERVICE_UNAVAILABLE,
                "Appointment scheduling is currently unavailable.",
                retryable=True,
            )
        try:
            req = BookAppointmentRequest(
                name=name,
                date=date,
                time=time,
                purpose=purpose,
                duration_minutes=duration_minutes,
                email=email,
                provider=provider,
                confirmed=confirmed,
            )
        except PydanticValidationError:
            return ToolResult.failure(
                ErrorCode.VALIDATION_ERROR,
                "Invalid booking details provided.",
            )
        result = self._services.scheduling.book_appointment(ctx, req)
        if result.ok and result.data and result.data.get("event_id") and ctx.session_id:
            self.get_state(ctx.session_id).record_booked_event(str(result.data["event_id"]))
        return result

    def attach_call_summary(
        self,
        ctx: RequestContext,
        *,
        event_id: str,
        summary: str,
    ) -> ToolResult:
        if self._services.scheduling is None:
            return ToolResult.failure(
                ErrorCode.EXTERNAL_SERVICE_UNAVAILABLE,
                "Appointment scheduling is currently unavailable.",
            )
        return self._services.scheduling.attach_call_summary(ctx, event_id, summary)

    def list_bookings(
        self,
        ctx: RequestContext,
        *,
        status: BookingStatus | None = None,
    ) -> ToolResult:
        if self._services.scheduling is None:
            return ToolResult.failure(
                ErrorCode.EXTERNAL_SERVICE_UNAVAILABLE,
                "Appointment scheduling is currently unavailable.",
                retryable=True,
            )
        try:
            req = ListBookingsRequest(status=status)
        except PydanticValidationError:
            return ToolResult.failure(ErrorCode.VALIDATION_ERROR, "Invalid booking filter.")
        return self._services.scheduling.list_bookings(ctx, req)

    def reschedule_appointment(
        self,
        ctx: RequestContext,
        *,
        booking_id: str,
        new_date: str,
        new_time: str,
        duration_minutes: int | None = None,
        confirmed: bool = False,
    ) -> ToolResult:
        if self._services.scheduling is None:
            return ToolResult.failure(
                ErrorCode.EXTERNAL_SERVICE_UNAVAILABLE,
                "Appointment scheduling is currently unavailable.",
                retryable=True,
            )
        try:
            req = RescheduleAppointmentRequest(
                booking_id=booking_id,
                new_date=new_date,
                new_time=new_time,
                duration_minutes=duration_minutes,
                confirmed=confirmed,
            )
        except PydanticValidationError:
            return ToolResult.failure(
                ErrorCode.VALIDATION_ERROR,
                "Invalid reschedule details. Provide booking ID, YYYY-MM-DD date, and HH:MM time.",
            )
        return self._services.scheduling.reschedule_appointment(ctx, req)

    def cancel_appointment(
        self,
        ctx: RequestContext,
        *,
        booking_id: str,
        reason: str | None = None,
        confirmed: bool = False,
    ) -> ToolResult:
        if self._services.scheduling is None:
            return ToolResult.failure(
                ErrorCode.EXTERNAL_SERVICE_UNAVAILABLE,
                "Appointment scheduling is currently unavailable.",
                retryable=True,
            )
        try:
            req = CancelAppointmentRequest(
                booking_id=booking_id,
                reason=reason,
                confirmed=confirmed,
            )
        except PydanticValidationError:
            return ToolResult.failure(
                ErrorCode.VALIDATION_ERROR,
                "Invalid cancellation details provided.",
            )
        return self._services.scheduling.cancel_appointment(ctx, req)

    def search_knowledge(
        self,
        ctx: RequestContext,
        *,
        query: str,
        top_k: int = 3,
        category: str | None = None,
    ) -> ToolResult:
        if self._services.knowledge is None:
            return ToolResult.failure(
                ErrorCode.EXTERNAL_SERVICE_UNAVAILABLE,
                "Knowledge base search is currently unavailable.",
            )
        try:
            req = KnowledgeQueryRequest(query=query, top_k=top_k, category=category)
        except PydanticValidationError:
            return ToolResult.failure(ErrorCode.VALIDATION_ERROR, "Invalid knowledge query.")
        return self._services.knowledge.search(ctx, req)

    def request_handoff(
        self,
        ctx: RequestContext,
        *,
        reason: str,
        summary: str,
        priority: HandoffPriority = "normal",
        callback_contact: str | None = None,
    ) -> ToolResult:
        if self._services.handoff is None:
            return ToolResult.failure(
                ErrorCode.EXTERNAL_SERVICE_UNAVAILABLE,
                "Human handoff is currently unavailable.",
            )
        try:
            req = HandoffRequest(
                reason=reason,
                summary=summary,
                priority=priority,
                callback_contact=callback_contact,
            )
        except PydanticValidationError:
            return ToolResult.failure(ErrorCode.VALIDATION_ERROR, "Invalid handoff request.")
        return self._services.handoff.request_handoff(ctx, req)

    def call_mcp_tool(
        self,
        ctx: RequestContext,
        *,
        tool_name: str,
        arguments: dict[str, Any] | None = None,
    ) -> ToolResult:
        if self._services.mcp is None:
            return ToolResult.failure(
                ErrorCode.EXTERNAL_SERVICE_UNAVAILABLE,
                "MCP tool integration is currently unavailable.",
            )
        try:
            req = McpToolCallRequest(tool_name=tool_name, arguments=arguments or {})
        except PydanticValidationError:
            return ToolResult.failure(ErrorCode.VALIDATION_ERROR, "Invalid MCP tool request.")
        return self._services.mcp.call_tool(ctx, req)

    def route_tool(
        self,
        ctx: RequestContext,
        *,
        tool_name: str,
        arguments: dict[str, Any] | None = None,
    ) -> ToolResult:
        """Route a named tool call to the appropriate feature service or MCP fallback."""
        args = arguments or {}
        if tool_name == "check_availability":
            return self.check_availability(
                ctx,
                date=str(args.get("date", "")),
                time=args.get("time"),
                duration_minutes=int(args.get("duration_minutes", 30)),
            )
        if tool_name == "book_appointment":
            return self.book_appointment(
                ctx,
                name=str(args.get("name", "")),
                date=str(args.get("date", "")),
                time=str(args.get("time", "")),
                purpose=str(args.get("purpose", "")),
                duration_minutes=int(args.get("duration_minutes", 30)),
                email=args.get("email"),
                confirmed=bool(args.get("confirmed", False)),
            )
        if tool_name == "attach_call_summary":
            return self.attach_call_summary(
                ctx,
                event_id=str(args.get("event_id", "")),
                summary=str(args.get("summary", "")),
            )
        if tool_name == "list_bookings":
            return self.list_bookings(ctx, status=args.get("status"))
        if tool_name == "reschedule_appointment":
            return self.reschedule_appointment(
                ctx,
                booking_id=str(args.get("booking_id", "")),
                new_date=str(args.get("new_date", "")),
                new_time=str(args.get("new_time", "")),
                duration_minutes=args.get("duration_minutes"),
                confirmed=bool(args.get("confirmed", False)),
            )
        if tool_name == "cancel_appointment":
            return self.cancel_appointment(
                ctx,
                booking_id=str(args.get("booking_id", "")),
                reason=args.get("reason"),
                confirmed=bool(args.get("confirmed", False)),
            )
        if tool_name == "search_knowledge":
            return self.search_knowledge(
                ctx,
                query=str(args.get("query", "")),
                top_k=int(args.get("top_k", 3)),
                category=args.get("category"),
            )
        if tool_name == "request_handoff":
            return self.request_handoff(
                ctx,
                reason=str(args.get("reason", "")),
                summary=str(args.get("summary", "")),
                priority=args.get("priority", "normal"),
                callback_contact=args.get("callback_contact"),
            )
        return self.call_mcp_tool(ctx, tool_name=tool_name, arguments=args)
