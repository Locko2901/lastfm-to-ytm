import threading

import pytest

from src.db import SQLiteStore


class MetaStore(SQLiteStore):
    def __init__(self, path, **kwargs):
        super().__init__(path, **kwargs)
        with self._cursor() as cur:
            cur.execute("CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT)")


def test_meta_values_are_upserted(tmp_path):
    store = MetaStore(tmp_path / "nested" / "store.db")
    assert store.get_meta("k") is None
    store.set_meta("k", "1")
    store.set_meta("k", "2")
    assert store.get_meta("k") == "2"


def test_a_failing_block_is_rolled_back(tmp_path):
    store = MetaStore(tmp_path / "store.db")
    with pytest.raises(RuntimeError), store._cursor() as cur:
        SQLiteStore._write_meta(cur, "k", "lost")
        raise RuntimeError("boom")
    assert store.get_meta("k") is None


def test_each_thread_gets_its_own_connection_with_wal_and_rows(tmp_path):
    store = MetaStore(tmp_path / "store.db", foreign_keys=True)
    main = store._get_conn()
    other = []
    thread = threading.Thread(target=lambda: other.append(store._get_conn()))
    thread.start()
    thread.join()
    assert other[0] is not main
    assert main.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    assert main.execute("PRAGMA foreign_keys").fetchone()["foreign_keys"] == 1
    assert MetaStore(tmp_path / "plain.db")._get_conn().execute("PRAGMA foreign_keys").fetchone()[0] == 0


def test_close_drops_the_thread_connection(tmp_path):
    store = MetaStore(tmp_path / "store.db")
    first = store._get_conn()
    store.close()
    store.close()
    assert store._get_conn() is not first


_SCHEMA = """
CREATE TABLE IF NOT EXISTS schema_version (version INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS items (id INTEGER PRIMARY KEY, name TEXT);
"""


class VersionedStore(SQLiteStore):
    def __init__(self, path, version, migrations=None, then=""):
        super().__init__(path)
        self._init_schema(_SCHEMA, version, migrations, then=then)


def _version(store):
    return store._get_conn().execute("SELECT version FROM schema_version").fetchone()[0]


def test_init_schema_stamps_a_new_file_and_runs_no_migration(tmp_path):
    ran = []
    store = VersionedStore(tmp_path / "new.db", 3, {2: lambda _conn: ran.append(2), 3: lambda _conn: ran.append(3)})
    assert _version(store) == 3
    assert ran == []


def test_init_schema_runs_the_migrations_above_the_file_version_in_order(tmp_path):
    VersionedStore(tmp_path / "old.db", 1).close()
    ran = []

    def step(target):
        def migrate(conn):
            ran.append(target)
            conn.execute("UPDATE schema_version SET version = ?", (target,))

        return migrate

    store = VersionedStore(
        tmp_path / "old.db", 4, {4: step(4), 2: step(2), 3: step(3)}, then="CREATE INDEX IF NOT EXISTS idx_items_name ON items(name)"
    )

    assert ran == [2, 3, 4]
    assert _version(store) == 4
    assert store._get_conn().execute("SELECT name FROM sqlite_master WHERE name = 'idx_items_name'").fetchone() is not None
    store.close()
    ran.clear()
    VersionedStore(tmp_path / "old.db", 4, {2: step(2), 3: step(3), 4: step(4)})
    assert ran == []


def test_db_size_bytes_and_vacuum(tmp_path):
    store = VersionedStore(tmp_path / "size.db", 1)
    with store._cursor() as cur:
        cur.executemany("INSERT INTO items (name) VALUES (?)", [("x" * 1000,) for _ in range(200)])
    store._get_conn().execute("PRAGMA wal_checkpoint(TRUNCATE)")
    full = store.db_size_bytes()
    with store._cursor() as cur:
        cur.execute("DELETE FROM items")
    store.vacuum()
    store._get_conn().execute("PRAGMA wal_checkpoint(TRUNCATE)")
    assert 0 < store.db_size_bytes() < full
    store._db_path = tmp_path / "missing.db"
    assert store.db_size_bytes() == 0
