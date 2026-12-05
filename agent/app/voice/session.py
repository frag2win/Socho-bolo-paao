"""LiveKit AgentServer and session lifecycle management."""

from __future__ import annotations

import asyncio
import uuid
from dataclasses import dataclass
from datetime import datetime

from livekit import agents
from livekit.agents import AgentServer, AgentSession, TurnHandlingOptions, inference

from app.contracts.context import RequestContext
from app.core.config import Settings, get_kb_defaults
from app.core.logging import get_logger, set_correlation_ids
from app.dependencies.container import ServiceContainer
from app.infrastructure.database.conversations import SQLiteConversationStore
from app.infrastructure.database.sqlite import SQLiteDatabase
from app.infrastructure.observability.cost_logger import CostLogger
from app.voice.agent import Scheduler, extract_transcript, summarize_call
from app.voice.orchestrator import VoiceOrchestrator

logger = get_logger("scheduler.session")


@dataclass
class _RuntimeState:
    settings: Settings
    services: ServiceContainer
    orchestrator: VoiceOrchestrator
    cost_logger: CostLogger
    conversation_store: SQLiteConversationStore


_runtime: _RuntimeState | None = None


def _build_runtime(
    settings: Settings,
    services: ServiceContainer,
    *,
    conversation_store: SQLiteConversationStore | None = None,
) -> _RuntimeState:
    orchestrator = VoiceOrchestrator(services)
    cost_logger = CostLogger()
    if conversation_store is None:
        conversation_store = services.conversation_store
    if conversation_store is None:
        db = SQLiteDatabase(
            settings.database.sqlite_path,
            busy_timeout_ms=settings.database.busy_timeout_ms,
        )
        conversation_store = SQLiteConversationStore(db)
        conversation_store.initialize()
    return _RuntimeState(
        settings=settings,
        services=services,
        orchestrator=orchestrator,
        cost_logger=cost_logger,
        conversation_store=conversation_store,
    )


def _get_or_init_runtime() -> _RuntimeState:
    """Return initialized runtime state, building it lazily in forkserver/spawn child processes."""
    global _runtime
    if _runtime is None:
        from app.dependencies.providers import build_production_container

        settings = Settings.from_env()
        services = build_production_container(settings)
        _runtime = _build_runtime(settings, services)
    return _runtime


async def _rtc_session_entrypoint(ctx: agents.JobContext) -> None:
    """Top-level picklable RTC session entrypoint for LiveKit worker processes."""
    await ctx.connect()
    rt = _get_or_init_runtime()
    settings = rt.settings
    orchestrator = rt.orchestrator
    cost_logger = rt.cost_logger
    conversation_store = rt.conversation_store

    session_id = str(uuid.uuid4())
    set_correlation_ids(request_id=session_id, session_id=session_id)

    tts_kwargs: dict[str, str] = {"model": settings.voice.tts_model}
    if settings.voice.tts_voice:
        tts_kwargs["voice"] = settings.voice.tts_voice

    session = AgentSession(
        stt=inference.STT(
            model=settings.voice.stt_model,
            language=settings.voice.stt_language,
            extra_kwargs={
                "endpointing": settings.voice.stt_endpointing_ms,
                "smart_format": True,
                "keyterm": [
                    "Shubham",
                    "gmail.com",
                    "yahoo.com",
                    "outlook.com",
                    "hotmail.com",
                    "icloud.com",
                    "proton.me",
                ],
            },
        ),
        llm=inference.LLM(model=settings.voice.llm_model),
        tts=inference.TTS(**tts_kwargs),
        vad=inference.VAD(),
        turn_handling=TurnHandlingOptions(
            turn_detection=inference.TurnDetector(),
            endpointing={
                "mode": "dynamic",
                "min_delay": settings.voice.min_endpointing_delay,
                "max_delay": settings.voice.max_endpointing_delay,
            },
            interruption={
                "min_duration": 0.6,
                "min_words": 2,
                "false_interruption_timeout": 1.5,
                "resume_false_interruption": True,
            },
        ),
    )
    scheduler = Scheduler(
        orchestrator=orchestrator,
        calendar_settings=settings.calendar,
        session_id=session_id,
    )
    scheduler.attach_mcp_toolset(settings.mcp)
    scheduler.bind_room(ctx.room)
    await session.start(room=ctx.room, agent=scheduler)
    started = datetime.now(settings.calendar.tz)
    timer = asyncio.create_task(
        _end_after_time_limit(ctx, session, settings.livekit.max_call_seconds)
    )

    async def _on_shutdown() -> None:
        timer.cancel()
        try:
            log_session_usage(cost_logger, settings)
            transcript = extract_transcript(session)
            if not transcript:
                return
            ended = datetime.now(settings.calendar.tz)
            secs = int((ended - started).total_seconds())
            try:
                summary = await summarize_call(session.llm, transcript)
            except Exception:
                logger.exception("call summary failed")
                summary = "Outcome: Completed (summary unavailable)"
            summary += f"\nCall length: {secs // 60}m {secs % 60}s"
            logger.info("call summary", extra={"extra_fields": {"summary": summary}})
            state = orchestrator.get_state(session_id)
            try:
                await asyncio.to_thread(
                    conversation_store.save_conversation,
                    session_id=session_id,
                    caller_id=state.caller_id,
                    started_at=started,
                    ended_at=ended,
                    duration_seconds=secs,
                    summary=summary,
                    transcript=transcript,
                    booked_event_ids=list(scheduler.booked_event_ids),
                )
            except Exception:
                logger.exception("failed to persist voice conversation")
            for event_id in scheduler.booked_event_ids:
                req_ctx = RequestContext(
                    request_id=str(uuid.uuid4()),
                    session_id=session_id,
                )
                await asyncio.to_thread(
                    orchestrator.attach_call_summary,
                    req_ctx,
                    event_id=event_id,
                    summary=summary,
                )
        finally:
            orchestrator.end_session(session_id)

    ctx.add_shutdown_callback(_on_shutdown)
    clinic_name = str(get_kb_defaults()["business_name"])
    await session.generate_reply(
        instructions=(
            f"Greet the caller warmly, introduce yourself as Ava from {clinic_name}, "
            "and ask how you can help them today."
        ),
    )


async def _end_after_time_limit(
    ctx: agents.JobContext, session: AgentSession, max_call_seconds: int
) -> None:
    """Cap call length so a public demo link can't drain inference credits."""
    await asyncio.sleep(max_call_seconds)
    await session.generate_reply(
        instructions="Tell the caller the demo call time limit has been reached, then say goodbye.",
        allow_interruptions=False,
    )
    await ctx.delete_room()


def _split_provider_model(model_id: str) -> tuple[str, str]:
    """Split 'provider/model' into (provider, model), defaulting provider to 'livekit'."""
    if "/" in model_id:
        provider, model = model_id.split("/", 1)
        return provider.strip() or "livekit", model.strip() or model_id
    return "livekit", model_id


def log_session_usage(cost_logger: CostLogger, settings: Settings) -> None:
    """Record configured STT, LLM, and TTS usage entries at call shutdown."""
    for model_id in (
        settings.voice.stt_model,
        settings.voice.llm_model,
        settings.voice.tts_model,
    ):
        provider, model = _split_provider_model(model_id)
        cost_logger.log_usage(provider=provider, model=model)


def _prewarm_process(proc: agents.JobProcess) -> None:
    """Pre-load runtime services, SSL contexts, and heavy imports before a call arrives."""
    import ssl

    import openai.resources.chat  # noqa: F401
    from livekit.agents.llm import async_toolset  # noqa: F401

    ssl.create_default_context()
    proc.userdata["runtime"] = _get_or_init_runtime()


def create_agent_server(
    settings: Settings,
    services: ServiceContainer,
    *,
    conversation_store: SQLiteConversationStore | None = None,
) -> AgentServer:
    """Create and configure the LiveKit AgentServer with injected services."""
    global _runtime
    _runtime = _build_runtime(settings, services, conversation_store=conversation_store)
    server = AgentServer(setup_fnc=_prewarm_process, num_idle_processes=1)
    server.rtc_session(_rtc_session_entrypoint, agent_name=settings.livekit.agent_name)
    return server
