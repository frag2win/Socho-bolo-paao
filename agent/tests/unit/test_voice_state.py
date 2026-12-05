"""Unit tests for voice ₹0 stack config, conversation state, corrections, and routing."""

from __future__ import annotations

from app.contracts.context import RequestContext
from app.core.config import McpSettings, Settings
from app.dependencies.container import ServiceContainer
from app.infrastructure.observability.cost_logger import CostLogger
from app.voice.agent import Scheduler
from app.voice.orchestrator import VoiceOrchestrator
from app.voice.session import log_session_usage


def test_voice_provider_defaults_to_zero_cost_stack():
    settings = Settings()
    assert settings.voice.stt_model == "deepgram/nova-3"
    assert settings.voice.stt_language == "multi"
    assert settings.voice.llm_model in ("google/gemini-2.5-flash", "groq/llama-3.3-70b-versatile")
    assert settings.voice.tts_model in ("cartesia/sonic-3", "deepgram/aura-2")


def test_language_switching_and_confirmation_prompt(test_container: ServiceContainer):
    orchestrator = VoiceOrchestrator(test_container)
    sid = "sess-lang-1"

    assert orchestrator.get_state(sid).locale == "en"
    assert orchestrator.set_language(sid, "hindi") == "hi"
    assert orchestrator.get_state(sid).locale == "hi"

    orchestrator.update_booking_draft(
        sid,
        name="Aarav",
        date="2026-12-29",
        time="14:00",
        purpose="Dental checkup",
    )
    hi_prompt = orchestrator.build_confirmation_prompt(sid)
    assert "Aarav" in hi_prompt and "2026-12-29" in hi_prompt

    assert orchestrator.set_language(sid, "en") == "en"
    en_prompt = orchestrator.build_confirmation_prompt(sid)
    assert "Just to confirm" in en_prompt and "Aarav" in en_prompt


def test_mid_turn_correction_invalidates_confirmation(test_container: ServiceContainer):
    orchestrator = VoiceOrchestrator(test_container)
    sid = "sess-corr-1"

    assert (
        orchestrator.update_booking_draft(
            sid,
            name="Priya",
            date="2026-12-29",
            time="10:00",
            purpose="Consultation",
        )
        is False
    )
    state = orchestrator.get_state(sid)
    state.mark_confirmed()
    assert state.pending_booking.confirmed is True

    # Caller changes time mid-turn -> confirmation must be invalidated
    corrected = orchestrator.update_booking_draft(sid, time="11:30")
    assert corrected is True
    assert state.pending_booking.confirmed is False
    assert state.pending_booking.time == "11:30"
    assert state.correction_count == 1


def test_orchestrator_route_tool_dispatches_all_features(
    test_container: ServiceContainer,
    verified_ctx: RequestContext,
):
    orchestrator = VoiceOrchestrator(test_container)

    avail = orchestrator.route_tool(
        verified_ctx,
        tool_name="check_availability",
        arguments={"date": "2026-12-29", "time": "10:00"},
    )
    assert avail.ok is True

    kb = orchestrator.route_tool(
        verified_ctx,
        tool_name="search_knowledge",
        arguments={"query": "business hours"},
    )
    assert kb.ok is True

    handoff = orchestrator.route_tool(
        verified_ctx,
        tool_name="request_handoff",
        arguments={"reason": "billing", "summary": "Caller needs invoice copy"},
    )
    assert handoff.ok is True

    mcp_res = orchestrator.route_tool(
        verified_ctx,
        tool_name="echo",
        arguments={"message": "hello"},
    )
    assert mcp_res.ok is True


def test_scheduler_attaches_mcp_at_composition_boundary(test_container: ServiceContainer):
    orchestrator = VoiceOrchestrator(test_container)
    scheduler = Scheduler(orchestrator=orchestrator, session_id="sess-mcp-1")
    assert scheduler.mcp_enabled is False

    scheduler.attach_mcp_toolset(McpSettings(enabled=True, server_url="http://localhost:8001/mcp"))
    assert scheduler.mcp_enabled is True
    assert scheduler._new_context().locale == "en"


def test_log_session_usage_records_stt_llm_tts(caplog):
    settings = Settings()
    cost_logger = CostLogger()
    with caplog.at_level("INFO"):
        log_session_usage(cost_logger, settings)
    assert caplog.text.count("AI usage recorded") == 3
