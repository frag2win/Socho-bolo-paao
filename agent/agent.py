"""Backward-compatible entrypoint and test facade over app.voice and app.main."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

import calendar_client as cal
from app.core.config import Settings
from app.dependencies.container import ServiceContainer
from app.dependencies.providers import build_production_container
from app.features.scheduling import DefaultSchedulingService
from app.main import run
from app.voice.agent import Scheduler as _BaseScheduler
from app.voice.agent import extract_transcript as _transcript
from app.voice.agent import summarize_call
from app.voice.orchestrator import VoiceOrchestrator

_settings = Settings.from_env()
STT_MODEL = _settings.voice.stt_model
LLM_MODEL = _settings.voice.llm_model
TTS_MODEL = _settings.voice.tts_model
TTS_VOICE = _settings.voice.tts_voice
MAX_CALL_SECONDS = _settings.livekit.max_call_seconds


class _LegacyCalendarGateway:
    """Delegates to module-level calendar_client functions so monkeypatching works in tests."""

    def busy_intervals(self, start: datetime, end: datetime) -> list[tuple[datetime, datetime]]:
        return cal.busy_intervals(start, end)

    def create_event(
        self,
        *,
        summary: str,
        start: datetime,
        duration: timedelta,
        description: str = "",
        attendee_email: str | None = None,
    ) -> dict[str, Any]:
        return cal.create_event(
            summary=summary,
            start=start,
            duration=duration,
            description=description,
            attendee_email=attendee_email,
        )

    def add_call_summary(self, event_id: str, summary: str) -> None:
        cal.add_call_summary(event_id, summary)

    def update_event(
        self,
        event_id: str,
        *,
        start: datetime,
        duration: timedelta,
    ) -> dict[str, Any]:
        return {"id": event_id}

    def delete_event(self, event_id: str) -> None:
        return None


class Scheduler(_BaseScheduler):
    """Backward-compatible Scheduler that can be instantiated with no arguments."""

    def __init__(self, orchestrator: VoiceOrchestrator | None = None) -> None:
        if orchestrator is None:
            container = build_production_container(
                _settings,
                calendar_gateway=_LegacyCalendarGateway(),
            )
            # Preserve legacy test expectations when cal.* constants are used
            sat_hours = (
                (_settings.calendar.saturday_open_hour, _settings.calendar.saturday_close_hour)
                if _settings.calendar.saturday_open_hour is not None
                and _settings.calendar.saturday_close_hour is not None
                else None
            )
            scheduling = DefaultSchedulingService(
                calendar=_LegacyCalendarGateway(),
                tz=cal.TZ,
                open_hour=cal.OPEN_HOUR,
                close_hour=cal.CLOSE_HOUR,
                saturday_hours=sat_hours,
                slot_minutes=int(cal.SLOT_STEP.total_seconds() // 60),
                repository=getattr(container.scheduling, "_repository", None),
            )
            orchestrator = VoiceOrchestrator(
                ServiceContainer(
                    scheduling=scheduling,
                    knowledge=container.knowledge,
                    handoff=container.handoff,
                    mcp=container.mcp,
                )
            )
        super().__init__(orchestrator=orchestrator, calendar_settings=_settings.calendar)


__all__ = [
    "LLM_MODEL",
    "MAX_CALL_SECONDS",
    "STT_MODEL",
    "TTS_MODEL",
    "TTS_VOICE",
    "Scheduler",
    "_transcript",
    "run",
    "summarize_call",
]

if __name__ == "__main__":
    run()
