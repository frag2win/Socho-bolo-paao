"""SQLite connection and transaction manager for single-instance deployment."""

from __future__ import annotations

import sqlite3
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from app.core.logging import get_logger

logger = get_logger(__name__)


@dataclass(frozen=True)
class Migration:
    """Explicit, versioned SQL migration."""

    version: str
    description: str
    sql: str


class SQLiteDatabase:
    """Manages SQLite connections, WAL mode, busy timeout, and transactions."""

    def __init__(self, db_path: str | Path, *, busy_timeout_ms: int = 5000) -> None:
        self._db_path = str(db_path)
        self._busy_timeout_ms = busy_timeout_ms
        self._memory_conn: sqlite3.Connection | None = None
        self._local = threading.local()
        self._conns: dict[int, sqlite3.Connection] = {}
        self._conns_lock = threading.Lock()
        self._wal_initialized = False

    @property
    def db_path(self) -> str:
        return self._db_path

    def _open_connection(self) -> sqlite3.Connection:
        if self._db_path != ":memory:":
            Path(self._db_path).parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(
            self._db_path,
            timeout=self._busy_timeout_ms / 1000.0,
            isolation_level=None,
            check_same_thread=False,
        )
        conn.row_factory = sqlite3.Row
        conn.execute(f"PRAGMA busy_timeout = {int(self._busy_timeout_ms)}")
        conn.execute("PRAGMA foreign_keys = ON")
        if self._db_path != ":memory:" and not self._wal_initialized:
            conn.execute("PRAGMA journal_mode = WAL")
            self._wal_initialized = True
        return conn

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        """Yield a cached thread-local SQLite connection."""
        if self._db_path == ":memory:":
            if self._memory_conn is None:
                self._memory_conn = self._open_connection()
            yield self._memory_conn
            return

        conn: sqlite3.Connection | None = getattr(self._local, "conn", None)
        if conn is None:
            conn = self._open_connection()
            self._local.conn = conn
            tid = threading.get_ident()
            with self._conns_lock:
                self._conns[tid] = conn
                if len(self._conns) > 16:
                    live_tids = {t.ident for t in threading.enumerate() if t.ident is not None}
                    for dead_tid in [k for k in self._conns if k not in live_tids]:
                        dead_conn = self._conns.pop(dead_tid)
                        try:
                            dead_conn.close()
                        except Exception:
                            pass
        yield conn

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """Execute work inside an explicit IMMEDIATE transaction."""
        with self.connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                yield conn
            except Exception:
                conn.execute("ROLLBACK")
                raise
            else:
                conn.execute("COMMIT")

    def apply_migrations(self, migrations: list[Migration]) -> list[str]:
        """Apply any pending migrations in order and return applied versions."""
        applied_now: list[str] = []
        with self.transaction() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    version TEXT PRIMARY KEY,
                    description TEXT NOT NULL,
                    applied_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
                )
                """
            )
            existing = {
                row["version"]
                for row in conn.execute("SELECT version FROM schema_migrations").fetchall()
            }
            for migration in migrations:
                if migration.version in existing:
                    continue
                for statement in migration.sql.split(";"):
                    stmt = statement.strip()
                    if stmt:
                        conn.execute(stmt)
                conn.execute(
                    "INSERT INTO schema_migrations (version, description) VALUES (?, ?)",
                    (migration.version, migration.description),
                )
                applied_now.append(migration.version)
                logger.info(
                    "applied database migration",
                    extra={"extra_fields": {"version": migration.version}},
                )
        return applied_now

    def close(self) -> None:
        """Close persistent in-memory and thread-local connections if open."""
        if self._memory_conn is not None:
            self._memory_conn.close()
            self._memory_conn = None
        with self._conns_lock:
            for conn in self._conns.values():
                try:
                    conn.close()
                except Exception:
                    pass
            self._conns.clear()
        self._local = threading.local()


def build_sqlite_database(
    db_path: str | Path,
    *,
    busy_timeout_ms: int = 5000,
    on_init: Callable[[SQLiteDatabase], None] | None = None,
) -> SQLiteDatabase:
    """Factory that creates and optionally initializes a SQLiteDatabase."""
    db = SQLiteDatabase(db_path, busy_timeout_ms=busy_timeout_ms)
    if on_init is not None:
        on_init(db)
    return db
