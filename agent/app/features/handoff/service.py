"""Human handoff service foundation."""

from app.contracts.common import ToolResult
from app.contracts.context import RequestContext
from app.contracts.handoff import HandoffRequest
from app.core.errors import ErrorCode


class UnconfiguredHandoffService:
    """Placeholder HandoffService until handoff persistence/routing is implemented."""

    def request_handoff(self, ctx: RequestContext, request: HandoffRequest) -> ToolResult:
        return ToolResult.failure(
            ErrorCode.EXTERNAL_SERVICE_UNAVAILABLE,
            "Human handoff routing is not configured yet.",
            retryable=False,
        )
