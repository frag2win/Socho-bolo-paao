"""Unit tests for SQLiteConversationStore persistence and lexical RAG search."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.infrastructure.database.conversations import SQLiteConversationStore
from app.infrastructure.database.sqlite import SQLiteDatabase


def test_conversation_store_saves_lists_and_searches(sqlite_db: SQLiteDatabase):
    store = SQLiteConversationStore(sqlite_db)
    store.initialize()

    start = datetime(2026, 12, 3, 14, 0, tzinfo=UTC)
    store.save_conversation(
        session_id="sess-dental-1",
        caller_id="+15550101",
        started_at=start,
        ended_at=start + timedelta(minutes=3),
        duration_seconds=180,
        summary="Outcome: Booked dental checkup with Dr. Kavita Rao on Dec 4 at 4 PM.",
        transcript="Caller: I need a dental checkup tomorrow at 4 PM.\nAva: Booked for 4 PM.",
        booked_event_ids=["ev-1"],
    )
    store.save_conversation(
        session_id="sess-hours-2",
        caller_id=None,
        started_at=start + timedelta(hours=1),
        ended_at=start + timedelta(hours=1, minutes=1),
        duration_seconds=60,
        summary="Outcome: Answered clinic opening hours question.",
        transcript="Caller: What are your clinic hours?\nAva: Monday to Saturday 9 AM to 7 PM.",
        booked_event_ids=[],
    )

    listed = store.list_conversations(limit=10)
    assert len(listed) == 2
    assert listed[0]["session_id"] == "sess-hours-2"

    hits = store.search("dental checkup Kavita Rao", top_k=2)
    assert len(hits) >= 1
    assert hits[0].session_id == "sess-dental-1"
    assert hits[0].score > 0.0
