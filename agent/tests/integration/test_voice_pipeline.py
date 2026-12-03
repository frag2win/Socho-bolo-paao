"""End-to-end integration tests for Scheduler and VoiceOrchestrator against test container."""

from __future__ import annotations

import pytest

from app.core.config import McpSettings
from app.dependencies.container import ServiceContainer
from app.voice.agent import Scheduler
from app.voice.orchestrator import VoiceOrchestrator


@pytest.mark.asyncio
async def test_scheduler_end_to_end_booking_and_mid_turn_correction(
    test_container: ServiceContainer,
):
    orchestrator = VoiceOrchestrator(test_container)
    session_id = "e2e-voice-sess-1"
    scheduler = Scheduler(orchestrator=orchestrator, session_id=session_id)

    # 1. Initial availability check populates draft
    avail_msg = await scheduler.check_availability(None, date="2026-12-29", time="10:00")
    assert "available" in avail_msg.lower() or "open" in avail_msg.lower()
    state = orchestrator.get_state(session_id)
    assert state.pending_booking.date == "2026-12-29"
    assert state.pending_booking.time == "10:00"

    # 2. Simulate caller confirming, then changing time mid-turn
    state.mark_confirmed()
    assert state.pending_booking.confirmed is True

    await scheduler.check_availability(None, date="2026-12-29", time="14:00")
    assert state.pending_booking.time == "14:00"
    assert state.pending_booking.confirmed is False
    assert state.correction_count == 1

    # 3. Switch language to Hindi and generate confirmation prompt
    lang_reply = await scheduler.set_language(None, language="hi")
    assert "Hindi" in lang_reply
    assert scheduler._new_context().locale == "hi"

    # 4. Complete booking and verify event ID is recorded
    book_msg = await scheduler.book_appointment(
        None,
        name="Aarav",
        date="2026-12-29",
        time="14:00",
        purpose="Dental checkup",
        email="aarav@example.com",
    )
    assert "booked" in book_msg.lower() or "confirmed" in book_msg.lower() or "aarav" in book_msg.lower()
    assert len(scheduler.booked_event_ids) == 1
    assert len(state.booked_event_ids) == 1


@pytest.mark.asyncio
async def test_scheduler_knowledge_handoff_and_mcp_routing(
    test_container: ServiceContainer,
):
    orchestrator = VoiceOrchestrator(test_container)
    scheduler = Scheduler(orchestrator=orchestrator, session_id="e2e-voice-sess-2")

    kb_reply = await scheduler.search_knowledge(None, query="clinic hours")
    assert kb_reply

    handoff_reply = await scheduler.request_handoff(
        None,
        reason="billing",
        summary="Caller asked for a duplicate receipt.",
        priority="normal",
    )
    assert handoff_reply

    # MCP disabled by default at composition boundary
    disabled_mcp = await scheduler.call_mcp_tool(None, tool_name="echo", arguments_json='{"msg":"hi"}')
    assert "disabled" in disabled_mcp.lower()

    # Enable MCP at composition boundary
    scheduler.attach_mcp_toolset(McpSettings(enabled=True, server_url="http://localhost:8001/mcp"))
    enabled_mcp = await scheduler.call_mcp_tool(None, tool_name="echo", arguments_json='{"msg":"hi"}')
    assert enabled_mcp
