"""Conversation state, mid-turn correction tracking, and language state for voice sessions."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

SupportedLocale = Literal["en", "hi"]


class PendingBooking(BaseModel):
    """In-progress booking details collected across turns before final confirmation."""

    name: str | None = None
    date: str | None = None
    time: str | None = None
    purpose: str | None = None
    duration_minutes: int = 30
    email: str | None = None
    confirmed: bool = False

    def is_complete(self) -> bool:
        """Return True when all required booking fields are populated."""
        return bool(self.name and self.date and self.time and self.purpose)


class ConversationState(BaseModel):
    """Per-session voice conversation state managed by the orchestrator."""

    session_id: str = Field(min_length=1)
    locale: SupportedLocale = "en"
    caller_id: str | None = None
    is_verified: bool = False
    pending_booking: PendingBooking = Field(default_factory=PendingBooking)
    booked_event_ids: list[str] = Field(default_factory=list)
    correction_count: int = 0

    def set_verified_caller(self, caller_id: str) -> None:
        """Mark the caller as verified for booking read/modify operations."""
        self.caller_id = caller_id.strip()
        self.is_verified = bool(self.caller_id)

    def set_locale(self, locale: str) -> SupportedLocale:
        """Switch active conversation language between English ('en') and Hindi ('hi')."""
        normalized = locale.strip().lower()
        if normalized.startswith("hi") or normalized in {"hindi", "hinglish"}:
            self.locale = "hi"
        else:
            self.locale = "en"
        return self.locale

    def update_booking_draft(
        self,
        *,
        name: str | None = None,
        date: str | None = None,
        time: str | None = None,
        purpose: str | None = None,
        duration_minutes: int | None = None,
        email: str | None = None,
    ) -> bool:
        """Update pending booking fields and invalidate prior confirmation on mid-turn changes.

        Returns True if an existing field was modified (a mid-turn correction).
        """
        draft = self.pending_booking
        corrected = False

        updates: dict[str, object] = {}
        if name is not None:
            updates["name"] = name
        if date is not None:
            updates["date"] = date
        if time is not None:
            updates["time"] = time
        if purpose is not None:
            updates["purpose"] = purpose
        if duration_minutes is not None:
            updates["duration_minutes"] = duration_minutes
        if email is not None:
            updates["email"] = email

        for field, new_val in updates.items():
            old_val = getattr(draft, field)
            if old_val is not None and old_val != new_val:
                corrected = True
            setattr(draft, field, new_val)

        if corrected:
            draft.confirmed = False
            self.correction_count += 1

        return corrected

    def mark_confirmed(self) -> None:
        """Mark the current pending booking draft as explicitly confirmed by the caller."""
        self.pending_booking.confirmed = True

    def record_booked_event(self, event_id: str) -> None:
        """Record a successfully booked event ID and reset the pending draft."""
        self.booked_event_ids.append(event_id)
        self.pending_booking = PendingBooking()
