"""Content-authoring helpers: stats, starter template, and offline evaluation.

These helpers are intentionally separate from the runtime service. They let the
content owner validate a candidate knowledge base and measure retrieval quality
before it is committed, without starting the MCP server or a voice session.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.features.knowledge.retriever import LexicalRetriever
from app.infrastructure.knowledge import KnowledgeBase, build_chunks
from app.infrastructure.knowledge.models import DAY_NAMES

DEFAULT_MIN_SCORE = 0.12
DEFAULT_MIN_ACCURACY = 0.80
DEFAULT_TOP_K = 3


@dataclass(frozen=True, slots=True)
class KnowledgeStats:
    """Human-readable counts and authoring warnings for one knowledge base."""

    business_name: str
    timezone: str
    total_days: int
    open_days: int
    closed_days: int
    services: int
    providers: int
    policies: int
    faqs: int
    chunks: int
    warnings: tuple[str, ...] = ()

    def as_dict(self) -> dict[str, Any]:
        return {
            "business": self.business_name,
            "timezone": self.timezone,
            "hours": {
                "days": self.total_days,
                "open": self.open_days,
                "closed": self.closed_days,
            },
            "services": self.services,
            "providers": self.providers,
            "policies": self.policies,
            "faqs": self.faqs,
            "chunks": self.chunks,
            "warnings": list(self.warnings),
        }


@dataclass(frozen=True, slots=True)
class QuestionCase:
    """One evaluation question; `expected_chunk_id=None` means abstain."""

    query: str
    expected_chunk_id: str | None


@dataclass(frozen=True, slots=True)
class QuestionOutcome:
    """The top-1 result for one evaluation question."""

    query: str
    expected_chunk_id: str | None
    actual_chunk_id: str | None
    score: float

    @property
    def passed(self) -> bool:
        return self.actual_chunk_id == self.expected_chunk_id

    @property
    def supported(self) -> bool:
        return self.expected_chunk_id is not None


@dataclass(frozen=True, slots=True)
class EvalReport:
    """Aggregate retrieval quality for a question set."""

    outcomes: tuple[QuestionOutcome, ...]
    min_accuracy: float = DEFAULT_MIN_ACCURACY

    @property
    def total(self) -> int:
        return len(self.outcomes)

    @property
    def supported(self) -> tuple[QuestionOutcome, ...]:
        return tuple(item for item in self.outcomes if item.supported)

    @property
    def unsupported(self) -> tuple[QuestionOutcome, ...]:
        return tuple(item for item in self.outcomes if not item.supported)

    @property
    def supported_passed(self) -> int:
        return sum(1 for item in self.supported if item.passed)

    @property
    def abstained(self) -> int:
        return sum(1 for item in self.unsupported if item.passed)

    @property
    def false_positives(self) -> tuple[QuestionOutcome, ...]:
        return tuple(item for item in self.unsupported if not item.passed)

    @property
    def misses(self) -> tuple[QuestionOutcome, ...]:
        return tuple(item for item in self.supported if not item.passed)

    @property
    def accuracy(self) -> float:
        if not self.supported:
            return 1.0
        return self.supported_passed / len(self.supported)

    @property
    def abstention_rate(self) -> float:
        if not self.unsupported:
            return 1.0
        return self.abstained / len(self.unsupported)

    @property
    def gate_passed(self) -> bool:
        return self.accuracy >= self.min_accuracy and not self.false_positives

    def as_dict(self) -> dict[str, Any]:
        return {
            "questions": self.total,
            "supported": len(self.supported),
            "unsupported": len(self.unsupported),
            "top1_correct": self.supported_passed,
            "top1_accuracy": round(self.accuracy, 4),
            "abstained": self.abstained,
            "abstention_rate": round(self.abstention_rate, 4),
            "min_accuracy": self.min_accuracy,
            "gate_passed": self.gate_passed,
            "misses": [
                {
                    "query": item.query,
                    "expected": item.expected_chunk_id,
                    "actual": item.actual_chunk_id,
                    "score": item.score,
                }
                for item in self.misses
            ],
            "false_positives": [
                {
                    "query": item.query,
                    "actual": item.actual_chunk_id,
                    "score": item.score,
                }
                for item in self.false_positives
            ],
        }


def summarize(knowledge: KnowledgeBase) -> KnowledgeStats:
    """Count content and flag likely authoring gaps."""

    chunks = build_chunks(knowledge)
    closed_days = sum(1 for item in knowledge.hours if item.closed)
    warnings: list[str] = []

    present_days = {item.day for item in knowledge.hours}
    missing_days = [day for day in DAY_NAMES if day not in present_days]
    if missing_days:
        warnings.append(f"hours are missing for: {', '.join(missing_days)}")

    for service in knowledge.services:
        linked = bool(service.provider_ids) or any(
            service.id in provider.service_ids for provider in knowledge.providers
        )
        if not linked:
            warnings.append(f"service {service.id!r} is not linked to any provider")

    for provider in knowledge.providers:
        linked = bool(provider.service_ids) or any(
            provider.id in service.provider_ids for service in knowledge.services
        )
        if not linked:
            warnings.append(f"provider {provider.id!r} is not linked to any service")

    return KnowledgeStats(
        business_name=knowledge.business.name,
        timezone=knowledge.business.timezone,
        total_days=len(knowledge.hours),
        open_days=len(knowledge.hours) - closed_days,
        closed_days=closed_days,
        services=len(knowledge.services),
        providers=len(knowledge.providers),
        policies=len(knowledge.policies),
        faqs=len(knowledge.faqs),
        chunks=len(chunks),
        warnings=tuple(warnings),
    )


def format_stats(stats: KnowledgeStats) -> str:
    """Render stats as a short, terminal-friendly report."""

    lines = [
        f"Business : {stats.business_name}",
        f"Timezone : {stats.timezone}",
        (
            f"Hours    : {stats.total_days} days "
            f"({stats.open_days} open, {stats.closed_days} closed)"
        ),
        f"Services : {stats.services}",
        f"Providers: {stats.providers}",
        f"Policies : {stats.policies}",
        f"FAQs     : {stats.faqs}",
        f"Chunks   : {stats.chunks}",
    ]
    if stats.warnings:
        lines.append("Warnings :")
        lines.extend(f"  - {warning}" for warning in stats.warnings)
    else:
        lines.append("Warnings : none")
    return "\n".join(lines)


def starter_knowledge() -> dict[str, Any]:
    """Return a valid skeleton the content owner can copy and replace."""

    return {
        "version": 1,
        "business": {
            "name": "Your Business Name",
            "timezone": "Asia/Kolkata",
            "phone": "+91-00000-00000",
            "address": "Building, street, city, PIN",
            "description": "One or two sentences describing the business.",
        },
        "hours": [
            {"day": "monday", "open": "09:00", "close": "18:00"},
            {"day": "tuesday", "open": "09:00", "close": "18:00"},
            {"day": "wednesday", "open": "09:00", "close": "18:00"},
            {"day": "thursday", "open": "09:00", "close": "18:00"},
            {"day": "friday", "open": "09:00", "close": "18:00"},
            {"day": "saturday", "open": "10:00", "close": "14:00"},
            {"day": "sunday", "closed": True},
        ],
        "services": [
            {
                "id": "example-service",
                "name": "Example Service",
                "aliases": ["example", "sample service"],
                "description": "Describe the service in one or two sentences.",
                "duration_minutes": 30,
                "price": 500,
                "currency": "INR",
                "provider_ids": ["example-provider"],
            }
        ],
        "providers": [
            {
                "id": "example-provider",
                "name": "Example Provider",
                "role": "Staff",
                "specialties": ["example"],
                "service_ids": ["example-service"],
                "bio": "One sentence about this provider.",
            }
        ],
        "policies": [
            {
                "id": "cancellation",
                "title": "Cancellation policy",
                "content": "Describe how far in advance a booking should be cancelled.",
            }
        ],
        "faqs": [
            {
                "id": "parking",
                "question": "Is parking available?",
                "answer": "Describe the parking situation.",
                "category": "general",
                "aliases": ["car park", "parking lot"],
            }
        ],
    }


def load_questions(path: str | Path) -> list[QuestionCase]:
    """Load a JSON Lines question set.

    Blank lines and lines starting with `#` are ignored so the file can be
    annotated while it is being authored.
    """

    source = Path(path).expanduser()
    cases: list[QuestionCase] = []
    try:
        lines = source.read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        raise ValueError(f"Question file could not be read: {source}") from exc

    for line_number, raw in enumerate(lines, start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"{source}:{line_number}: invalid JSON ({exc.msg})") from exc
        if not isinstance(record, dict):
            raise ValueError(f"{source}:{line_number}: expected a JSON object")
        query = record.get("query")
        if not isinstance(query, str) or not query.strip():
            raise ValueError(f"{source}:{line_number}: 'query' must be a non-empty string")
        expected = record.get("expected_chunk_id")
        if expected is not None and not isinstance(expected, str):
            raise ValueError(
                f"{source}:{line_number}: 'expected_chunk_id' must be a string or null"
            )
        cases.append(
            QuestionCase(
                query=query.strip(),
                expected_chunk_id=expected.strip() if expected else None,
            )
        )
    return cases


def evaluate(
    knowledge: KnowledgeBase,
    cases: Sequence[QuestionCase],
    *,
    top_k: int = DEFAULT_TOP_K,
    min_score: float = DEFAULT_MIN_SCORE,
    min_accuracy: float = DEFAULT_MIN_ACCURACY,
) -> EvalReport:
    """Measure top-1 accuracy and abstention quality over a question set."""

    retriever = LexicalRetriever(build_chunks(knowledge))
    outcomes: list[QuestionOutcome] = []
    for case in cases:
        hits = retriever.search(case.query, top_k=top_k, min_score=min_score)
        top = hits[0] if hits else None
        outcomes.append(
            QuestionOutcome(
                query=case.query,
                expected_chunk_id=case.expected_chunk_id,
                actual_chunk_id=top.chunk.chunk_id if top is not None else None,
                score=round(top.score, 4) if top is not None else 0.0,
            )
        )
    return EvalReport(outcomes=tuple(outcomes), min_accuracy=min_accuracy)


def format_report(report: EvalReport) -> str:
    """Render an evaluation report with explicit misses and false positives."""

    status = "PASS" if report.gate_passed else "FAIL"
    lines = [
        f"Questions: {report.total} ({len(report.supported)} supported, "
        f"{len(report.unsupported)} unsupported)",
        f"Top-1    : {report.supported_passed}/{len(report.supported)} ({report.accuracy:.0%})",
        f"Abstain  : {report.abstained}/{len(report.unsupported)} ({report.abstention_rate:.0%})",
        f"Gate     : {status} (minimum top-1 accuracy {report.min_accuracy:.0%}, "
        "zero false positives)",
    ]
    if report.misses:
        lines.append("Misses   :")
        lines.extend(
            f"  - {item.query!r}: expected {item.expected_chunk_id}, "
            f"got {item.actual_chunk_id} (score {item.score:.3f})"
            for item in report.misses
        )
    if report.false_positives:
        lines.append("Wrongly answered:")
        lines.extend(
            f"  - {item.query!r}: matched {item.actual_chunk_id} (score {item.score:.3f})"
            for item in report.false_positives
        )
    return "\n".join(lines)
