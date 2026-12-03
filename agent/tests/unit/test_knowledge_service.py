"""Unit tests for DefaultKnowledgeService retrieval and fallback behaviour."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.contracts.context import RequestContext
from app.contracts.knowledge import KnowledgeQueryRequest, KnowledgeService
from app.core.errors import ErrorCode
from app.features.knowledge.default import DefaultKnowledgeService, build_knowledge_service
from app.features.knowledge.retriever import LexicalRetriever
from app.infrastructure.knowledge import build_chunks, load_catalog

FIXTURES = Path(__file__).parents[1] / "fixtures" / "knowledge"
VALID_KB = FIXTURES / "kb.json"


@pytest.fixture
def service() -> DefaultKnowledgeService:
    return DefaultKnowledgeService.from_path(VALID_KB)


def _search(service: DefaultKnowledgeService, query: str, **kwargs: object):
    ctx = RequestContext(request_id="req-test")
    return service.search(ctx, KnowledgeQueryRequest(query=query, **kwargs))  # type: ignore[arg-type]


def test_default_service_satisfies_contract(service: DefaultKnowledgeService):
    assert isinstance(service, KnowledgeService)
    assert service.is_available is True


def test_known_query_returns_evidence_and_message(service: DefaultKnowledgeService):
    result = _search(service, "what are your hours on sunday")

    assert result.ok is True
    assert result.data is not None
    assert result.data["found"] is True
    assert result.data["message"] == "We are closed on Sunday."
    assert result.data["chunks"][0]["chunk_id"] == "hours:sunday"
    assert result.data["chunks"][0]["source"].endswith("#hours/sunday")
    assert result.data["count"] == len(result.data["chunks"])
    assert result.data["count"] >= 1


def test_scores_are_bounded_and_sorted(service: DefaultKnowledgeService):
    result = _search(service, "how much does teeth whitening cost", top_k=3)

    assert result.data is not None
    chunks = result.data["chunks"]
    scores = [chunk["score"] for chunk in chunks]
    assert all(0.0 <= score <= 1.0 for score in scores)
    assert scores == sorted(scores, reverse=True)
    assert chunks[0]["chunk_id"] == "service:teeth-whitening"


def test_unknown_query_abstains_with_fallback(service: DefaultKnowledgeService):
    result = _search(service, "do you treat unicorns")

    assert result.ok is True
    assert result.data is not None
    assert result.data["found"] is False
    assert result.data["chunks"] == []
    assert result.data["count"] == 0
    assert result.data["message"] == "I don't have that information."
    assert result.data["fallback_message"] == result.data["message"]


def test_top_k_is_respected(service: DefaultKnowledgeService):
    result = _search(service, "what are your hours on sunday", top_k=2)

    assert result.data is not None
    assert len(result.data["chunks"]) <= 2


def test_category_filter_keeps_only_requested_category(service: DefaultKnowledgeService):
    result = _search(service, "when are you open", category="hours")

    assert result.data is not None
    assert result.data["found"] is True
    assert all(chunk["chunk_id"].startswith("hours:") for chunk in result.data["chunks"])


def test_unknown_category_returns_no_evidence(service: DefaultKnowledgeService):
    result = _search(service, "when are you open", category="astrology")

    assert result.ok is True
    assert result.data is not None
    assert result.data["found"] is False


def test_whitespace_only_query_is_a_validation_failure(service: DefaultKnowledgeService):
    result = _search(service, "   ")

    assert result.ok is False
    assert result.error is not None
    assert result.error.code == ErrorCode.VALIDATION_ERROR


def test_missing_knowledge_base_is_a_controlled_failure(tmp_path: Path):
    service = build_knowledge_service(kb_path=tmp_path / "missing.json")
    ctx = RequestContext(request_id="req-test")

    result = service.search(ctx, KnowledgeQueryRequest(query="hours"))

    assert service.is_available is False
    assert result.ok is False
    assert result.error is not None
    assert result.error.code == ErrorCode.EXTERNAL_SERVICE_UNAVAILABLE
    assert result.error.retryable is True


def test_build_knowledge_service_uses_bundled_seed():
    service = build_knowledge_service()

    assert service.is_available is True
    assert service.catalog is not None
    assert service.catalog.business.name == "Smile Dental Clinic"


def test_retriever_rejects_empty_corpus():
    with pytest.raises(ValueError, match="at least one chunk"):
        LexicalRetriever([])


def test_retriever_honours_min_coverage():
    catalog = load_catalog(VALID_KB)
    retriever = LexicalRetriever(build_chunks(catalog.knowledge), min_coverage=1.0)

    # "unicorns" is out of vocabulary, so a strict coverage threshold abstains.
    assert retriever.search("do you treat unicorns") == []
