"""Shared SQLite plumbing for the project's stores: one connection per thread, WAL, ``Row`` access, commit or rollback per block."""

from __future__ import annotations

import logging
import sqlite3
import threading
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path

log = logging.getLogger(__name__)

CONNECT_TIMEOUT_SECONDS = 10

Migration = Callable[[sqlite3.Connection], None]


class SQLiteStore:
    """A SQLite database file opened once per thread, with ``sqlite3.Row`` rows and WAL journaling.

    Subclasses create their schema with ``_init_schema``. ``get_meta`` and
    ``set_meta`` need a ``meta (key, value)`` table in it.
    """

    _NAME = "SQLite DB"

    def __init__(self, db_path: str | Path, *, foreign_keys: bool = False):
        self._db_path = Path(db_path)
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._foreign_keys = foreign_keys
        self._local = threading.local()

    def _get_conn(self) -> sqlite3.Connection:
        conn = getattr(self._local, "conn", None)
        if conn is None:
            conn = sqlite3.connect(str(self._db_path), timeout=CONNECT_TIMEOUT_SECONDS)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode=WAL")
            if self._foreign_keys:
                conn.execute("PRAGMA foreign_keys=ON")
            self._local.conn = conn
        return conn

    @contextmanager
    def _cursor(self) -> Iterator[sqlite3.Cursor]:
        """A cursor whose block commits when it ends and rolls back on an exception."""
        conn = self._get_conn()
        cur = conn.cursor()
        try:
            yield cur
            conn.commit()
        except Exception:
            conn.rollback()
            raise

    def _init_schema(self, sql: str, version: int, migrations: Mapping[int, Migration] | None = None, *, then: str = "") -> None:
        """Create the schema, or bring an older file up to ``version``.

        ``sql`` creates every table with IF NOT EXISTS, ``schema_version``
        among them; a new file is stamped with ``version``. ``migrations``
        maps a version to the step that migrates an older file to it (each
        step sets ``schema_version`` itself). ``then`` is a statement that
        needs the migrated schema, such as an index on a column a migration
        adds.
        """
        conn = self._get_conn()
        cur = conn.cursor()
        cur.executescript(sql)
        cur.execute("SELECT version FROM schema_version LIMIT 1")
        row = cur.fetchone()
        if row is None:
            cur.execute("INSERT INTO schema_version (version) VALUES (?)", (version,))
        else:
            for target, migrate in sorted((migrations or {}).items()):
                if row[0] < target:
                    migrate(conn)
        if then:
            cur.execute(then)
        conn.commit()
        log.debug("%s initialized at %s (schema v%d)", self._NAME, self._db_path, version)

    def db_size_bytes(self) -> int:
        """The size of the database file in bytes (0 when it can't be read)."""
        try:
            return self._db_path.stat().st_size
        except OSError:
            return 0

    def vacuum(self) -> None:
        """Reclaim free space in the database file."""
        self._get_conn().execute("VACUUM")

    def close(self) -> None:
        """Close the thread-local database connection."""
        conn = getattr(self._local, "conn", None)
        if conn is not None:
            conn.close()
            self._local.conn = None

    def get_meta(self, key: str) -> str | None:
        """Return a meta value, or None if unset."""
        with self._cursor() as cur:
            cur.execute("SELECT value FROM meta WHERE key = ?", (key,))
            row = cur.fetchone()
            return row["value"] if row else None

    def set_meta(self, key: str, value: str) -> None:
        """Upsert a meta key/value."""
        with self._cursor() as cur:
            self._write_meta(cur, key, value)

    @staticmethod
    def _write_meta(cur: sqlite3.Cursor, key: str, value: str) -> None:
        """Upsert a meta key/value within the transaction of ``cur``."""
        cur.execute("INSERT INTO meta (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value", (key, value))
