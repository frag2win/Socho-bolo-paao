"""Instance-scoped Google Calendar API client."""

from __future__ import annotations

import json
import threading
from datetime import date, datetime, time, timedelta
from typing import Any

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from app.core.config import GoogleCalendarSettings
from app.core.exceptions import (
    ExternalServiceTimeoutError,
    ExternalServiceUnavailableError,
)
from app.core.logging import get_logger

SCOPES = ["https://www.googleapis.com/auth/calendar.events"]
logger = get_logger(__name__)


class GoogleCalendarClient:
    """Non-global Google Calendar API v3 client configured via GoogleCalendarSettings."""

    def __init__(self, settings: GoogleCalendarSettings) -> None:
        self._settings = settings
        self._cached_creds: Credentials | None = None
        self._local = threading.local()

    @property
    def settings(self) -> GoogleCalendarSettings:
        return self._settings

    def get_credentials(self) -> Credentials:
        """Load or refresh OAuth2 credentials without leaking token contents."""
        if self._cached_creds and self._cached_creds.valid:
            return self._cached_creds

        token_json = self._settings.token_json.get_secret_value()
        if token_json:
            try:
                creds = self._cached_creds or Credentials.from_authorized_user_info(
                    json.loads(token_json), SCOPES
                )
                creds.refresh(Request())
                self._cached_creds = creds
                return creds
            except Exception as exc:
                logger.warning("failed to refresh GOOGLE_TOKEN_JSON", exc_info=False)
                raise ExternalServiceUnavailableError(
                    "Calendar authentication is unavailable."
                ) from exc

        creds: Credentials | None = None
        token_file = self._settings.token_file
        if token_file.exists():
            creds = Credentials.from_authorized_user_file(str(token_file), SCOPES)
        if creds and creds.valid:
            self._cached_creds = creds
            return creds
        if creds and creds.expired and creds.refresh_token:
            try:
                creds.refresh(Request())
            except Exception as exc:
                raise ExternalServiceUnavailableError(
                    "Calendar authentication refresh failed."
                ) from exc
        else:
            if not self._settings.credentials_file.exists():
                raise ExternalServiceUnavailableError(
                    "Google Calendar credentials are not configured."
                )
            flow = InstalledAppFlow.from_client_secrets_file(
                str(self._settings.credentials_file), SCOPES
            )
            creds = flow.run_local_server(port=0)

        token_file.write_text(creds.to_json())
        self._cached_creds = creds
        return creds

    def _service(self) -> Any:
        # googleapiclient services aren't thread-safe; cache one per thread and
        # rebuild if credentials were refreshed/rotated.
        creds = self.get_credentials()
        svc = getattr(self._local, "service", None)
        svc_creds = getattr(self._local, "service_creds", None)
        if svc is None or svc_creds is not creds:
            svc = build("calendar", "v3", credentials=creds, cache_discovery=False)
            self._local.service = svc
            self._local.service_creds = creds
        return svc

    def busy_intervals(self, start: datetime, end: datetime) -> list[tuple[datetime, datetime]]:
        """Fetch busy (non-transparent) event intervals overlapping [start, end)."""
        if self._settings.simulate_timeout:
            raise ExternalServiceTimeoutError("Calendar lookup timed out (simulated).")
        try:
            items = (
                self._service()
                .events()
                .list(
                    calendarId=self._settings.calendar_id,
                    timeMin=start.isoformat(),
                    timeMax=end.isoformat(),
                    singleEvents=True,
                    orderBy="startTime",
                )
                .execute()
                .get("items", [])
            )
        except TimeoutError as exc:
            raise ExternalServiceTimeoutError("Calendar lookup timed out.") from exc
        except HttpError as exc:
            raise ExternalServiceUnavailableError("Calendar service returned an error.") from exc
        except ExternalServiceUnavailableError:
            raise
        except Exception as exc:
            raise ExternalServiceUnavailableError("Calendar service is unavailable.") from exc

        tz = self._settings.tz
        busy: list[tuple[datetime, datetime]] = []
        for ev in items:
            if ev.get("transparency") == "transparent" or ev.get("status") == "cancelled":
                continue
            s, e = ev["start"], ev["end"]
            if "dateTime" in s:
                busy.append(
                    (datetime.fromisoformat(s["dateTime"]), datetime.fromisoformat(e["dateTime"]))
                )
            else:
                busy.append(
                    (
                        datetime.combine(date.fromisoformat(s["date"]), time(0), tz),
                        datetime.combine(date.fromisoformat(e["date"]), time(0), tz),
                    )
                )
        return busy

    def create_event(
        self,
        *,
        summary: str,
        start: datetime,
        duration: timedelta,
        description: str = "",
        attendee_email: str | None = None,
    ) -> dict[str, Any]:
        """Create a Google Calendar event."""
        body: dict[str, Any] = {
            "summary": summary,
            "description": description,
            "start": {"dateTime": start.isoformat(), "timeZone": str(self._settings.tz)},
            "end": {"dateTime": (start + duration).isoformat(), "timeZone": str(self._settings.tz)},
        }
        if attendee_email:
            body["attendees"] = [{"email": attendee_email}]
        try:
            return (
                self._service()
                .events()
                .insert(
                    calendarId=self._settings.calendar_id,
                    body=body,
                    sendUpdates="all" if attendee_email else "none",
                )
                .execute()
            )
        except TimeoutError as exc:
            raise ExternalServiceTimeoutError("Calendar booking timed out.") from exc
        except HttpError as exc:
            raise ExternalServiceUnavailableError("Calendar booking failed.") from exc
        except ExternalServiceUnavailableError:
            raise
        except Exception as exc:
            raise ExternalServiceUnavailableError("Calendar service is unavailable.") from exc

    def add_call_summary(self, event_id: str, summary: str) -> None:
        """Append the post-call summary to an event's description."""
        try:
            events = self._service().events()
            current = (
                events.get(calendarId=self._settings.calendar_id, eventId=event_id)
                .execute()
                .get("description", "")
            )
            body = {"description": f"{current}\n\nCall summary\n{summary}".strip()}
            events.patch(
                calendarId=self._settings.calendar_id, eventId=event_id, body=body
            ).execute()
        except TimeoutError as exc:
            raise ExternalServiceTimeoutError("Calendar summary update timed out.") from exc
        except HttpError as exc:
            raise ExternalServiceUnavailableError("Calendar summary update failed.") from exc
        except ExternalServiceUnavailableError:
            raise
        except Exception as exc:
            raise ExternalServiceUnavailableError("Calendar service is unavailable.") from exc

    def update_event(
        self,
        event_id: str,
        *,
        start: datetime,
        duration: timedelta,
    ) -> dict[str, Any]:
        """Update an existing Google Calendar event's start and end time."""
        body: dict[str, Any] = {
            "start": {"dateTime": start.isoformat(), "timeZone": str(self._settings.tz)},
            "end": {"dateTime": (start + duration).isoformat(), "timeZone": str(self._settings.tz)},
        }
        try:
            return (
                self._service()
                .events()
                .patch(
                    calendarId=self._settings.calendar_id,
                    eventId=event_id,
                    body=body,
                    sendUpdates="all",
                )
                .execute()
            )
        except TimeoutError as exc:
            raise ExternalServiceTimeoutError("Calendar reschedule timed out.") from exc
        except HttpError as exc:
            raise ExternalServiceUnavailableError("Calendar reschedule failed.") from exc
        except ExternalServiceUnavailableError:
            raise
        except Exception as exc:
            raise ExternalServiceUnavailableError("Calendar service is unavailable.") from exc

    def delete_event(self, event_id: str) -> None:
        """Delete a Google Calendar event (ignoring 404/410 if already removed)."""
        try:
            (
                self._service()
                .events()
                .delete(
                    calendarId=self._settings.calendar_id,
                    eventId=event_id,
                    sendUpdates="all",
                )
                .execute()
            )
        except TimeoutError as exc:
            raise ExternalServiceTimeoutError("Calendar cancellation timed out.") from exc
        except HttpError as exc:
            status = getattr(getattr(exc, "resp", None), "status", None)
            if status in (404, 410):
                return
            raise ExternalServiceUnavailableError("Calendar cancellation failed.") from exc
        except ExternalServiceUnavailableError:
            raise
        except Exception as exc:
            raise ExternalServiceUnavailableError("Calendar service is unavailable.") from exc
