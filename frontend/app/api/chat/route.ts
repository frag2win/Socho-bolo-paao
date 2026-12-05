import { NextResponse } from 'next/server';
import { readFileSync, statSync } from 'node:fs';
import { getKbPath, withSqliteDb } from '@/lib/server-db';

export const dynamic = 'force-dynamic';

export interface StoredConversation {
  session_id: string;
  caller_id: string | null;
  started_at: string;
  ended_at: string;
  duration_seconds: number;
  summary: string;
  transcript: string;
  booked_event_ids: string;
  created_at: string;
}

export interface ChatSource {
  kind: 'call' | 'booking' | 'kb';
  label: string;
  excerpt: string;
}

interface RagChunk {
  kind: 'call' | 'booking' | 'kb';
  label: string;
  text: string;
  excerpt: string;
  recencyWeight?: number;
  tokenCounts?: Map<string, number>;
}

interface KbPayload {
  business?: { name?: string; phone?: string; address?: string; description?: string };
  hours?: Array<{ day?: string; open?: string; close?: string; closed?: boolean }>;
  services?: Array<{
    name?: string;
    description?: string;
    duration_minutes?: number;
    price?: number;
    currency?: string;
  }>;
  providers?: Array<{ name?: string; role?: string; bio?: string }>;
  policies?: Array<{ title?: string; content?: string }>;
  faqs?: Array<{ question?: string; answer?: string }>;
}

async function readSqliteData(): Promise<{
  conversations: StoredConversation[];
  bookings: Array<{
    booking_id: string | null;
    caller_name: string;
    purpose: string;
    start_at: string;
    status: string | null;
  }>;
}> {
  return withSqliteDb(
    true,
    (db) => {
      let conversations: StoredConversation[] = [];
      let bookings: Array<{
        booking_id: string | null;
        caller_name: string;
        purpose: string;
        start_at: string;
        status: string | null;
      }> = [];

      try {
        conversations = db
          .prepare(
            `SELECT session_id, caller_id, started_at, ended_at, duration_seconds,
                    summary, transcript, booked_event_ids, created_at
             FROM voice_conversations
             ORDER BY created_at DESC
             LIMIT 25`
          )
          .all() as unknown as StoredConversation[];
      } catch {
        conversations = [];
      }

      try {
        bookings = db
          .prepare(
            `SELECT booking_id, caller_name, purpose, start_at, status
             FROM scheduling_bookings
             ORDER BY start_at ASC
             LIMIT 25`
          )
          .all() as unknown as typeof bookings;
      } catch {
        bookings = [];
      }

      return { conversations, bookings };
    },
    { conversations: [], bookings: [] }
  );
}

let cachedKbPath: string | null = null;
let cachedKbMtimeMs = -1;
let cachedKbChunks: RagChunk[] = [];

function loadKbChunks(): RagChunk[] {
  const kbPath = getKbPath();
  if (!kbPath) return [];

  try {
    const mtimeMs = statSync(kbPath).mtimeMs;
    if (cachedKbPath === kbPath && cachedKbMtimeMs === mtimeMs) {
      return cachedKbChunks;
    }
    const raw = JSON.parse(readFileSync(kbPath, 'utf-8')) as KbPayload;
    const chunks: RagChunk[] = [];

    if (raw.business) {
      const text = `${raw.business.name || ''} — ${raw.business.description || ''} Address and location: ${raw.business.address || ''}. Phone: ${raw.business.phone || ''}.`;
      chunks.push({ kind: 'kb', label: 'Clinic Info', text, excerpt: text });
    }

    if (Array.isArray(raw.hours)) {
      const hoursLine = raw.hours
        .map((h) => (h.closed ? `${h.day}: closed` : `${h.day}: ${h.open}–${h.close}`))
        .join(', ');
      const text = `Clinic opening hours and timings: ${hoursLine}`;
      chunks.push({ kind: 'kb', label: 'Clinic Hours', text, excerpt: hoursLine });
    }

    if (Array.isArray(raw.services)) {
      for (const svc of raw.services) {
        const text = `Service ${svc.name}: ${svc.description || ''}. Duration ${svc.duration_minutes ?? 30} minutes. Price ${svc.price ?? ''} ${svc.currency ?? 'INR'}.`;
        chunks.push({
          kind: 'kb',
          label: `Service · ${svc.name || 'General'}`,
          text,
          excerpt: text,
        });
      }
    }

    if (Array.isArray(raw.providers)) {
      for (const p of raw.providers) {
        const text = `Provider ${p.name} (${p.role || ''}): ${p.bio || ''}`;
        chunks.push({
          kind: 'kb',
          label: `Doctor · ${p.name || 'Staff'}`,
          text,
          excerpt: text,
        });
      }
    }

    if (Array.isArray(raw.policies)) {
      for (const pol of raw.policies) {
        const text = `Policy ${pol.title || ''}: ${pol.content || ''}`;
        chunks.push({
          kind: 'kb',
          label: `Policy · ${pol.title || 'Clinic'}`,
          text,
          excerpt: pol.content || text,
        });
      }
    }

    if (Array.isArray(raw.faqs)) {
      for (const faq of raw.faqs) {
        const text = `FAQ: ${faq.question || ''} ${faq.answer || ''}`.trim();
        chunks.push({
          kind: 'kb',
          label: `FAQ · ${faq.question || 'Clinic'}`,
          text,
          excerpt: faq.answer || text,
        });
      }
    }

    cachedKbPath = kbPath;
    cachedKbMtimeMs = statSync(kbPath).mtimeMs;
    cachedKbChunks = chunks.map((c) => {
      const tokenCounts = new Map<string, number>();
      for (const tok of tokenize(`${c.label} ${c.text}`)) {
        tokenCounts.set(tok, (tokenCounts.get(tok) ?? 0) + 1);
      }
      return { ...c, tokenCounts };
    });
    return cachedKbChunks;
  } catch {
    return [];
  }
}

const STOPWORDS = new Set([
  'a',
  'an',
  'and',
  'are',
  'at',
  'be',
  'can',
  'could',
  'did',
  'do',
  'does',
  'for',
  'from',
  'had',
  'has',
  'have',
  'i',
  'in',
  'is',
  'it',
  'me',
  'my',
  'of',
  'on',
  'or',
  'our',
  'should',
  'tell',
  'that',
  'the',
  'their',
  'there',
  'this',
  'to',
  'was',
  'we',
  'were',
  'what',
  'when',
  'where',
  'which',
  'who',
  'with',
  'would',
  'you',
  'your',
]);

function tokenize(text: string): string[] {
  const raw = text.toLowerCase().match(/[a-z0-9]+/g) ?? [];
  const out: string[] = [];
  for (const tok of raw) {
    if (STOPWORDS.has(tok) || tok.length <= 1) continue;
    const norm =
      tok.length > 4 && tok.endsWith('s') && !tok.endsWith('ss') ? tok.slice(0, -1) : tok;
    out.push(norm);
  }
  return out;
}

function formatCallLabel(startedAt: string): string {
  if (!startedAt) return 'Voice Call · Recent';
  const datePart = startedAt.slice(0, 10);
  const d = new Date(startedAt);
  if (Number.isNaN(d.getTime())) return `Voice Call · ${datePart}`;
  const timePart = d.toLocaleTimeString('en-US', {
    hour: 'numeric',
    minute: '2-digit',
    hour12: true,
    timeZone: process.env.TIMEZONE || 'Asia/Kolkata',
  });
  return `Voice Call · ${datePart} · ${timePart}`;
}

function rankChunks(
  query: string,
  chunks: RagChunk[],
  topK = 3
): Array<RagChunk & { score: number }> {
  const qTokens = tokenize(query);
  if (!qTokens.length || !chunks.length) return [];
  const wantsRecent = /\b(last|latest|recent|previous|earlier|current|this)\b/i.test(query);

  const docCounters = chunks.map((c) => {
    if (c.tokenCounts) return c.tokenCounts;
    const map = new Map<string, number>();
    for (const tok of tokenize(`${c.label} ${c.text}`)) {
      map.set(tok, (map.get(tok) ?? 0) + 1);
    }
    return map;
  });

  const df = new Map<string, number>();
  for (const cnt of docCounters) {
    for (const tok of cnt.keys()) {
      df.set(tok, (df.get(tok) ?? 0) + 1);
    }
  }

  const n = chunks.length;
  const idf = (tok: string) => Math.log((1 + n) / (1 + (df.get(tok) ?? 0))) + 1;

  const qCounts = new Map<string, number>();
  for (const tok of qTokens) qCounts.set(tok, (qCounts.get(tok) ?? 0) + 1);

  const qVec = new Map<string, number>();
  let qNormSq = 0;
  for (const [tok, c] of qCounts.entries()) {
    const w = (1 + Math.log(c)) * idf(tok);
    qVec.set(tok, w);
    qNormSq += w * w;
  }
  const qNorm = Math.sqrt(qNormSq);
  if (qNorm === 0) return [];

  const scored: Array<RagChunk & { score: number }> = [];
  chunks.forEach((chunk, idx) => {
    const cnt = docCounters[idx];
    let dot = 0;
    let dNormSq = 0;
    for (const [tok, c] of cnt.entries()) {
      const w = (1 + Math.log(c)) * idf(tok);
      dNormSq += w * w;
      const qw = qVec.get(tok);
      if (qw) dot += qw * w;
    }
    const dNorm = Math.sqrt(dNormSq);
    if (dNorm === 0) return;
    const baseScore = dot / (qNorm * dNorm);
    const recencyBoost = (chunk.recencyWeight ?? 0) * (wantsRecent ? 0.35 : 0.05);
    const score = baseScore + recencyBoost;
    if (baseScore > 0.08 || (wantsRecent && (chunk.recencyWeight ?? 0) > 0)) {
      scored.push({ ...chunk, score });
    }
  });

  scored.sort((a, b) => b.score - a.score);
  return scored.slice(0, topK);
}

export async function GET() {
  const { conversations } = await readSqliteData();
  return NextResponse.json({
    conversations: conversations.map((c) => ({
      session_id: c.session_id,
      started_at: c.started_at,
      duration_seconds: c.duration_seconds,
      summary: c.summary,
      transcript: c.transcript,
    })),
  });
}

export async function POST(req: Request) {
  try {
    const body = (await req.json()) as {
      query?: string;
      liveTranscript?: Array<{ role: string; text: string }>;
    };
    const query = (body.query || '').trim();
    if (!query) {
      return NextResponse.json({ error: 'Query is required.' }, { status: 400 });
    }

    const { conversations, bookings } = await readSqliteData();
    const chunks: RagChunk[] = [];

    if (Array.isArray(body.liveTranscript) && body.liveTranscript.length > 0) {
      const grouped: Array<{ role: string; text: string }> = [];
      for (const m of body.liveTranscript) {
        const text = (m.text || '').trim();
        if (!text) continue;
        const role = (m.role || 'Speaker').trim();
        const last = grouped[grouped.length - 1];
        if (last && last.role === role) {
          last.text = `${last.text} ${text}`;
        } else {
          grouped.push({ role, text });
        }
      }

      if (grouped.length > 0) {
        const hasCallerTurn = grouped.some((m) => m.role.toLowerCase() === 'caller');
        const liveLines = grouped.map((m) => `${m.role}: ${m.text}`);
        const liveText = liveLines.join('\n');
        const excerpt = liveLines.slice(-8).join('\n').slice(0, 900);
        chunks.push({
          kind: 'call',
          label: 'Current Voice Call',
          text: `${hasCallerTurn ? 'current last latest recent discuss ' : 'current '}live voice call transcript\n${liveText}`,
          excerpt,
          recencyWeight: hasCallerTurn ? 1.35 : 0.05,
        });
      }
    }

    let realCallRank = 0;
    for (const c of conversations) {
      const hasCallerTurn = /\bCaller:/i.test(c.transcript || '');
      const hasRefusalSummary = /^please provide/i.test((c.summary || '').trim());
      const cleanExcerpt =
        !hasRefusalSummary && c.summary?.trim()
          ? c.summary.trim()
          : (c.transcript || '').trim().slice(0, 320);

      const recencyWeight = hasCallerTurn ? Math.max(0, 1 - realCallRank * 0.15) : 0.05;
      if (hasCallerTurn) realCallRank += 1;

      chunks.push({
        kind: 'call',
        label: formatCallLabel(c.started_at),
        text: `voice call summary transcript ${hasRefusalSummary ? '' : c.summary}\n${c.transcript}`,
        excerpt: cleanExcerpt,
        recencyWeight,
      });
    }

    for (const b of bookings) {
      const text = `Upcoming scheduled appointment booking ${b.booking_id || ''} for ${b.caller_name}: ${b.purpose} on ${b.start_at} (${b.status || 'confirmed'}).`;
      chunks.push({
        kind: 'booking',
        label: `Booking · ${b.booking_id || b.purpose}`,
        text,
        excerpt: text,
      });
    }

    chunks.push(...loadKbChunks());

    const wantsSingleRecentCall =
      /\b(last|latest|current|this|recent)\b/i.test(query) &&
      /\b(call|voice|discuss|talk|transcript)\b/i.test(query);
    const ranked = rankChunks(query, chunks, 3);
    const matches = wantsSingleRecentCall && ranked[0]?.kind === 'call' ? [ranked[0]] : ranked;

    if (matches.length === 0) {
      return NextResponse.json({
        answer:
          "I couldn't find matching details in your past voice calls, bookings, or clinic records. Try asking about a recent call, your appointments, or clinic hours and services.",
        sources: [] satisfies ChatSource[],
      });
    }

    const answer = matches.map((m) => m.excerpt.trim()).join('\n\n');
    const sources: ChatSource[] = matches.map((m) => ({
      kind: m.kind,
      label: m.label,
      excerpt: m.excerpt,
    }));

    return NextResponse.json({ answer, sources });
  } catch {
    return NextResponse.json({ error: 'Unable to process chat request.' }, { status: 500 });
  }
}
