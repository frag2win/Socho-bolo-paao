import { NextResponse } from 'next/server';
import { loadKbConfig } from '@/lib/kb';

export const dynamic = 'force-dynamic';

export async function GET() {
  return NextResponse.json(loadKbConfig());
}
