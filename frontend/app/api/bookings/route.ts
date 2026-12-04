import { NextResponse } from 'next/server';
import { randomUUID } from 'node:crypto';
import type { BookingItem, BookingStatus } from '@/lib/bookings';
import { withSqliteDb } from '@/lib/server-db';

export const dynamic = 'force-dynamic';

interface SqliteBookingRow {
  booking_id: string | null;
  caller_name: string;
  purpose: string;
  start_at: string;
  status: string | null;
}

function formatIsoTime(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleTimeString('en-US', {
    hour: 'numeric',
    minute: '2-digit',
    hour12: true,
    timeZone: process.env.TIMEZONE || 'Asia/Kolkata',
  });
}

function normalizeStatus(raw: string | null): BookingStatus {
  if (raw === 'cancelled') return 'Cancelled';
  if (raw === 'rescheduled') return 'Rescheduled';
  return 'Confirmed';
}

function toIsoStartEnd(dateStr: string, timeStr: string, durationMinutes = 30) {
  // Accept either 24h "14:00" or 12h "2:00 PM"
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
  const hh = String(hours).padStart(2, '0');
  const mm = String(minutes).padStart(2, '0');
  const startIso = `${dateStr}T${hh}:${mm}:00+05:30`;
  const endDate = new Date(new Date(startIso).getTime() + durationMinutes * 60_000);
  const endIso = Number.isNaN(endDate.getTime()) ? startIso : endDate.toISOString();
  return { startIso, endIso };
}

export async function GET() {
  const bookings = await withSqliteDb(
    true,
    (db) => {
      const rows = db
        .prepare(
          `SELECT booking_id, caller_name, purpose, start_at, status
           FROM scheduling_bookings
           ORDER BY start_at ASC`
        )
        .all() as unknown as SqliteBookingRow[];

      return rows.map((row, idx): BookingItem => {
        return {
          id: row.booking_id || `APT-${idx + 1}`,
          provider: row.caller_name || 'Clinic Specialist',
          service: row.purpose || 'Appointment',
          date: row.start_at.slice(0, 10),
          time: formatIsoTime(row.start_at),
          status: normalizeStatus(row.status),
          note: 'Arrive 10 mins early',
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
    service?: string;
    date?: string;
    time?: string;
    phone?: string;
  };
  if (!body.date || !body.time) {
    return NextResponse.json({ error: 'date and time are required' }, { status: 400 });
  }
  const bookingId = `bkg-${randomUUID().slice(0, 12)}`;
  const callerName = body.provider?.trim() || 'Dr. Anil Sharma';
  const purpose = body.service?.trim() || 'Dental Checkup';
  const { startIso, endIso } = toIsoStartEnd(body.date, body.time);
  const nowIso = new Date().toISOString();

  const saved = await withSqliteDb(
    false,
    (db) => {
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
        body.phone?.trim() || callerName,
        callerName,
        purpose,
        startIso,
        endIso,
        null,
        nowIso
      );
      return true;
    },
    false
  );

  const item: BookingItem = {
    id: bookingId,
    provider: callerName,
    service: purpose,
    date: body.date,
    time: formatIsoTime(startIso),
    status: 'Confirmed',
    note: 'Arrive 10 mins early',
  };
  return NextResponse.json({ booking: item, persisted: saved }, { status: 201 });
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

  const updated = await withSqliteDb(
    false,
    (db) => {
      if (body.date && body.time) {
        const { startIso, endIso } = toIsoStartEnd(body.date, body.time);
        db.prepare(
          `UPDATE scheduling_bookings
           SET start_at = ?, end_at = ?, status = 'confirmed'
           WHERE booking_id = ?`
        ).run(startIso, endIso, body.id as string);
      } else if (body.status) {
        db.prepare(`UPDATE scheduling_bookings SET status = ? WHERE booking_id = ?`).run(
          body.status.toLowerCase(),
          body.id as string
        );
      }
      return true;
    },
    false
  );

  return NextResponse.json({ ok: true, persisted: updated });
}

export async function DELETE(req: Request) {
  const body = (await req.json().catch(() => ({}))) as { id?: string };
  if (!body.id) {
    return NextResponse.json({ error: 'id is required' }, { status: 400 });
  }

  const cancelled = await withSqliteDb(
    false,
    (db) => {
      db.prepare(`UPDATE scheduling_bookings SET status = 'cancelled' WHERE booking_id = ?`).run(
        body.id as string
      );
      return true;
    },
    false
  );

  return NextResponse.json({ ok: true, persisted: cancelled });
}
