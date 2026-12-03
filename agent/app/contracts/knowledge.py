"""Public contracts for the Knowledge Base and RAG feature."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from pydantic import BaseModel, Field

from app.contracts.common import ToolResult
from app.contracts.context import RequestContext


class KnowledgeQueryRequest(BaseModel):
    """Input for retrieving knowledge base snippets."""

    query: str = Field(min_length=1, max_length=500)
    top_k: int = Field(default=3, ge=1, le=20)
    category: str | None = Field(default=None, max_length=64)


class KnowledgeChunk(BaseModel):
    """A single retrieved knowledge snippet."""

    chunk_id: str
    source: str
    content: str
    score: float = Field(ge=0.0, le=1.0)


@runtime_checkable
class KnowledgeService(Protocol):
    """Public interface for knowledge base retrieval."""

    def search(
        self,
        ctx: RequestContext,
        request: KnowledgeQueryRequest,
    ) -> ToolResult:
        """Retrieve relevant knowledge snippets for a caller question."""
        ...
