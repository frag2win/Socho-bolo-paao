"""Deterministic, offline TF-IDF cosine retrieval for a curated knowledge base."""

from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass

from app.infrastructure.knowledge.chunking import RetrievalChunk
from app.infrastructure.knowledge.text import canonical_tokens

TITLE_WEIGHT = 2.5
KEYWORD_WEIGHT = 1.75
CONTENT_WEIGHT = 1.0


@dataclass(frozen=True, slots=True)
class ScoredChunk:
    """A retrieval hit with a bounded similarity score."""

    chunk: RetrievalChunk
    score: float


class LexicalRetriever:
    """In-memory TF-IDF cosine index over knowledge chunks.

    The corpus is tiny (tens of passages) and fixed at startup, so a pure-Python
    index is both faster and more predictable than an external vector store.
    """

    def __init__(
        self,
        chunks: list[RetrievalChunk],
        *,
        title_weight: float = TITLE_WEIGHT,
        keyword_weight: float = KEYWORD_WEIGHT,
        content_weight: float = CONTENT_WEIGHT,
        min_coverage: float = 0.6,
    ) -> None:
        if not chunks:
            raise ValueError("LexicalRetriever requires at least one chunk")
        self._chunks = list(chunks)
        self._title_weight = title_weight
        self._keyword_weight = keyword_weight
        self._content_weight = content_weight
        self._min_coverage = min(1.0, max(0.0, min_coverage))

        # weighted term counts per chunk
        self._raw_vectors: list[Counter[str]] = [
            self._weighted_counts(chunk) for chunk in self._chunks
        ]
        self._token_sets = [set(vector.keys()) for vector in self._raw_vectors]
        document_frequency: Counter[str] = Counter()
        for vector in self._raw_vectors:
            document_frequency.update(vector.keys())
        self._document_frequency = document_frequency
        self._total_documents = len(self._chunks)
        self._vectors = [self._tfidf_vector(vector) for vector in self._raw_vectors]
        self._norms = [
            math.sqrt(sum(value * value for value in vec.values())) for vec in self._vectors
        ]

    @property
    def chunks(self) -> tuple[RetrievalChunk, ...]:
        return tuple(self._chunks)

    @property
    def categories(self) -> set[str]:
        return {chunk.category for chunk in self._chunks}

    def _weighted_counts(self, chunk: RetrievalChunk) -> Counter[str]:
        counts: Counter[str] = Counter()
        for token in canonical_tokens(chunk.title):
            counts[token] += self._title_weight
        for token in canonical_tokens(" ".join(chunk.keywords)):
            counts[token] += self._keyword_weight
        for token in canonical_tokens(chunk.content):
            counts[token] += self._content_weight
        return counts

    def _idf(self, token: str) -> float:
        frequency = self._document_frequency.get(token, 0)
        return math.log((1 + self._total_documents) / (1 + frequency)) + 1.0

    def _tfidf_vector(self, counts: Counter[str]) -> dict[str, float]:
        vector: dict[str, float] = {}
        for token, count in counts.items():
            tf = 1.0 + math.log(count) if count > 0 else 0.0
            vector[token] = tf * self._idf(token)
        return vector

    def search(
        self,
        query: str,
        *,
        top_k: int = 3,
        category: str | None = None,
        min_score: float = 0.0,
    ) -> list[ScoredChunk]:
        """Return the best chunks for a query, sorted by descending similarity."""

        query_tokens = canonical_tokens(query)
        if not query_tokens:
            return []
        query_counts: Counter[str] = Counter(query_tokens)
        query_set = set(query_tokens)
        query_vector = self._tfidf_vector(query_counts)
        query_norm = math.sqrt(sum(value * value for value in query_vector.values()))
        if query_norm == 0.0:
            return []

        results: list[ScoredChunk] = []
        for index, chunk in enumerate(self._chunks):
            if category is not None and chunk.category != category:
                continue
            document_norm = self._norms[index]
            if document_norm == 0.0:
                continue
            coverage = len(query_set & self._token_sets[index]) / len(query_set)
            if coverage < self._min_coverage:
                continue
            vector = self._vectors[index]
            dot = sum(weight * vector.get(token, 0.0) for token, weight in query_vector.items())
            similarity = dot / (query_norm * document_norm)
            score = min(1.0, max(0.0, similarity))
            if score < min_score:
                continue
            results.append(ScoredChunk(chunk=chunk, score=score))

        results.sort(key=lambda item: (-item.score, item.chunk.chunk_id))
        return results[:top_k]
