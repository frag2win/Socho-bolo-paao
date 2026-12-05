"""LiveKit Agent definition and tool bindings."""

from __future__ import annotations

import asyncio
import json
import re
import uuid
from datetime import datetime
from typing import Any

from livekit.agents import Agent, AgentSession, RunContext, function_tool, llm
from livekit.agents.beta.tools import EndCallTool

from app.contracts.common import ToolResult
from app.contracts.context import RequestContext
from app.contracts.handoff import HandoffPriority
from app.contracts.scheduling import BookingStatus
from app.core.config import GoogleCalendarSettings, McpSettings, get_default_provider
from app.core.logging import get_logger
from app.voice.orchestrator import VoiceOrchestrator

logger = get_logger("scheduler")

INSTRUCTIONS = """You are Ava, a friendly voice receptionist who books appointments on one calendar.
Today is {today}. The current time is {now}. All times are in the {tz} time zone.
Business hours are Monday to Friday, {open_h} to {close_h}{sat_hours}. Appointments default to 30 minutes.

Language & corrections:
- You support both English and Hindi (and natural Hinglish). Match the caller's language; if they switch between English and Hindi, call set_language and continue smoothly in that language.
- If the caller corrects or changes any detail mid-turn (such as date, time, name, or purpose), update it and confirm the updated details once before booking.

How to handle a booking:
1. Find out what the appointment is for, the preferred day and time, the caller's name, and their phone number (so they can look up or modify their booking later).
   Ask one question at a time. If the caller gives several details at once, don't ask for them again.
   Speech recognition often mishears names. If the caller spells a name, use the spelling exactly.
2. Work out the exact date yourself from relative phrases like "tomorrow" or "next Tuesday", using today's date above.
   "Next <weekday>" is ambiguous, so always say the full date you assumed, for example "that's Tuesday, November third".
3. Call check_availability as soon as you know the day and time, before asking anything else. If the time is taken, offer the alternatives it returns.
4. Ask if they'd like a calendar invite by email. This is optional.
   Callers often say "at the rate" or "at the rate of" for "@" and "dot" for ".", or spell letters with spaces (e.g. "y a s h at the rate gmail dot com" means "yash@gmail.com"). Always convert spoken email words into standard email format (user@domain.com) before passing it to tools, and read it back once clearly in plain letters (e.g. "y a s h at gmail dot com") to confirm. If the email sounds unclear or gets misheard, let the caller know they can spell it out or type it in the email box on screen.
5. Once you have everything, confirm ONCE in a single sentence: name, purpose, day, date, and time, plus the email if given.
   Only call book_appointment after the caller says yes. Don't ask for confirmation again after that.
6. After booking, confirm it's done and ask if there's anything else.
   When the caller says they're done, call end_call to say goodbye and hang up.

Other requests:
- For general questions about services, policies, providers, or business details, call search_knowledge and answer strictly from what it returns.
- When MCP tools are enabled, you can also call call_mcp_tool with 'get_business_hours', 'get_service_information', or 'get_provider_information'.
- To list, reschedule, or cancel an existing booking, first verify the caller's phone/email via verify_caller, confirm the change once with the caller, then call list_bookings, reschedule_appointment, or cancel_appointment.
- If the caller asks for a human or needs help you cannot handle, call request_handoff.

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
    if "Caller:" not in transcript:
        return "Request: None (caller disconnected before speaking)\nOutcome: Incomplete"
    ctx = llm.ChatContext()
    ctx.add_message(role="system", content=SUMMARY_PROMPT)
    ctx.add_message(role="user", content=transcript)
    text = ""
    async with llm_v.chat(chat_ctx=ctx) as stream:
        async for chunk in stream:
            if chunk.delta and chunk.delta.content:
                text += chunk.delta.content
    return text.strip()


_SPOKEN_AT_RE = re.compile(
    r"\s*(?:\bat\s+the\s+rate\s+of\b|\bat\s+the\s+rate\b|\bat\s+rate\b|\bat\s+sign\b|\bat\b)\s*",
    re.IGNORECASE,
)


def normalize_spoken_email(raw: str | None) -> str | None:
    """Normalize spoken email phrases (e.g. 'go at the rate gmail dot com') to standard email format."""
    if not raw:
        return None
    text = raw.strip().strip(".,!?")
    if not text:
        return None
    if "@" not in text:
        text = _SPOKEN_AT_RE.sub("@", text, count=1)
    if "@" not in text:
        return text
    local, domain = text.split("@", 1)
    for pattern, repl in (
        (r"\s*\bunderscore\b\s*", "_"),
        (r"\s*\b(?:hyphen|dash)\b\s*", "-"),
        (r"\s*\bdot\b\s*", "."),
    ):
        local = re.sub(pattern, repl, local, flags=re.IGNORECASE)
        domain = re.sub(pattern, repl, domain, flags=re.IGNORECASE)
    local_clean = re.sub(r"\s+", "", local).lower()
    domain_clean = re.sub(r"\s+", "", domain).strip(".").lower()
    if not local_clean or not domain_clean:
        return raw.strip()
    candidate = f"{local_clean}@{domain_clean}"
    if re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", candidate):
        return candidate
    return raw.strip()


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
        sat_hours = ""
        if cfg.saturday_open_hour is not None and cfg.saturday_close_hour is not None:
            sat_open = (
                now.replace(hour=cfg.saturday_open_hour, minute=0).strftime("%I %p").lstrip("0")
            )
            sat_close = (
                now.replace(hour=cfg.saturday_close_hour, minute=0).strftime("%I %p").lstrip("0")
            )
            sat_hours = f", and Saturday {sat_open} to {sat_close}"
        super().__init__(
            instructions=INSTRUCTIONS.format(
                today=now.strftime("%A, %B %d, %Y"),
                now=now.strftime("%I:%M %p"),
                tz=cfg.tz.key,
                open_h=now.replace(hour=cfg.open_hour, minute=0).strftime("%I %p").lstrip("0"),
                close_h=now.replace(hour=cfg.close_hour, minute=0).strftime("%I %p").lstrip("0"),
                sat_hours=sat_hours,
            ),
            tools=[EndCallTool(end_instructions="Say a brief, warm goodbye.")],
        )
        self._orchestrator = orchestrator
        self._session_id = session_id or str(uuid.uuid4())
        self._room: Any = None
        self.booked_event_ids: list[str] = []
        self.mcp_enabled: bool = False

    def bind_room(self, room: Any) -> None:
        """Attach the active LiveKit room for publishing UI data-channel events."""
        self._room = room

    async def _publish_ui_event(self, payload: dict[str, Any]) -> None:
        if self._room is None:
            return
        local_participant = getattr(self._room, "local_participant", None)
        if local_participant is None:
            return
        try:
            data = json.dumps(payload).encode("utf-8")
            await local_participant.publish_data(data, reliable=True, topic="sbp.ui_events")
        except Exception:
            logger.debug("failed to publish sbp.ui_events payload", exc_info=True)

    def attach_mcp_toolset(self, mcp_settings: McpSettings) -> None:
        """Enable MCP tool routing at the composition boundary when configured."""
        self.mcp_enabled = bool(mcp_settings.enabled)

    def _new_context(self) -> RequestContext:
        state = self._orchestrator.get_state(self._session_id)
        return RequestContext(
            request_id=str(uuid.uuid4()),
            session_id=self._session_id,
            caller_id=state.caller_id,
            verification_status="verified" if state.is_verified else "unverified",
            locale=state.locale,
        )

    @function_tool
    async def check_availability(
        self,
        context: RunContext,
        date: str,
        time: str | None = None,
        duration_minutes: int = 30,
        provider: str | None = None,
    ) -> str:
        """Check whether a time is free, or list open times on a day.

        Args:
            date: Day in YYYY-MM-DD format.
            time: Start time in 24-hour HH:MM format. Omit to list open times that day.
            duration_minutes: Appointment length in minutes.
            provider: Optional provider name configured in the clinic knowledge base.
        """
        req_ctx = self._new_context()
        self._orchestrator.update_booking_draft(
            self._session_id,
            date=date,
            time=time,
            duration_minutes=duration_minutes,
        )
        result = await asyncio.to_thread(
            self._orchestrator.check_availability,
            req_ctx,
            date=date,
            time=time,
            duration_minutes=duration_minutes,
            provider=provider,
        )
        if result.ok and result.data and result.data.get("slots"):
            await self._publish_ui_event(
                {
                    "type": "slots_offered",
                    "date": date,
                    "provider": provider or get_default_provider(),
                    "slots": [
                        str(s.get("time") or s.get("label") or "") for s in result.data["slots"]
                    ],
                }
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
        phone: str | None = None,
        provider: str | None = None,
    ) -> str:
        """Create the calendar event. Only call after the caller has explicitly confirmed all details.

        Args:
            name: Caller's name.
            date: Day in YYYY-MM-DD format.
            time: Start time in 24-hour HH:MM format.
            purpose: Short description of the appointment, e.g. "Haircut" or "Dental checkup".
            duration_minutes: Appointment length in minutes.
            email: Caller's email for a calendar invite, if they gave one.
            phone: Caller's phone number (stored as caller_id for future lookup/reschedule/cancel).
            provider: Optional provider name configured in the clinic knowledge base.
        """
        state = self._orchestrator.get_state(self._session_id)
        email = normalize_spoken_email(email)
        if phone and phone.strip():
            state.set_verified_caller(phone.strip())
        elif email and email.strip() and not state.caller_id:
            state.set_verified_caller(email.strip())
        elif not state.caller_id and name.strip():
            state.set_verified_caller(name.strip())
        req_ctx = self._new_context()
        self._orchestrator.update_booking_draft(
            self._session_id,
            name=name,
            date=date,
            time=time,
            purpose=purpose,
            duration_minutes=duration_minutes,
            email=email,
        )
        result = await asyncio.to_thread(
            self._orchestrator.book_appointment,
            req_ctx,
            name=name,
            date=date,
            time=time,
            purpose=purpose,
            duration_minutes=duration_minutes,
            email=email,
            provider=provider,
            confirmed=True,
        )
        if result.ok and result.data and result.data.get("event_id"):
            self.booked_event_ids.append(str(result.data["event_id"]))
        if result.ok and result.data:
            await self._publish_ui_event(
                {
                    "type": "booking_updated",
                    "action": "created",
                    "booking": {
                        "id": str(result.data.get("booking_id") or result.data.get("event_id", "")),
                        "provider": provider or name,
                        "service": purpose,
                        "date": date,
                        "time": time,
                        "status": "Confirmed",
                    },
                }
            )
        return _spoken_message(
            result,
            "Booking failed due to a calendar error. Apologize and suggest trying again.",
        )

    @function_tool
    async def verify_caller(self, context: RunContext, caller_id: str) -> str:
        """Record verified caller identity (e.g. phone number or email) before viewing or modifying bookings.

        Args:
            caller_id: Verified caller phone number or email.
        """
        cleaned_id = caller_id.strip()
        if "@" in cleaned_id or _SPOKEN_AT_RE.search(cleaned_id):
            cleaned_id = normalize_spoken_email(cleaned_id) or cleaned_id
        state = self._orchestrator.get_state(self._session_id)
        state.set_verified_caller(cleaned_id)
        return f"Caller verified as {state.caller_id}."

    @function_tool
    async def list_bookings(
        self,
        context: RunContext,
        status: BookingStatus | None = None,
    ) -> str:
        """List existing appointments for the verified caller.

        Args:
            status: Optional filter ('confirmed' or 'cancelled').
        """
        req_ctx = self._new_context()
        result = await asyncio.to_thread(
            self._orchestrator.list_bookings,
            req_ctx,
            status=status,
        )
        return _spoken_message(result, "Unable to retrieve bookings right now.")

    @function_tool
    async def reschedule_appointment(
        self,
        context: RunContext,
        booking_id: str,
        new_date: str,
        new_time: str,
        duration_minutes: int | None = None,
    ) -> str:
        """Reschedule an existing confirmed appointment after explicit caller confirmation.

        Args:
            booking_id: Booking ID to reschedule.
            new_date: New date in YYYY-MM-DD format.
            new_time: New start time in 24-hour HH:MM format.
            duration_minutes: Optional updated duration in minutes.
        """
        req_ctx = self._new_context()
        result = await asyncio.to_thread(
            self._orchestrator.reschedule_appointment,
            req_ctx,
            booking_id=booking_id,
            new_date=new_date,
            new_time=new_time,
            duration_minutes=duration_minutes,
            confirmed=True,
        )
        if result.ok and result.data:
            await self._publish_ui_event(
                {
                    "type": "booking_updated",
                    "action": "rescheduled",
                    "booking": {
                        "id": str(result.data.get("booking_id", booking_id)),
                        "provider": str(result.data.get("caller_name") or "Caller"),
                        "service": str(result.data.get("purpose") or "Appointment"),
                        "date": new_date,
                        "time": new_time,
                        "status": "Rescheduled",
                    },
                }
            )
        return _spoken_message(result, "Unable to reschedule that appointment right now.")

    @function_tool
    async def cancel_appointment(
        self,
        context: RunContext,
        booking_id: str,
        reason: str | None = None,
    ) -> str:
        """Cancel an existing appointment after explicit caller confirmation.

        Args:
            booking_id: Booking ID to cancel.
            reason: Optional cancellation reason.
        """
        req_ctx = self._new_context()
        result = await asyncio.to_thread(
            self._orchestrator.cancel_appointment,
            req_ctx,
            booking_id=booking_id,
            reason=reason,
            confirmed=True,
        )
        if result.ok and result.data:
            start_at = str(result.data.get("start_at") or "")
            cancelled_date = start_at[:10] if len(start_at) >= 10 else ""
            cancelled_time = start_at[11:16] if len(start_at) >= 16 else ""
            await self._publish_ui_event(
                {
                    "type": "booking_updated",
                    "action": "cancelled",
                    "booking": {
                        "id": str(result.data.get("booking_id", booking_id)),
                        "provider": str(result.data.get("caller_name") or "Caller"),
                        "service": str(result.data.get("purpose") or "Appointment"),
                        "date": cancelled_date,
                        "time": cancelled_time,
                        "status": "Cancelled",
                    },
                }
            )
        return _spoken_message(result, "Unable to cancel that appointment right now.")

    @function_tool
    async def set_language(self, context: RunContext, language: str) -> str:
        """Switch the active conversation language between English ('en') and Hindi ('hi').

        Args:
            language: Target language code or name ('en', 'hi', 'english', or 'hindi').
        """
        locale = self._orchestrator.set_language(self._session_id, language)
        if locale == "hi":
            return "Language switched to Hindi."
        return "Language switched to English."

    @function_tool
    async def search_knowledge(
        self,
        context: RunContext,
        query: str,
        category: str | None = None,
    ) -> str:
        """Search the knowledge base for business hours, services, providers, or policies.

        Args:
            query: The caller's question or topic.
            category: Optional knowledge category filter.
        """
        req_ctx = self._new_context()
        result = await asyncio.to_thread(
            self._orchestrator.search_knowledge,
            req_ctx,
            query=query,
            category=category,
        )
        return _spoken_message(
            result,
            "I don't have that information right now.",
        )

    @function_tool
    async def request_handoff(
        self,
        context: RunContext,
        reason: str,
        summary: str,
        priority: HandoffPriority = "normal",
        callback_contact: str | None = None,
    ) -> str:
        """Escalate the conversation to a human staff member for follow-up.

        Args:
            reason: Short reason for escalation.
            summary: Summary of what the caller needs.
            priority: Urgency level: 'low', 'normal', 'high', or 'urgent'.
            callback_contact: Optional phone number or email for callback.
        """
        req_ctx = self._new_context()
        result = await asyncio.to_thread(
            self._orchestrator.request_handoff,
            req_ctx,
            reason=reason,
            summary=summary,
            priority=priority,
            callback_contact=callback_contact,
        )
        if result.ok and result.data:
            await self._publish_ui_event(
                {
                    "type": "callback_requested",
                    "ticket_id": str(result.data.get("ticket_id", "HO-1")),
                    "summary": summary,
                }
            )
        return _spoken_message(
            result,
            "I've noted your request for a human team member to follow up.",
        )

    @function_tool
    async def call_mcp_tool(
        self,
        context: RunContext,
        tool_name: str,
        arguments_json: str = "{}",
    ) -> str:
        """Invoke a read-only MCP tool exposed by the configured MCP server.

        Args:
            tool_name: Name of the MCP tool (e.g. 'get_business_hours').
            arguments_json: JSON object string of arguments for the tool.
        """
        if not self.mcp_enabled:
            return "External tool integration is currently disabled."
        try:
            parsed: dict[str, Any] = json.loads(arguments_json) if arguments_json else {}
        except json.JSONDecodeError:
            return "Invalid arguments format for tool call."
        req_ctx = self._new_context()
        result = await asyncio.to_thread(
            self._orchestrator.call_mcp_tool,
            req_ctx,
            tool_name=tool_name,
            arguments=parsed,
        )
        return _spoken_message(
            result,
            "That information is currently unavailable.",
        )
