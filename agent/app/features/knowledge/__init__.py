"""Knowledge Base and RAG feature (foundation)."""

from app.features.knowledge.mocks import MockKnowledgeService
from app.features.knowledge.service import UnconfiguredKnowledgeService

__all__ = ["MockKnowledgeService", "UnconfiguredKnowledgeService"]
