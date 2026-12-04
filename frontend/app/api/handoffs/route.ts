import { NextResponse } from 'next/server';
import { withSqliteDb } from '@/lib/server-db';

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
  const humanAgentOnline = process.env.HUMAN_AGENT_ONLINE === 'true';

  const handoffs = await withSqliteDb(
    true,
    (db) => {
      const rows = db
        .prepare(
          `SELECT id, reason, summary, priority, callback_contact, status, created_at
           FROM handoff_requests
           ORDER BY id DESC
           LIMIT 50`
        )
        .all() as unknown as SqliteHandoffRow[];

      return rows.map(
        (row): HandoffItem => ({
          id: `handoff-${row.id}`,
          reason: row.reason,
          summary: row.summary,
          priority: row.priority,
          callbackContact: row.callback_contact,
          status: row.status,
          createdAt: row.created_at,
        })
      );
    },
    [] as HandoffItem[]
  );

  return NextResponse.json({
    handoffs,
    humanAgentOnline,
    fallbackMessage: humanAgentOnline
      ? null
      : 'All human agents are currently offline. Callback tickets are queued for follow-up.',
  });
}
