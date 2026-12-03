"""Knowledge Base and RAG feature (foundation)."""

from app.features.knowledge.default import DefaultKnowledgeService, build_knowledge_service
from app.features.knowledge.mocks import MockKnowledgeService
from app.features.knowledge.service import UnconfiguredKnowledgeService

__all__ = [
    "DefaultKnowledgeService",
    "MockKnowledgeService",
    "UnconfiguredKnowledgeService",
    "build_knowledge_service",
]
