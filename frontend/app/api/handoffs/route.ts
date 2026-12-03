import { NextResponse } from 'next/server';
import { existsSync } from 'node:fs';
import { resolve } from 'node:path';

export const dynamic = 'force-dynamic';

export interface HandoffItem {
  id: string;
  reason: string;
  summary: string;
  priority: 'low' | 'normal' | 'high' | 'urgent';
  callbackContact: string | null;
  status: string;
  createdAt: string;
}

interface SqliteHandoffRow {
  id: number;
  reason: string;
  summary: string;
  priority: 'low' | 'normal' | 'high' | 'urgent';
  callback_contact: string | null;
  status: string;
  created_at: string;
}

export async function GET() {
  const defaultPath = resolve(process.cwd(), '..', 'agent', 'data', 'socho_bolo_pao.db');
  const dbPath = process.env.DATABASE_PATH ? resolve(process.env.DATABASE_PATH) : defaultPath;
  const humanAgentOnline = process.env.HUMAN_AGENT_ONLINE === 'true';

  if (!existsSync(dbPath)) {
    return NextResponse.json({
      handoffs: [] satisfies HandoffItem[],
      humanAgentOnline,
      fallbackMessage: humanAgentOnline
        ? null
        : 'All human agents are currently offline. Callback tickets are queued for follow-up.',
    });
  }

  try {
    const sqliteMod = await import('node:sqlite');
    const db = new sqliteMod.DatabaseSync(dbPath, { open: true, readOnly: true });
    try {
      const rows = db
        .prepare(
          `SELECT id, reason, summary, priority, callback_contact, status, created_at
           FROM handoff_requests
           ORDER BY id DESC
           LIMIT 50`
        )
        .all() as unknown as SqliteHandoffRow[];

      const handoffs: HandoffItem[] = rows.map((row) => ({
        id: `handoff-${row.id}`,
        reason: row.reason,
        summary: row.summary,
        priority: row.priority,
        callbackContact: row.callback_contact,
        status: row.status,
        createdAt: row.created_at,
      }));

      return NextResponse.json({
        handoffs,
        humanAgentOnline,
        fallbackMessage: humanAgentOnline
          ? null
          : 'All human agents are currently offline. Callback tickets are queued for follow-up.',
      });
    } finally {
      db.close();
    }
  } catch {
    return NextResponse.json({
      handoffs: [] satisfies HandoffItem[],
      humanAgentOnline,
      fallbackMessage:
        'All human agents are currently offline. Callback tickets are queued for follow-up.',
    });
  }
}
