"""Public contracts for the Human Handoff feature."""

from __future__ import annotations

from typing import Literal, Protocol, runtime_checkable

from pydantic import BaseModel, Field

from app.contracts.common import ToolResult
from app.contracts.context import RequestContext

HandoffPriority = Literal["low", "normal", "high", "urgent"]


class HandoffRequest(BaseModel):
    """Input for escalating a call or creating a human follow-up ticket."""

    reason: str = Field(min_length=1, max_length=500)
    summary: str = Field(min_length=1, max_length=2000)
    priority: HandoffPriority = "normal"
    callback_contact: str | None = Field(default=None, max_length=254)


@runtime_checkable
class HandoffService(Protocol):
    """Public interface for human handoff / escalation."""

    def request_handoff(
        self,
        ctx: RequestContext,
        request: HandoffRequest,
    ) -> ToolResult:
        """Create a human handoff request."""
        ...
