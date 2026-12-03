"""Offline retrieval quality gate over a small curated evaluation set."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.contracts.context import RequestContext
from app.contracts.knowledge import KnowledgeQueryRequest
from app.features.knowledge.default import DefaultKnowledgeService

FIXTURES = Path(__file__).parents[1] / "fixtures" / "knowledge"
VALID_KB = FIXTURES / "kb.json"
EVAL_SET = FIXTURES / "eval.jsonl"

MIN_TOP1_ACCURACY = 0.80


def _load_cases() -> list[dict[str, object]]:
    cases: list[dict[str, object]] = []
    for line in EVAL_SET.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            cases.append(json.loads(line))
    return cases


def test_eval_set_has_supported_and_unsupported_questions():
    cases = _load_cases()
    assert len(cases) >= 20
    assert any(case["expected_chunk_id"] is None for case in cases)
    assert any(case["expected_chunk_id"] is not None for case in cases)


def test_top1_accuracy_meets_gate():
    service = DefaultKnowledgeService.from_path(VALID_KB)
    ctx = RequestContext(request_id="req-eval")
    cases = _load_cases()

    supported = [case for case in cases if case["expected_chunk_id"] is not None]
    correct = 0
    failures: list[str] = []
    for case in supported:
        query = str(case["query"])
        expected = str(case["expected_chunk_id"])
        result = service.search(ctx, KnowledgeQueryRequest(query=query))
        assert result.ok is True
        data = result.data or {}
        chunks = data.get("chunks") or []
        actual = chunks[0]["chunk_id"] if chunks and data.get("found") else None
        if actual == expected:
            correct += 1
        else:
            failures.append(f"{query!r}: expected {expected}, got {actual}")

    accuracy = correct / len(supported)
    assert accuracy >= MIN_TOP1_ACCURACY, (
        f"top-1 accuracy {accuracy:.0%} below {MIN_TOP1_ACCURACY:.0%}; failures: {failures}"
    )


def test_unsupported_questions_abstain():
    service = DefaultKnowledgeService.from_path(VALID_KB)
    ctx = RequestContext(request_id="req-eval")
    cases = [case for case in _load_cases() if case["expected_chunk_id"] is None]

    for case in cases:
        query = str(case["query"])
        result = service.search(ctx, KnowledgeQueryRequest(query=query))
        assert result.ok is True
        data = result.data or {}
        assert data.get("found") is False, (
            f"{query!r} should abstain but matched {data.get('chunks')}"
        )
        assert data.get("chunks") == []
        assert data.get("message") == "I don't have that information."


@pytest.mark.parametrize(
    "query",
    [
        "what are your hours on sunday",
        "how much does teeth whitening cost",
        "do you have parking",
    ],
)
def test_supported_queries_return_evidence_above_threshold(query: str):
    service = DefaultKnowledgeService.from_path(VALID_KB)
    result = service.search(
        RequestContext(request_id="req-eval"), KnowledgeQueryRequest(query=query)
    )

    assert result.ok is True
    data = result.data or {}
    assert data.get("found") is True
    assert data.get("top_score", 0.0) >= service.min_score
