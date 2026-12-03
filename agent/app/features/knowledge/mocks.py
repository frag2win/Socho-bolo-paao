"""Mock KnowledgeService for independent testing."""

from __future__ import annotations

from typing import Any

from app.contracts.common import ToolResult
from app.contracts.context import RequestContext
from app.contracts.knowledge import KnowledgeChunk, KnowledgeQueryRequest
from app.core.errors import ErrorCode


class MockKnowledgeService:
    """In-memory mock returning canned knowledge chunks."""

    def __init__(
        self,
        chunks: list[KnowledgeChunk] | None = None,
        *,
        fail_with: ErrorCode | None = None,
    ) -> None:
        self.chunks = list(chunks or [])
        self.fail_with = fail_with
        self.queries: list[dict[str, Any]] = []

    def search(self, ctx: RequestContext, request: KnowledgeQueryRequest) -> ToolResult:
        self.queries.append(request.model_dump())
        if self.fail_with is not None:
            return ToolResult.failure(self.fail_with, "Mock knowledge failure.")
        matched = [c.model_dump() for c in self.chunks[: request.top_k]]
        return ToolResult.success({"chunks": matched, "count": len(matched)})
