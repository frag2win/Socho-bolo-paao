"""Mock HandoffService for independent testing."""

from __future__ import annotations

from typing import Any

from app.contracts.common import ToolResult
from app.contracts.context import RequestContext
from app.contracts.handoff import HandoffRequest
from app.core.errors import ErrorCode


class MockHandoffService:
    """In-memory mock recording handoff requests."""

    def __init__(self, *, fail_with: ErrorCode | None = None) -> None:
        self.fail_with = fail_with
        self.requests: list[dict[str, Any]] = []

    def request_handoff(self, ctx: RequestContext, request: HandoffRequest) -> ToolResult:
        self.requests.append({"request_id": ctx.request_id, **request.model_dump()})
        if self.fail_with is not None:
            return ToolResult.failure(self.fail_with, "Mock handoff failure.")
        return ToolResult.success(
            {
                "ticket_id": f"handoff-{len(self.requests)}",
                "status": "queued",
                "message": "A team member will follow up shortly.",
            }
        )
