"""Voice conversation orchestrator delegating to feature interfaces."""

from __future__ import annotations

from typing import Any

from pydantic import ValidationError as PydanticValidationError

from app.contracts.common import ToolResult
from app.contracts.context import RequestContext
from app.contracts.handoff import HandoffPriority, HandoffRequest
from app.contracts.knowledge import KnowledgeQueryRequest
from app.contracts.mcp import McpToolCallRequest
from app.contracts.scheduling import BookAppointmentRequest, CheckAvailabilityRequest
from app.core.errors import ErrorCode
from app.core.logging import get_logger
from app.dependencies.container import ServiceContainer

logger = get_logger(__name__)


class VoiceOrchestrator:
    """Coordinates voice tool calls across independent feature services."""

    def __init__(self, services: ServiceContainer) -> None:
        self._services = services

    def check_availability(
        self,
        ctx: RequestContext,
        *,
        date: str,
        time: str | None = None,
        duration_minutes: int = 30,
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
                confirmed=confirmed,
            )
        except PydanticValidationError:
            return ToolResult.failure(
                ErrorCode.VALIDATION_ERROR,
                "Invalid booking details provided.",
            )
        return self._services.scheduling.book_appointment(ctx, req)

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
