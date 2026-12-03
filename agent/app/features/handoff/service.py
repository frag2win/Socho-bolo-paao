"""Human handoff service implementations."""

from app.contracts.common import ToolResult
from app.contracts.context import RequestContext
from app.contracts.handoff import HandoffRequest
from app.core.errors import ErrorCode
from app.core.logging import get_logger
from app.features.handoff.repository import SQLiteHandoffRepository

logger = get_logger(__name__)


class SQLiteHandoffService:
    """Persists handoff requests using SQLite."""

    def __init__(self, repository: SQLiteHandoffRepository) -> None:
        self._repository = repository

    def request_handoff(self, ctx: RequestContext, request: HandoffRequest) -> ToolResult:
        try:
            request_id = self._repository.create_request(ctx, request)
        except Exception as exc:
            logger.exception(
                "failed to persist handoff request",
                extra={"extra_fields": {"request_id": ctx.request_id}},
            )
            return ToolResult.from_exception(exc)

        return ToolResult.success(
            {
                "ticket_id": f"handoff-{request_id}",
                "status": "queued",
                "message": "A team member will follow up shortly.",
            }
        )


class UnconfiguredHandoffService:
    """Placeholder HandoffService until handoff persistence/routing is implemented."""

    def request_handoff(self, ctx: RequestContext, request: HandoffRequest) -> ToolResult:
        return ToolResult.failure(
            ErrorCode.EXTERNAL_SERVICE_UNAVAILABLE,
            "Human handoff routing is not configured yet.",
            retryable=False,
        )
