"""Integration tests for the handoff service at the orchestrator boundary."""

from __future__ import annotations

from app.contracts.context import RequestContext
from app.dependencies.container import ServiceContainer
from app.features.handoff import SQLiteHandoffService
from app.features.handoff.repository import SQLiteHandoffRepository
from app.infrastructure.database.sqlite import SQLiteDatabase
from app.voice.orchestrator import VoiceOrchestrator


def test_orchestrator_persists_handoff_request(
    sqlite_db: SQLiteDatabase,
    unverified_ctx: RequestContext,
):
    repository = SQLiteHandoffRepository(sqlite_db)
    repository.initialize()
    orchestrator = VoiceOrchestrator(ServiceContainer(handoff=SQLiteHandoffService(repository)))

    result = orchestrator.request_handoff(
        unverified_ctx,
        reason="Billing question",
        summary="Caller needs an invoice copy.",
    )

    assert result.ok is True
    assert result.data is not None
    assert result.data["status"] == "queued"
    with sqlite_db.connection() as conn:
        row = conn.execute(
            "SELECT request_id, reason FROM handoff_requests WHERE request_id = ?",
            (unverified_ctx.request_id,),
        ).fetchone()
    assert row is not None
    assert row["reason"] == "Billing question"
