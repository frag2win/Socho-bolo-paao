"""LiveKit Agent definition and tool bindings."""

from __future__ import annotations

import asyncio
import uuid
from datetime import datetime

from livekit.agents import Agent, AgentSession, RunContext, function_tool, llm
from livekit.agents.beta.tools import EndCallTool

from app.contracts.common import ToolResult
from app.contracts.context import RequestContext
from app.core.config import GoogleCalendarSettings
from app.core.logging import get_logger
from app.voice.orchestrator import VoiceOrchestrator

logger = get_logger("scheduler")

INSTRUCTIONS = """You are Ava, a friendly voice receptionist who books appointments on one calendar.
Today is {today}. The current time is {now}. All times are in the {tz} time zone.
Business hours are Monday to Friday, {open_h} to {close_h}. Appointments default to 30 minutes.

How to handle a booking:
1. Find out what the appointment is for, the preferred day and time, and the caller's name.
   Ask one question at a time. If the caller gives several details at once, don't ask for them again.
   Speech recognition often mishears names. If the caller spells a name, use the spelling exactly.
2. Work out the exact date yourself from relative phrases like "tomorrow" or "next Tuesday", using today's date above.
   "Next <weekday>" is ambiguous, so always say the full date you assumed, for example "that's Tuesday, November third".
3. Call check_availability as soon as you know the day and time, before asking anything else. If the time is taken, offer the alternatives it returns.
4. Ask if they'd like a calendar invite by email. This is optional.
   If they give one, read it back once in plain letters without phonetic words, for example "r e d d y at gmail dot com".
5. Once you have everything, confirm ONCE in a single sentence: name, purpose, day, date, and time, plus the email if given.
   Only call book_appointment after the caller says yes. Don't ask for confirmation again after that.
6. After booking, confirm it's done and ask if there's anything else.
   When the caller says they're done, call end_call to say goodbye and hang up.

If the caller changes any detail, update it and confirm again. Never make up availability or say something is booked unless book_appointment succeeded.
Don't mention the time zone unless the caller asks.
Speak naturally in short sentences. Say times like "two thirty PM" and dates like "Tuesday, October twenty eighth".
Never use markdown, lists, emojis, or symbols."""

SUMMARY_PROMPT = """Summarize this phone call between a caller and Ava, a scheduling receptionist.
Write plain text, no markdown, in this exact shape:
Request: <one sentence: what the caller wanted>
Outcome: <Booked / Not booked / Rescheduled, plus why if not booked>
Details: <name, purpose, date and time, email if given; "none" if not collected>
Follow-up: <anything a human should do next, or "none">"""


def extract_transcript(session: AgentSession) -> str:
    """Extract caller/assistant turns from a LiveKit AgentSession history."""
    lines: list[str] = []
    for item in session.history.items:
        if (
            getattr(item, "type", None) == "message"
            and item.role in ("user", "assistant")
            and item.text_content
        ):
            lines.append(f"{'Caller' if item.role == 'user' else 'Ava'}: {item.text_content}")
    return "\n".join(lines)


async def summarize_call(llm_v: llm.LLM, transcript: str) -> str:
    """Summarize a call transcript using the configured LLM."""
    ctx = llm.ChatContext()
    ctx.add_message(role="system", content=SUMMARY_PROMPT)
    ctx.add_message(role="user", content=transcript)
    text = ""
    async with llm_v.chat(chat_ctx=ctx) as stream:
        async for chunk in stream:
            if chunk.delta and chunk.delta.content:
                text += chunk.delta.content
    return text.strip()


def _spoken_message(result: ToolResult, fallback: str) -> str:
    if result.ok and result.data:
        return str(result.data.get("message", fallback))
    if result.error:
        return result.error.message
    return fallback


class Scheduler(Agent):
    """LiveKit voice agent bound to a VoiceOrchestrator."""

    def __init__(
        self,
        *,
        orchestrator: VoiceOrchestrator,
        calendar_settings: GoogleCalendarSettings | None = None,
        session_id: str | None = None,
    ) -> None:
        cfg = calendar_settings or GoogleCalendarSettings()
        now = datetime.now(cfg.tz)
        super().__init__(
            instructions=INSTRUCTIONS.format(
                today=now.strftime("%A, %B %d, %Y"),
                now=now.strftime("%I:%M %p"),
                tz=cfg.tz.key,
                open_h=now.replace(hour=cfg.open_hour, minute=0).strftime("%I %p").lstrip("0"),
                close_h=now.replace(hour=cfg.close_hour, minute=0).strftime("%I %p").lstrip("0"),
            ),
            tools=[EndCallTool(end_instructions="Say a brief, warm goodbye.")],
        )
        self._orchestrator = orchestrator
        self._session_id = session_id or str(uuid.uuid4())
        self.booked_event_ids: list[str] = []

    def _new_context(self) -> RequestContext:
        return RequestContext(
            request_id=str(uuid.uuid4()),
            session_id=self._session_id,
            verification_status="unverified",
        )

    @function_tool
    async def check_availability(
        self,
        context: RunContext,
        date: str,
        time: str | None = None,
        duration_minutes: int = 30,
    ) -> str:
        """Check whether a time is free, or list open times on a day.

        Args:
            date: Day in YYYY-MM-DD format.
            time: Start time in 24-hour HH:MM format. Omit to list open times that day.
            duration_minutes: Appointment length in minutes.
        """
        req_ctx = self._new_context()
        result = await asyncio.to_thread(
            self._orchestrator.check_availability,
            req_ctx,
            date=date,
            time=time,
            duration_minutes=duration_minutes,
        )
        return _spoken_message(
            result,
            "The calendar is unavailable right now. Apologize and suggest calling back later.",
        )

    @function_tool
    async def book_appointment(
        self,
        context: RunContext,
        name: str,
        date: str,
        time: str,
        purpose: str,
        duration_minutes: int = 30,
        email: str | None = None,
    ) -> str:
        """Create the calendar event. Only call after the caller has explicitly confirmed all details.

        Args:
            name: Caller's name.
            date: Day in YYYY-MM-DD format.
            time: Start time in 24-hour HH:MM format.
            purpose: Short description of the appointment, e.g. "Haircut" or "Dental checkup".
            duration_minutes: Appointment length in minutes.
            email: Caller's email for a calendar invite, if they gave one.
        """
        req_ctx = self._new_context()
        result = await asyncio.to_thread(
            self._orchestrator.book_appointment,
            req_ctx,
            name=name,
            date=date,
            time=time,
            purpose=purpose,
            duration_minutes=duration_minutes,
            email=email,
            confirmed=True,
        )
        if result.ok and result.data and result.data.get("event_id"):
            self.booked_event_ids.append(str(result.data["event_id"]))
        return _spoken_message(
            result,
            "Booking failed due to a calendar error. Apologize and suggest trying again.",
        )
