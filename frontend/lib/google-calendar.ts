import { existsSync, readFileSync, writeFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { getClinicTimezone } from '@/lib/kb';

interface OAuthTokenPayload {
  token?: string;
  refresh_token?: string;
  token_uri?: string;
  client_id?: string;
  client_secret?: string;
  expiry?: string;
}

function resolveAgentFile(filename: string): string | null {
  const candidates = [
    resolve(process.cwd(), '..', 'agent', filename),
    resolve(process.cwd(), filename),
  ];
  for (const candidate of candidates) {
    if (existsSync(candidate)) return candidate;
  }
  return null;
}

function loadTokenPayload(): { payload: OAuthTokenPayload; filePath: string | null } | null {
  const envJson = process.env.GOOGLE_TOKEN_JSON?.trim();
  if (envJson) {
    try {
      return { payload: JSON.parse(envJson) as OAuthTokenPayload, filePath: null };
    } catch {
      return null;
    }
  }
  const tokenPath = process.env.GOOGLE_TOKEN_FILE
    ? resolve(process.env.GOOGLE_TOKEN_FILE)
    : resolveAgentFile('token.json');
  if (!tokenPath || !existsSync(tokenPath)) return null;
  try {
    return {
      payload: JSON.parse(readFileSync(tokenPath, 'utf-8')) as OAuthTokenPayload,
      filePath: tokenPath,
    };
  } catch {
    return null;
  }
}

async function getGoogleAccessToken(): Promise<string | null> {
  const loaded = loadTokenPayload();
  if (!loaded) return null;
  const { payload, filePath } = loaded;

  const expiryMs = payload.expiry ? Date.parse(payload.expiry) : 0;
  if (payload.token && expiryMs > Date.now() + 60_000) {
    return payload.token;
  }

  if (!payload.refresh_token || !payload.client_id || !payload.client_secret) {
    return payload.token || null;
  }

  try {
    const tokenUri = payload.token_uri || 'https://oauth2.googleapis.com/token';
    const res = await fetch(tokenUri, {
      method: 'POST',
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
      body: new URLSearchParams({
        client_id: payload.client_id,
        client_secret: payload.client_secret,
        refresh_token: payload.refresh_token,
        grant_type: 'refresh_token',
      }),
    });
    if (!res.ok) return payload.token || null;
    const data = (await res.json()) as { access_token?: string; expires_in?: number };
    if (!data.access_token) return payload.token || null;

    if (filePath) {
      try {
        const updated: OAuthTokenPayload = {
          ...payload,
          token: data.access_token,
          expiry: new Date(Date.now() + (data.expires_in ?? 3600) * 1000).toISOString(),
        };
        writeFileSync(filePath, JSON.stringify(updated));
      } catch {
        // Ignore read-only filesystem errors
      }
    }
    return data.access_token;
  } catch {
    return payload.token || null;
  }
}

export async function createGoogleCalendarEvent(input: {
  summary: string;
  description: string;
  startIso: string;
  endIso: string;
}): Promise<string | null> {
  const token = await getGoogleAccessToken();
  if (!token) return null;
  const calendarId = encodeURIComponent(process.env.CALENDAR_ID || 'primary');
  const tz = getClinicTimezone();

  try {
    const res = await fetch(
      `https://www.googleapis.com/calendar/v3/calendars/${calendarId}/events`,
      {
        method: 'POST',
        headers: {
          Authorization: `Bearer ${token}`,
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          summary: input.summary,
          description: input.description,
          start: { dateTime: input.startIso, timeZone: tz },
          end: { dateTime: input.endIso, timeZone: tz },
        }),
      }
    );
    if (!res.ok) return null;
    const data = (await res.json()) as { id?: string };
    return data.id || null;
  } catch {
    return null;
  }
}

export async function patchGoogleCalendarEvent(
  eventId: string | null | undefined,
  input: { startIso: string; endIso: string }
): Promise<boolean> {
  if (!eventId || eventId.startsWith('local-')) return false;
  const token = await getGoogleAccessToken();
  if (!token) return false;
  const calendarId = encodeURIComponent(process.env.CALENDAR_ID || 'primary');
  const tz = getClinicTimezone();

  try {
    const res = await fetch(
      `https://www.googleapis.com/calendar/v3/calendars/${calendarId}/events/${encodeURIComponent(eventId)}?sendUpdates=all`,
      {
        method: 'PATCH',
        headers: {
          Authorization: `Bearer ${token}`,
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          start: { dateTime: input.startIso, timeZone: tz },
          end: { dateTime: input.endIso, timeZone: tz },
        }),
      }
    );
    return res.ok;
  } catch {
    return false;
  }
}

export async function deleteGoogleCalendarEvent(
  eventId: string | null | undefined
): Promise<boolean> {
  if (!eventId || eventId.startsWith('local-')) return false;
  const token = await getGoogleAccessToken();
  if (!token) return false;
  const calendarId = encodeURIComponent(process.env.CALENDAR_ID || 'primary');

  try {
    const res = await fetch(
      `https://www.googleapis.com/calendar/v3/calendars/${calendarId}/events/${encodeURIComponent(eventId)}?sendUpdates=all`,
      {
        method: 'DELETE',
        headers: { Authorization: `Bearer ${token}` },
      }
    );
    return res.ok || res.status === 404 || res.status === 410;
  } catch {
    return false;
  }
}
