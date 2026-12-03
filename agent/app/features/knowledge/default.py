"""Default, deterministic KnowledgeService backed by the local JSON knowledge base."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from app.contracts.common import ToolResult
from app.contracts.context import RequestContext
from app.contracts.knowledge import KnowledgeChunk, KnowledgeQueryRequest
from app.core.errors import ErrorCode
from app.features.knowledge.retriever import LexicalRetriever, ScoredChunk
from app.infrastructure.knowledge import (
    KnowledgeBase,
    KnowledgeBaseError,
    KnowledgeCatalog,
    build_chunks,
    default_kb_path,
    load_catalog,
)

DEFAULT_FALLBACK_MESSAGE = "I don't have that information."
DEFAULT_MIN_SCORE = 0.12
MIN_SCORE_ENV = "KNOWLEDGE_MIN_SCORE"

_CATEGORY_ALIASES: dict[str, str] = {
    "business": "general",
    "general": "general",
    "hour": "hours",
    "hours": "hours",
    "timing": "hours",
    "timings": "hours",
    "schedule": "hours",
    "service": "services",
    "services": "services",
    "treatment": "services",
    "treatments": "services",
    "provider": "providers",
    "providers": "providers",
    "doctor": "providers",
    "doctors": "providers",
    "staff": "providers",
    "policy": "policies",
    "policies": "policies",
    "faq": "faqs",
    "faqs": "faqs",
}


class DefaultKnowledgeService:
    """Retrieval-only knowledge service: returns evidence, never generated answers."""

    def __init__(
        self,
        catalog: KnowledgeCatalog | None,
        *,
        load_error: str | None = None,
        min_score: float = DEFAULT_MIN_SCORE,
        fallback_message: str = DEFAULT_FALLBACK_MESSAGE,
    ) -> None:
        self._catalog = catalog
        self._load_error = load_error
        self._min_score = min(1.0, max(0.0, min_score))
        self._fallback_message = fallback_message
        self._retriever = (
            LexicalRetriever(build_chunks(catalog.knowledge)) if catalog is not None else None
        )

    @property
    def catalog(self) -> KnowledgeCatalog | None:
        return self._catalog

    @property
    def min_score(self) -> float:
        return self._min_score

    @property
    def is_available(self) -> bool:
        return self._retriever is not None

    @classmethod
    def from_knowledge(cls, knowledge: KnowledgeBase, **kwargs: Any) -> DefaultKnowledgeService:
        return cls(KnowledgeCatalog(knowledge), **kwargs)

    @classmethod
    def from_path(cls, path: str | Path | None = None, **kwargs: Any) -> DefaultKnowledgeService:
        """Load from an explicit path; raises `KnowledgeBaseError` on failure."""

        return cls(load_catalog(path), **kwargs)

    def search(self, ctx: RequestContext, request: KnowledgeQueryRequest) -> ToolResult:
        del ctx  # retrieval is stateless and does not need caller correlation data

        query = request.query.strip()
        if not query:
            return ToolResult.failure(
                ErrorCode.VALIDATION_ERROR, "Knowledge query must not be empty."
            )

        category, recognized = self._normalize_category(request.category)
        if not recognized:
            return self._no_evidence(query, request.category)

        if self._retriever is None:
            return ToolResult.failure(
                ErrorCode.EXTERNAL_SERVICE_UNAVAILABLE,
                "Knowledge base is unavailable.",
                retryable=True,
            )

        hits = self._retriever.search(
            query,
            top_k=request.top_k,
            category=category,
            min_score=self._min_score,
        )
        return self._format_hits(query, category, hits)

    def _no_evidence(self, query: str, category: str | None) -> ToolResult:
        return ToolResult.success(
            {
                "query": query,
                "category": category,
                "found": False,
                "message": self._fallback_message,
                "fallback_message": self._fallback_message,
                "chunks": [],
                "count": 0,
                "top_score": 0.0,
            }
        )

    def _format_hits(self, query: str, category: str | None, hits: list[ScoredChunk]) -> ToolResult:
        if not hits:
            return self._no_evidence(query, category)

        chunks = [
            KnowledgeChunk(
                chunk_id=hit.chunk.chunk_id,
                source=hit.chunk.source,
                content=hit.chunk.speakable,
                score=round(hit.score, 4),
            ).model_dump()
            for hit in hits
        ]
        top = hits[0]
        return ToolResult.success(
            {
                "query": query,
                "category": category,
                "found": True,
                "message": top.chunk.speakable,
                "fallback_message": self._fallback_message,
                "chunks": chunks,
                "count": len(chunks),
                "top_score": round(top.score, 4),
            }
        )

    def _normalize_category(self, category: str | None) -> tuple[str | None, bool]:
        """Return the canonical category and whether the caller's value was valid."""

        if category is None:
            return None, True
        wanted = category.strip().lower()
        if not wanted:
            return None, True
        normalized = _CATEGORY_ALIASES.get(wanted)
        if normalized is None:
            return None, False
        allowed = self._retriever.categories if self._retriever is not None else set()
        if allowed and normalized not in allowed:
            return None, False
        return normalized, True


def read_min_score(default: float = DEFAULT_MIN_SCORE) -> float:
    """Read the retrieval threshold from the environment with a safe fallback."""

    raw = os.getenv(MIN_SCORE_ENV, "").strip()
    if not raw:
        return default
    try:
        return min(1.0, max(0.0, float(raw)))
    except ValueError:
        return default


def build_knowledge_service(
    *,
    kb_path: str | Path | None = None,
    min_score: float | None = None,
) -> DefaultKnowledgeService:
    """Build the production knowledge service without raising at startup.

    A missing or malformed knowledge base is surfaced as a controlled
    `EXTERNAL_SERVICE_UNAVAILABLE` failure on each search, so the rest of the
    agent keeps running (and can abstain safely).
    """

    threshold = read_min_score() if min_score is None else min_score
    try:
        catalog = load_catalog(kb_path if kb_path is not None else default_kb_path())
    except KnowledgeBaseError as exc:
        return DefaultKnowledgeService(None, load_error=str(exc), min_score=threshold)
    return DefaultKnowledgeService(catalog, min_score=threshold)
