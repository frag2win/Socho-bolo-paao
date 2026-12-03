"""Shared knowledge base schema, loading, and chunking."""

from app.infrastructure.knowledge.catalog import (
    KnowledgeBaseError,
    KnowledgeCatalog,
    default_kb_path,
    load_catalog,
    load_knowledge_base,
)
from app.infrastructure.knowledge.chunking import RetrievalChunk, build_chunks
from app.infrastructure.knowledge.models import (
    BusinessInfo,
    FaqRecord,
    HoursRecord,
    KnowledgeBase,
    PolicyRecord,
    ProviderRecord,
    ServiceRecord,
)
from app.infrastructure.knowledge.text import canonical_tokens, normalize_key, tokenize

__all__ = [
    "BusinessInfo",
    "FaqRecord",
    "HoursRecord",
    "KnowledgeBase",
    "KnowledgeBaseError",
    "KnowledgeCatalog",
    "PolicyRecord",
    "ProviderRecord",
    "RetrievalChunk",
    "ServiceRecord",
    "build_chunks",
    "canonical_tokens",
    "default_kb_path",
    "load_catalog",
    "load_knowledge_base",
    "normalize_key",
    "tokenize",
]
