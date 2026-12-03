"""SQLite persistence and lexical RAG search over past voice call conversations."""

from __future__ import annotations

import json
import math
import re
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from app.infrastructure.database.sqlite import Migration, SQLiteDatabase

CONVERSATION_MIGRATIONS: list[Migration] = [
    Migration(
        version="conversations_001_init",
        description="Create voice_conversations table for call transcripts and summaries",
        sql="""
        CREATE TABLE IF NOT EXISTS voice_conversations (
            session_id TEXT PRIMARY KEY,
            caller_id TEXT,
            started_at TEXT NOT NULL,
            ended_at TEXT NOT NULL,
            duration_seconds INTEGER NOT NULL DEFAULT 0,
            summary TEXT NOT NULL DEFAULT '',
            transcript TEXT NOT NULL DEFAULT '',
            booked_event_ids TEXT NOT NULL DEFAULT '[]',
            created_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_voice_conversations_created_at
            ON voice_conversations (created_at DESC);
        """,
    )
]

_WORD_RE = re.compile(r"[a-z0-9]+")


def _tokenize(text: str) -> list[str]:
    return _WORD_RE.findall(text.lower())


@dataclass(frozen=True, slots=True)
class ConversationHit:
    """A retrieved voice conversation snippet ranked by relevance."""

    session_id: str
    started_at: str
    summary: str
    excerpt: str
    score: float


class SQLiteConversationStore:
    """Stores voice call transcripts and summaries and supports lexical RAG retrieval."""

    def __init__(self, db: SQLiteDatabase) -> None:
        self._db = db

    def initialize(self) -> None:
        """Apply voice_conversations schema migrations."""
        self._db.apply_migrations(CONVERSATION_MIGRATIONS)

    def save_conversation(
        self,
        *,
        session_id: str,
        caller_id: str | None,
        started_at: datetime,
        ended_at: datetime,
        duration_seconds: int,
        summary: str,
        transcript: str,
        booked_event_ids: list[str] | None = None,
    ) -> None:
        """Persist or update a voice call transcript and summary."""
        now_iso = datetime.now(UTC).isoformat()
        events_json = json.dumps(booked_event_ids or [])
        with self._db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO voice_conversations (
                    session_id, caller_id, started_at, ended_at, duration_seconds,
                    summary, transcript, booked_event_ids, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(session_id) DO UPDATE SET
                    caller_id = excluded.caller_id,
                    ended_at = excluded.ended_at,
                    duration_seconds = excluded.duration_seconds,
                    summary = excluded.summary,
                    transcript = excluded.transcript,
                    booked_event_ids = excluded.booked_event_ids
                """,
                (
                    session_id,
                    caller_id,
                    started_at.isoformat(),
                    ended_at.isoformat(),
                    max(0, duration_seconds),
                    summary.strip(),
                    transcript.strip(),
                    events_json,
                    now_iso,
                ),
            )

    def list_conversations(self, *, limit: int = 20) -> list[dict[str, Any]]:
        """Return recent voice conversations ordered newest first."""
        with self._db.connection() as conn:
            rows = conn.execute(
                """
                SELECT session_id, caller_id, started_at, ended_at, duration_seconds,
                       summary, transcript, booked_event_ids, created_at
                FROM voice_conversations
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (max(1, limit),),
            ).fetchall()
            return [dict(r) for r in rows]

    def search(self, query: str, *, top_k: int = 3) -> list[ConversationHit]:
        """Rank stored voice conversations by TF-IDF cosine similarity to `query`."""
        q_tokens = _tokenize(query)
        if not q_tokens:
            return []
        rows = self.list_conversations(limit=50)
        if not rows:
            return []

        docs = [f"{r['summary']}\n{r['transcript']}" for r in rows]
        doc_counters = [Counter(_tokenize(doc)) for doc in docs]
        df: Counter[str] = Counter()
        for cnt in doc_counters:
            df.update(cnt.keys())

        n_docs = len(rows)

        def idf(tok: str) -> float:
            return math.log((1 + n_docs) / (1 + df.get(tok, 0))) + 1.0

        q_counts = Counter(q_tokens)
        q_vec = {t: (1.0 + math.log(c)) * idf(t) for t, c in q_counts.items()}
        q_norm = math.sqrt(sum(v * v for v in q_vec.values()))
        if q_norm == 0.0:
            return []

        hits: list[ConversationHit] = []
        for row, cnt in zip(rows, doc_counters, strict=True):
            d_vec = {t: (1.0 + math.log(c)) * idf(t) for t, c in cnt.items() if c > 0}
            d_norm = math.sqrt(sum(v * v for v in d_vec.values()))
            if d_norm == 0.0:
                continue
            dot = sum(w * d_vec.get(t, 0.0) for t, w in q_vec.items())
            score = min(1.0, max(0.0, dot / (q_norm * d_norm)))
            if score <= 0.0:
                continue
            transcript_text = str(row["transcript"])
            excerpt = transcript_text[:320] + ("..." if len(transcript_text) > 320 else "")
            hits.append(
                ConversationHit(
                    session_id=str(row["session_id"]),
                    started_at=str(row["started_at"]),
                    summary=str(row["summary"]),
                    excerpt=excerpt,
                    score=score,
                )
            )

        hits.sort(key=lambda h: -h.score)
        return hits[:top_k]
