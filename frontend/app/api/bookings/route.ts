import { NextResponse } from 'next/server';
import { existsSync } from 'node:fs';
import { resolve } from 'node:path';
import type { BookingItem, BookingStatus } from '@/lib/bookings';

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
  if (Number.isNaN(d.getTime())) return '10:00 AM';
  return d.toLocaleTimeString('en-US', {
    hour: 'numeric',
    minute: '2-digit',
    hour12: true,
  });
}

function normalizeStatus(raw: string | null): BookingStatus {
  if (raw === 'cancelled') return 'Cancelled';
  if (raw === 'rescheduled') return 'Rescheduled';
  return 'Confirmed';
}

export async function GET() {
  const defaultPath = resolve(process.cwd(), '..', 'agent', 'data', 'socho_bolo_pao.db');
  const dbPath = process.env.DATABASE_PATH ? resolve(process.env.DATABASE_PATH) : defaultPath;

  if (!existsSync(dbPath)) {
    return NextResponse.json({ bookings: [] satisfies BookingItem[] });
  }

  try {
    const sqliteMod = await import('node:sqlite');
    const db = new sqliteMod.DatabaseSync(dbPath, { open: true, readOnly: true });
    try {
      const rows = db
        .prepare(
          `SELECT booking_id, caller_name, purpose, start_at, status
           FROM scheduling_bookings
           ORDER BY start_at ASC`
        )
        .all() as unknown as SqliteBookingRow[];

      const bookings: BookingItem[] = rows.map((row, idx) => ({
        id: row.booking_id || `APT-${idx + 1}`,
        provider: row.caller_name || 'Clinic Specialist',
        service: row.purpose || 'Appointment',
        date: row.start_at.slice(0, 10),
        time: formatIsoTime(row.start_at),
        status: normalizeStatus(row.status),
        note: 'Arrive 10 mins early',
      }));

      return NextResponse.json({ bookings });
    } finally {
      db.close();
    }
  } catch {
    return NextResponse.json({ bookings: [] satisfies BookingItem[] });
  }
}
