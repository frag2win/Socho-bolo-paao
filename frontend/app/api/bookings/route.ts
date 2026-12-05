import { NextResponse } from 'next/server';
import { randomUUID } from 'node:crypto';
import { existsSync } from 'node:fs';
import type { BookingItem, BookingStatus } from '@/lib/bookings';
import {
  createGoogleCalendarEvent,
  deleteGoogleCalendarEvent,
  patchGoogleCalendarEvent,
} from '@/lib/google-calendar';
import { getClinicTimezone, getServiceDurationMinutes, loadKbConfig } from '@/lib/kb';
import { getDbPath, withSqliteDb } from '@/lib/server-db';

export const dynamic = 'force-dynamic';

interface SqliteBookingRow {
  booking_id: string | null;
  caller_name: string;
  provider?: string | null;
  purpose: string;
  start_at: string;
  end_at?: string | null;
  status: string | null;
  call_summary?: string | null;
}

function formatIsoTime(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleTimeString('en-US', {
    hour: 'numeric',
    minute: '2-digit',
    hour12: true,
    timeZone: getClinicTimezone(),
  });
}

function normalizeStatus(raw: string | null): BookingStatus {
  if (raw === 'cancelled') return 'Cancelled';
  if (raw === 'rescheduled') return 'Rescheduled';
  return 'Confirmed';
}

function getTimeZoneOffset(
  timeZone: string,
  refDate: Date
): { offsetStr: string; offsetMinutes: number } {
  try {
    const parts = new Intl.DateTimeFormat('en-US', {
      timeZone,
      timeZoneName: 'shortOffset',
    }).formatToParts(refDate);
    const tzName = parts.find((p) => p.type === 'timeZoneName')?.value ?? 'GMT+5:30';
    if (tzName === 'GMT' || tzName === 'UTC') {
      return { offsetStr: '+00:00', offsetMinutes: 0 };
    }
    const m = tzName.match(/GMT([+-])(\d{1,2})(?::(\d{2}))?/);
    if (!m) return { offsetStr: '+05:30', offsetMinutes: 330 };
    const sign = m[1] === '-' ? -1 : 1;
    const h = Number(m[2]);
    const min = Number(m[3] ?? '0');
    const pad = (n: number) => String(n).padStart(2, '0');
    return {
      offsetStr: `${m[1]}${pad(h)}:${pad(min)}`,
      offsetMinutes: sign * (h * 60 + min),
    };
  } catch {
    return { offsetStr: '+05:30', offsetMinutes: 330 };
  }
}

const ALLOWED_STATUSES = new Set(['confirmed', 'rescheduled', 'cancelled']);

function isValidDateStr(value: string): boolean {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value.trim())) return false;
  return !Number.isNaN(Date.parse(`${value.trim()}T12:00:00Z`));
}

function isValidTimeStr(value: string): boolean {
  const trimmed = value.trim();
  const ampm = trimmed.match(/^(\d{1,2}):(\d{2})\s*(AM|PM)$/i);
  if (ampm) {
    const h = Number(ampm[1]);
    const m = Number(ampm[2]);
    return h >= 1 && h <= 12 && m >= 0 && m <= 59;
  }
  const hm = trimmed.match(/^(\d{1,2}):(\d{2})$/);
  if (hm) {
    const h = Number(hm[1]);
    const m = Number(hm[2]);
    return h >= 0 && h <= 23 && m >= 0 && m <= 59;
  }
  return false;
}

function toIsoStartEnd(dateStr: string, timeStr: string, durationMinutes = 30) {
  let hours = 10;
  let minutes = 0;
  const ampm = timeStr.trim().match(/^(\d{1,2}):(\d{2})\s*(AM|PM)$/i);
  if (ampm) {
    hours = Number(ampm[1]) % 12;
    if (ampm[3].toUpperCase() === 'PM') hours += 12;
    minutes = Number(ampm[2]);
  } else {
    const hm = timeStr.trim().match(/^(\d{1,2}):(\d{2})$/);
    if (hm) {
      hours = Number(hm[1]);
      minutes = Number(hm[2]);
    }
  }
  const pad = (n: number) => String(n).padStart(2, '0');
  const tz = getClinicTimezone();
  const { offsetStr, offsetMinutes } = getTimeZoneOffset(tz, new Date(`${dateStr}T12:00:00Z`));
  const startIso = `${dateStr}T${pad(hours)}:${pad(minutes)}:00${offsetStr}`;
  const startMs = Date.parse(startIso);
  if (Number.isNaN(startMs)) {
    return { startIso, endIso: startIso };
  }
  const endMs = startMs + durationMinutes * 60_000;
  const tzEnd = new Date(endMs + offsetMinutes * 60_000);
  const endIso = `${tzEnd.getUTCFullYear()}-${pad(tzEnd.getUTCMonth() + 1)}-${pad(tzEnd.getUTCDate())}T${pad(tzEnd.getUTCHours())}:${pad(tzEnd.getUTCMinutes())}:00${offsetStr}`;
  return { startIso, endIso };
}

export async function GET() {
  const bookings = await withSqliteDb(
    true,
    (db) => {
      const defaultProvider = loadKbConfig().defaultProvider;
      let rows: SqliteBookingRow[] = [];
      try {
        rows = db
          .prepare(
            `SELECT booking_id, caller_name, provider, purpose, start_at, end_at, status, call_summary
             FROM scheduling_bookings
             ORDER BY start_at ASC
             LIMIT 200`
          )
          .all() as unknown as SqliteBookingRow[];
      } catch {
        rows = db
          .prepare(
            `SELECT booking_id, caller_name, purpose, start_at, end_at, status
             FROM scheduling_bookings
             ORDER BY start_at ASC
             LIMIT 200`
          )
          .all() as unknown as SqliteBookingRow[];
      }

      return rows.map((row, idx): BookingItem => {
        const startMs = Date.parse(row.start_at);
        const endMs = row.end_at ? Date.parse(row.end_at) : NaN;
        const durationMinutes =
          !Number.isNaN(startMs) && !Number.isNaN(endMs) && endMs > startMs
            ? Math.round((endMs - startMs) / 60000)
            : getServiceDurationMinutes(row.purpose);
        return {
          id: row.booking_id || `APT-${idx + 1}`,
          provider: row.provider || row.caller_name || defaultProvider,
          service: row.purpose || 'Appointment',
          date: row.start_at.slice(0, 10),
          time: formatIsoTime(row.start_at),
          durationMinutes,
          status: normalizeStatus(row.status),
          note: row.call_summary?.trim() || '',
        };
      });
    },
    [] as BookingItem[]
  );

  return NextResponse.json({ bookings });
}

export async function POST(req: Request) {
  const body = (await req.json().catch(() => ({}))) as {
    provider?: string;
    patientName?: string;
    service?: string;
    date?: string;
    time?: string;
    phone?: string;
    note?: string;
    durationMinutes?: number;
  };
  if (!body.date || !body.time) {
    return NextResponse.json({ error: 'date and time are required' }, { status: 400 });
  }
  if (!isValidDateStr(body.date) || !isValidTimeStr(body.time)) {
    return NextResponse.json({ error: 'Invalid date or time format' }, { status: 400 });
  }
  if (!existsSync(getDbPath())) {
    return NextResponse.json({ error: 'Booking database is unavailable.' }, { status: 503 });
  }

  const kb = loadKbConfig();
  const bookingId = `bkg-${randomUUID().slice(0, 12)}`;
  const providerName = body.provider?.trim() || kb.defaultProvider;
  const callerName = body.patientName?.trim() || 'Walk-in Patient';
  const callerId = body.phone?.trim() || callerName;
  const cleanedCaller = callerId.trim().toLowerCase().replace(/[\s-]/g, '').replace(/^\++/, '');
  const callerIdNorm =
    /^\d+$/.test(cleanedCaller) && cleanedCaller.length >= 10
      ? cleanedCaller.slice(-10)
      : cleanedCaller;
  const purpose = body.service?.trim() || kb.defaultService;
  const durationMinutes =
    typeof body.durationMinutes === 'number' && body.durationMinutes > 0
      ? body.durationMinutes
      : getServiceDurationMinutes(purpose);
  const note = body.note?.trim() || '';
  const { startIso, endIso } = toIsoStartEnd(body.date, body.time, durationMinutes);
  const nowIso = new Date().toISOString();

  let conflict = false;
  const saved = await withSqliteDb(
    false,
    (db) => {
      db.exec('BEGIN IMMEDIATE');
      try {
        try {
          const overlap = db
            .prepare(
              `SELECT 1 FROM scheduling_bookings
               WHERE status = 'confirmed' AND provider = ? AND start_at < ? AND end_at > ?
               LIMIT 1`
            )
            .get(providerName, endIso, startIso);
          if (overlap) {
            conflict = true;
            db.exec('ROLLBACK');
            return false;
          }
          db.prepare(
            `INSERT INTO scheduling_bookings (
              booking_id, idempotency_key, request_id, event_id, caller_id, caller_id_norm,
              caller_name, provider, purpose, start_at, end_at, attendee_email, call_summary, status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'confirmed', ?)`
          ).run(
            bookingId,
            bookingId,
            bookingId,
            `local-${bookingId}`,
            callerId,
            callerIdNorm,
            callerName,
            providerName,
            purpose,
            startIso,
            endIso,
            null,
            note || null,
            nowIso
          );
        } catch (err) {
          const msg = err instanceof Error ? err.message : '';
          if (
            msg.includes('no column named provider') ||
            msg.includes('no column named caller_id_norm')
          ) {
            const overlap = db
              .prepare(
                `SELECT 1 FROM scheduling_bookings
                 WHERE status = 'confirmed' AND start_at < ? AND end_at > ?
                 LIMIT 1`
              )
              .get(endIso, startIso);
            if (overlap) {
              conflict = true;
              db.exec('ROLLBACK');
              return false;
            }
            db.prepare(
              `INSERT INTO scheduling_bookings (
                booking_id, idempotency_key, request_id, event_id, caller_id,
                caller_name, purpose, start_at, end_at, attendee_email, status, created_at
              ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'confirmed', ?)`
            ).run(
              bookingId,
              bookingId,
              bookingId,
              `local-${bookingId}`,
              callerId,
              callerName,
              purpose,
              startIso,
              endIso,
              null,
              nowIso
            );
          } else {
            throw err;
          }
        }
        db.exec('COMMIT');
        return true;
      } catch {
        try {
          db.exec('ROLLBACK');
        } catch {
          // ignore
        }
        conflict = true;
        return false;
      }
    },
    false
  );

  if (conflict) {
    return NextResponse.json(
      { error: 'That time slot is already booked or conflicts with an existing booking.' },
      { status: 409 }
    );
  }
  if (!saved) {
    return NextResponse.json({ error: 'Could not persist booking.' }, { status: 500 });
  }

  const gcalEventId = await createGoogleCalendarEvent({
    summary: `${purpose} - ${callerName}`,
    description: `Booked via Calendar UI for ${callerName} (${providerName}).`,
    startIso,
    endIso,
  });
  if (gcalEventId) {
    await withSqliteDb(
      false,
      (db) => {
        db.prepare(`UPDATE scheduling_bookings SET event_id = ? WHERE booking_id = ?`).run(
          gcalEventId,
          bookingId
        );
        return true;
      },
      false
    );
  }

  const item: BookingItem = {
    id: bookingId,
    provider: providerName,
    service: purpose,
    date: body.date,
    time: formatIsoTime(startIso),
    durationMinutes,
    status: 'Confirmed',
    note,
  };
  return NextResponse.json({ booking: item, persisted: true }, { status: 201 });
}

export async function PATCH(req: Request) {
  const body = (await req.json().catch(() => ({}))) as {
    id?: string;
    date?: string;
    time?: string;
    status?: BookingStatus;
  };
  if (!body.id) {
    return NextResponse.json({ error: 'id is required' }, { status: 400 });
  }
  if ((body.date && !isValidDateStr(body.date)) || (body.time && !isValidTimeStr(body.time))) {
    return NextResponse.json({ error: 'Invalid date or time format' }, { status: 400 });
  }
  if (body.status && !ALLOWED_STATUSES.has(body.status.toLowerCase())) {
    return NextResponse.json({ error: 'Invalid booking status' }, { status: 400 });
  }
  if (!existsSync(getDbPath())) {
    return NextResponse.json({ error: 'Booking database is unavailable.' }, { status: 503 });
  }

  let conflict = false;
  let cancelledError = false;
  let changes = 0;
  let eventIdToSync: string | null = null;
  let syncIso: { startIso: string; endIso: string } | null = null;
  const updated = await withSqliteDb(
    false,
    (db) => {
      db.exec('BEGIN IMMEDIATE');
      try {
        const existing = db
          .prepare(
            `SELECT status, provider, purpose, event_id FROM scheduling_bookings WHERE booking_id = ?`
          )
          .get(body.id as string) as
          | { status?: string; provider?: string; purpose?: string; event_id?: string | null }
          | undefined;
        if (!existing) {
          changes = 0;
          db.exec('COMMIT');
          return true;
        }
        if (existing.status === 'cancelled') {
          cancelledError = true;
          db.exec('ROLLBACK');
          return false;
        }
        eventIdToSync = existing.event_id ?? null;
        if (body.date && body.time) {
          const durationMinutes = getServiceDurationMinutes(existing.purpose);
          const { startIso, endIso } = toIsoStartEnd(body.date, body.time, durationMinutes);
          syncIso = { startIso, endIso };
          const curProvider = existing.provider || loadKbConfig().defaultProvider;
          const overlap = db
            .prepare(
              `SELECT 1 FROM scheduling_bookings
               WHERE status = 'confirmed' AND booking_id != ? AND provider = ? AND start_at < ? AND end_at > ?
               LIMIT 1`
            )
            .get(body.id as string, curProvider, endIso, startIso);
          if (overlap) {
            conflict = true;
            db.exec('ROLLBACK');
            return false;
          }
          const res = db
            .prepare(
              `UPDATE scheduling_bookings
               SET start_at = ?, end_at = ?, updated_at = ?
               WHERE booking_id = ? AND status != 'cancelled'`
            )
            .run(startIso, endIso, new Date().toISOString(), body.id as string);
          changes = Number(res.changes ?? 0);
        } else if (body.status) {
          const res = db
            .prepare(
              `UPDATE scheduling_bookings SET status = ? WHERE booking_id = ? AND status != 'cancelled'`
            )
            .run(body.status.toLowerCase(), body.id as string);
          changes = Number(res.changes ?? 0);
        }
        db.exec('COMMIT');
        return true;
      } catch {
        try {
          db.exec('ROLLBACK');
        } catch {
          // ignore
        }
        conflict = true;
        return false;
      }
    },
    false
  );

  if (cancelledError) {
    return NextResponse.json(
      { error: 'Cancelled bookings cannot be rescheduled.' },
      { status: 409 }
    );
  }
  if (conflict) {
    return NextResponse.json(
      { error: 'That new time slot conflicts with an existing booking.' },
      { status: 409 }
    );
  }
  if (!updated) {
    return NextResponse.json({ error: 'Failed to update booking.' }, { status: 500 });
  }
  if (changes === 0) {
    return NextResponse.json({ error: 'Booking not found.' }, { status: 404 });
  }
  if (eventIdToSync) {
    if (syncIso) {
      await patchGoogleCalendarEvent(eventIdToSync, syncIso);
    } else if (body.status?.toLowerCase() === 'cancelled') {
      await deleteGoogleCalendarEvent(eventIdToSync);
    }
  }
  return NextResponse.json({ ok: true, persisted: true });
}

export async function DELETE(req: Request) {
  const body = (await req.json().catch(() => ({}))) as { id?: string };
  if (!body.id) {
    return NextResponse.json({ error: 'id is required' }, { status: 400 });
  }
  if (!existsSync(getDbPath())) {
    return NextResponse.json({ error: 'Booking database is unavailable.' }, { status: 503 });
  }

  let changes = 0;
  let eventIdToDelete: string | null = null;
  const cancelled = await withSqliteDb(
    false,
    (db) => {
      const existing = db
        .prepare(`SELECT event_id FROM scheduling_bookings WHERE booking_id = ?`)
        .get(body.id as string) as { event_id?: string | null } | undefined;
      eventIdToDelete = existing?.event_id ?? null;
      const res = db
        .prepare(`UPDATE scheduling_bookings SET status = 'cancelled' WHERE booking_id = ?`)
        .run(body.id as string);
      changes = Number(res.changes ?? 0);
      return true;
    },
    false
  );

  if (!cancelled) {
    return NextResponse.json({ error: 'Failed to cancel booking.' }, { status: 500 });
  }
  if (changes === 0) {
    return NextResponse.json({ error: 'Booking not found.' }, { status: 404 });
  }
  if (eventIdToDelete) {
    await deleteGoogleCalendarEvent(eventIdToDelete);
  }
  return NextResponse.json({ ok: true, persisted: true });
}
