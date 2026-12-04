import { existsSync } from 'node:fs';
import { resolve } from 'node:path';

export function getDbPath(): string {
  if (process.env.DATABASE_PATH) {
    return resolve(process.env.DATABASE_PATH);
  }
  return resolve(process.cwd(), '..', 'agent', 'data', 'socho_bolo_pao.db');
}

export function getKbPath(): string | null {
  const candidates = [
    process.env.KB_PATH ? resolve(process.env.KB_PATH) : null,
    resolve(process.cwd(), 'data', 'kb.json'),
    resolve(process.cwd(), '..', 'agent', 'app', 'infrastructure', 'knowledge', 'data', 'kb.json'),
  ].filter((p): p is string => Boolean(p));

  for (const candidate of candidates) {
    if (existsSync(candidate)) {
      return candidate;
    }
  }
  return null;
}

export async function withSqliteDb<T>(
  readOnly: boolean,
  fn: (db: import('node:sqlite').DatabaseSync) => T,
  fallback: T
): Promise<T> {
  const dbPath = getDbPath();
  if (!existsSync(dbPath)) {
    return fallback;
  }
  try {
    const sqliteMod = await import('node:sqlite');
    const db = new sqliteMod.DatabaseSync(dbPath, { open: true, readOnly });
    db.exec('PRAGMA busy_timeout = 5000');
    try {
      return fn(db);
    } finally {
      db.close();
    }
  } catch {
    return fallback;
  }
}
