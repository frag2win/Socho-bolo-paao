"""End-to-end integration tests for VoiceOrchestrator, Scheduler, and Dev 3 wiring."""

from __future__ import annotations

from pathlib import Path

from app.contracts.context import RequestContext
from app.core.config import DatabaseSettings, McpSettings, Settings
from app.dependencies.container import ServiceContainer
from app.dependencies.providers import build_production_container
from app.features.scheduling import InMemoryCalendarGateway
from app.voice.agent import Scheduler
from app.voice.orchestrator import VoiceOrchestrator


def test_orchestrator_end_to_end_booking_and_mid_turn_correction(
    test_container: ServiceContainer,
    verified_ctx: RequestContext,
):
    orchestrator = VoiceOrchestrator(test_container)
    session_id = "e2e-voice-sess-1"
    ctx = verified_ctx.model_copy(update={"session_id": session_id})

    # 1. Initial availability check populates draft
    avail = orchestrator.check_availability(ctx, date="2026-12-29", time="10:00")
    assert avail.ok is True
    orchestrator.update_booking_draft(session_id, date="2026-12-29", time="10:00")
    state = orchestrator.get_state(session_id)

    # 2. Simulate caller confirming, then changing time mid-turn
    state.mark_confirmed()
    assert state.pending_booking.confirmed is True

    corrected = orchestrator.update_booking_draft(session_id, date="2026-12-29", time="14:00")
    assert corrected is True
    assert state.pending_booking.confirmed is False
    assert state.correction_count == 1

    # 3. Switch language to Hindi and generate confirmation prompt
    assert orchestrator.set_language(session_id, "hi") == "hi"
    orchestrator.update_booking_draft(session_id, name="Aarav", purpose="Dental checkup")
    prompt = orchestrator.build_confirmation_prompt(session_id)
    assert "Aarav" in prompt and "14:00" in prompt

    # 4. Complete booking and verify event ID is recorded
    booked = orchestrator.book_appointment(
        ctx,
        name="Aarav",
        date="2026-12-29",
        time="14:00",
        purpose="Dental checkup",
        email="aarav@example.com",
        confirmed=True,
    )
    assert booked.ok is True
    assert len(state.booked_event_ids) == 1


def test_production_container_wires_dev3_knowledge_and_mcp(
    tmp_path: Path,
    unverified_ctx: RequestContext,
):
    settings = Settings(
        database=DatabaseSettings(sqlite_path=tmp_path / "prod_test.db"),
        mcp=McpSettings(enabled=True),
    )
    container = build_production_container(settings, calendar_gateway=InMemoryCalendarGateway())
    orchestrator = VoiceOrchestrator(container)
    scheduler = Scheduler(orchestrator=orchestrator, session_id="e2e-dev3-wire")
    scheduler.attach_mcp_toolset(settings.mcp)
    assert scheduler.mcp_enabled is True

    # KnowledgeService wired from Dev 3
    kb = orchestrator.search_knowledge(unverified_ctx, query="opening hours")
    assert kb.ok is True
    assert kb.data is not None and kb.data.get("found") is True

    # CatalogMcpAdapter wired from Dev 3
    hours = orchestrator.call_mcp_tool(unverified_ctx, tool_name="get_business_hours")
    assert hours.ok is True
    assert hours.data is not None and hours.data.get("found") is True

    services = orchestrator.call_mcp_tool(unverified_ctx, tool_name="get_service_information")
    assert services.ok is True

    providers = orchestrator.call_mcp_tool(unverified_ctx, tool_name="get_provider_information")
    assert providers.ok is True

    # HandoffService wired from Dev 4 (Sumit)
    handoff = orchestrator.request_handoff(
        unverified_ctx,
        reason="billing",
        summary="Caller asked for an invoice copy.",
        priority="normal",
    )
    assert handoff.ok is True
    assert handoff.data is not None and handoff.data["ticket_id"].startswith("handoff-")


def test_orchestrator_scheduling_lifecycle_with_verification(
    test_container: ServiceContainer,
    unverified_ctx: RequestContext,
    verified_ctx: RequestContext,
):
    orchestrator = VoiceOrchestrator(test_container)

    # Unverified caller cannot list bookings
    unauth = orchestrator.list_bookings(unverified_ctx)
    assert unauth.ok is False

    # Verified caller can book, list, reschedule, and cancel
    booked = orchestrator.book_appointment(
        verified_ctx,
        name="Sam",
        date="2026-12-29",
        time="10:00",
        purpose="Checkup",
        confirmed=True,
    )
    assert booked.ok is True
    booking_id = booked.data["booking_id"]

    listed = orchestrator.list_bookings(verified_ctx)
    assert listed.ok is True
    assert any(b["booking_id"] == booking_id for b in listed.data["bookings"])
    assert booking_id in listed.data["message"]

    # Scheduler._new_context() reflects verified caller state
    scheduler = Scheduler(orchestrator=orchestrator, session_id="sched-ctx-sess")
    assert scheduler._new_context().is_verified is False
    orchestrator.get_state("sched-ctx-sess").set_verified_caller("+15550199")
    sched_ctx = scheduler._new_context()
    assert sched_ctx.is_verified is True
    assert sched_ctx.caller_id == "+15550199"

    rescheduled = orchestrator.route_tool(
        verified_ctx,
        tool_name="reschedule_appointment",
        arguments={
            "booking_id": booking_id,
            "new_date": "2026-12-29",
            "new_time": "14:00",
            "confirmed": True,
        },
    )
    assert rescheduled.ok is True

    cancelled = orchestrator.route_tool(
        verified_ctx,
        tool_name="cancel_appointment",
        arguments={
            "booking_id": booking_id,
            "reason": "Schedule conflict",
            "confirmed": True,
        },
    )
    assert cancelled.ok is True
    assert cancelled.data is not None
    assert cancelled.data["caller_name"] == "Sam"
    assert cancelled.data["purpose"] == "Checkup"
    assert cancelled.data["start_at"].startswith("2026-12-29")

    # Cancelled slot is freed in CalendarGateway and can be booked again
    reavail = orchestrator.check_availability(verified_ctx, date="2026-12-29", time="14:00")
    assert reavail.ok is True and reavail.data is not None
    assert reavail.data["available"] is True
    assert len(reavail.data["slots"]) >= 1


def test_saturday_hours_and_legacy_scheduler_wiring():
    from datetime import date
    from zoneinfo import ZoneInfo

    from app.features.scheduling.schemas import business_window

    ist = ZoneInfo("Asia/Kolkata")
    sat_win = business_window(
        date(2026, 10, 24), tz=ist, open_hour=9, close_hour=18, saturday_hours=(10, 14)
    )
    assert sat_win is not None
    assert sat_win[0].hour == 10 and sat_win[1].hour == 14
    assert business_window(date(2026, 10, 25), tz=ist, saturday_hours=(10, 14)) is None
