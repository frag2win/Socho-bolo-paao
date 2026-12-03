"""Knowledge service foundation (does not pretend RAG is implemented)."""

from app.contracts.common import ToolResult
from app.contracts.context import RequestContext
from app.contracts.knowledge import KnowledgeQueryRequest
from app.core.errors import ErrorCode


class UnconfiguredKnowledgeService:
    """Placeholder KnowledgeService until the RAG pipeline is implemented."""

    def search(self, ctx: RequestContext, request: KnowledgeQueryRequest) -> ToolResult:
        return ToolResult.failure(
            ErrorCode.EXTERNAL_SERVICE_UNAVAILABLE,
            "Knowledge base search is not configured yet.",
            retryable=False,
        )
