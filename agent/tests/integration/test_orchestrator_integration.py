"""Integration tests for VoiceOrchestrator with mock/in-memory and unavailable services."""

from __future__ import annotations

from app.contracts.context import RequestContext
from app.core.errors import ErrorCode
from app.dependencies.container import ServiceContainer
from app.voice.orchestrator import VoiceOrchestrator


def test_orchestrator_handles_all_features_unavailable(unverified_ctx: RequestContext):
    orchestrator = VoiceOrchestrator(ServiceContainer())

    avail = orchestrator.check_availability(unverified_ctx, date="2026-10-27", time="10:00")
    assert avail.ok is False
    assert avail.error is not None
    assert avail.error.code == ErrorCode.EXTERNAL_SERVICE_UNAVAILABLE

    book = orchestrator.book_appointment(
        unverified_ctx,
        name="Sam",
        date="2026-10-27",
        time="10:00",
        purpose="Checkup",
        confirmed=True,
    )
    assert book.ok is False
    assert book.error is not None
    assert book.error.code == ErrorCode.EXTERNAL_SERVICE_UNAVAILABLE

    assert orchestrator.search_knowledge(unverified_ctx, query="hours").ok is False
    assert (
        orchestrator.request_handoff(unverified_ctx, reason="help", summary="needs human").ok
        is False
    )
    assert orchestrator.call_mcp_tool(unverified_ctx, tool_name="echo").ok is False


def test_orchestrator_rejects_invalid_input(
    test_container: ServiceContainer, unverified_ctx: RequestContext
):
    orchestrator = VoiceOrchestrator(test_container)
    bad = orchestrator.check_availability(unverified_ctx, date="not-a-date", time="99:99")
    assert bad.ok is False
    assert bad.error is not None
    assert bad.error.code == ErrorCode.VALIDATION_ERROR


def test_orchestrator_executes_with_test_container(
    test_container: ServiceContainer, verified_ctx: RequestContext
):
    orchestrator = VoiceOrchestrator(test_container)
    res = orchestrator.book_appointment(
        verified_ctx,
        name="Sam",
        date="2026-12-29",
        time="10:00",
        purpose="Consultation",
        confirmed=True,
    )
    assert res.ok is True
    assert res.data is not None and res.data["event_id"].startswith("mock-event-")
