"""SQLite state of the history scrobbler: snapshot, polls, and every detected play.

The ``plays`` table is both the decision log shown on the dashboard and the
ledger of the scrobbler's own scrobbles: a play moves from ``pending`` to a
final status once, and only ``pending`` plays are ever sent.
"""

from __future__ import annotations

import fcntl
import json
import logging
import sqlite3
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..db import SQLiteStore
from .detect import Pending, SnapshotEntry
from .lag import SourceLag

log = logging.getLogger(__name__)

_SCHEMA_VERSION = 6
_NO_AGE_LIMIT = -(2**62)

_COLUMNS_ADDED_IN_V2 = {
    "position": "INTEGER NOT NULL DEFAULT 0",
    "window_count": "INTEGER NOT NULL DEFAULT 1",
    "shared": "TEXT NOT NULL DEFAULT '[]'",
    "next_window_start": "REAL",
    "next_window_end": "REAL",
    "next_window_count": "INTEGER NOT NULL DEFAULT 1",
    "listen_lo": "REAL",
    "listen_hi": "REAL",
    "listen_threshold": "REAL",
    "certainty": "TEXT NOT NULL DEFAULT ''",
    "dry_run_choice": "TEXT NOT NULL DEFAULT ''",
    "dry_run_choice_at": "REAL",
    "basis": "TEXT NOT NULL DEFAULT ''",
}

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS schema_version (
    version INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT
);

CREATE TABLE IF NOT EXISTS polls (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at      REAL    NOT NULL,
    finished_at     REAL,
    status          TEXT    NOT NULL DEFAULT 'running',
    dry_run         INTEGER NOT NULL DEFAULT 1,
    history_rows    INTEGER NOT NULL DEFAULT 0,
    history_repeats INTEGER NOT NULL DEFAULT 0,
    new_plays       INTEGER NOT NULL DEFAULT 0,
    scrobbled       INTEGER NOT NULL DEFAULT 0,
    would_scrobble  INTEGER NOT NULL DEFAULT 0,
    skipped         INTEGER NOT NULL DEFAULT 0,
    pending         INTEGER NOT NULL DEFAULT 0,
    failed          INTEGER NOT NULL DEFAULT 0,
    error           TEXT    NOT NULL DEFAULT '',
    error_message   TEXT    NOT NULL DEFAULT '',
    error_values    TEXT    NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS plays (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    poll_id       INTEGER,
    video_id      TEXT    NOT NULL,
    artist        TEXT    NOT NULL,
    title         TEXT    NOT NULL,
    artists       TEXT    NOT NULL DEFAULT '[]',
    album         TEXT    NOT NULL DEFAULT '',
    duration      INTEGER,
    played        TEXT    NOT NULL DEFAULT '',
    replay        INTEGER NOT NULL DEFAULT 0,
    detected_at   REAL    NOT NULL,
    window_start  REAL    NOT NULL,
    timestamp     INTEGER NOT NULL,
    earliest      INTEGER NOT NULL,
    latest        INTEGER NOT NULL,
    status        TEXT    NOT NULL,
    reason        TEXT    NOT NULL DEFAULT '',
    detail        TEXT    NOT NULL DEFAULT '{}',
    dry_run       INTEGER NOT NULL DEFAULT 1,
    attempts      INTEGER NOT NULL DEFAULT 0,
    decided_at    REAL,
    source_artist TEXT    NOT NULL DEFAULT '',
    source_title  TEXT    NOT NULL DEFAULT '',
    position          INTEGER NOT NULL DEFAULT 0,
    window_count      INTEGER NOT NULL DEFAULT 1,
    shared            TEXT    NOT NULL DEFAULT '[]',
    next_window_start REAL,
    next_window_end   REAL,
    next_window_count INTEGER NOT NULL DEFAULT 1,
    listen_lo         REAL,
    listen_hi         REAL,
    listen_threshold  REAL,
    certainty         TEXT    NOT NULL DEFAULT '',
    dry_run_choice    TEXT    NOT NULL DEFAULT '',
    dry_run_choice_at REAL,
    basis             TEXT    NOT NULL DEFAULT '',
    revived_at        REAL,
    held_at           REAL
);

CREATE TABLE IF NOT EXISTS now_playing_seen (
    seen_at REAL PRIMARY KEY,
    playing INTEGER NOT NULL DEFAULT 1,
    other   INTEGER NOT NULL DEFAULT 0
);

CREATE INDEX IF NOT EXISTS idx_plays_status   ON plays(status);
CREATE INDEX IF NOT EXISTS idx_plays_detected ON plays(detected_at);
CREATE INDEX IF NOT EXISTS idx_plays_ts       ON plays(timestamp);
"""

PENDING = "pending"
SENDING = "sending"
SCROBBLED = "scrobbled"
WOULD_SCROBBLE = "would_scrobble"
SKIPPED = "skipped"
FAILED = "failed"
OPEN_STATUSES = (PENDING, SENDING)

CHOICE_SEND = "send"
CHOICE_KEEP = "keep"
CHOICE_TOO_OLD = "too_old"
ALL_STATUSES = (PENDING, SENDING, SCROBBLED, WOULD_SCROBBLE, SKIPPED, FAILED)

_META_SNAPSHOT = "snapshot"
_META_LAST_POLL = "last_poll_at"
_META_LAST_CHANGE = "last_change_at"
_META_PENDING = "pending"
_META_HISTORY_ERRORS = "history_errors"
_META_SOURCE_LAG = "source_lag"
_META_OTHERS_SEEN = "others_seen_at"

PLAYS_RETENTION_SECONDS = 90 * 24 * 3600
POLLS_RETENTION_SECONDS = 30 * 24 * 3600


@dataclass(frozen=True, slots=True)
class NewPlay:
    """A detected play about to be recorded."""

    video_id: str
    artist: str
    title: str
    artists: tuple[str, ...]
    album: str
    duration: int | None
    played: str
    replay: bool
    timestamp: int
    earliest: int
    latest: int
    status: str
    reason: str = ""
    position: int = 0
    count: int = 1
    shared: tuple[int, ...] = ()


@dataclass(frozen=True, slots=True)
class PlayRow:
    """A recorded play."""

    id: int
    video_id: str
    artist: str
    title: str
    artists: tuple[str, ...]
    album: str
    duration: int | None
    detected_at: float
    window_start: float
    timestamp: int
    earliest: int
    latest: int
    status: str
    reason: str
    attempts: int
    source_artist: str
    source_title: str
    position: int = 0
    window_count: int = 1
    shared: tuple[int, ...] = ()
    next_window_start: float | None = None
    next_window_end: float | None = None
    next_window_count: int = 1
    decided_at: float | None = None
    held_at: float | None = None

    @property
    def gap(self) -> float:
        """Time between the two polls that found this play."""
        return max(0.0, self.detected_at - self.window_start)


def _json(raw: str | None, default: Any) -> Any:
    """``raw`` parsed as JSON, or ``default`` when it is empty or not JSON."""
    try:
        return json.loads(raw) if raw else default
    except (TypeError, ValueError):
        return default


def _as_number(value: Any) -> float | None:
    """``value`` as a float when it is a number, else None."""
    return float(value) if isinstance(value, int | float) and not isinstance(value, bool) else None


def _number(raw: str | None) -> float | None:
    """A stored number, or None when it is missing or not a number."""
    return _as_number(_json(raw, None))


def _tuple_of(raw: str | None, kind: type) -> tuple[Any, ...]:
    """A stored JSON list as a tuple of ``kind``, or empty when it is unreadable."""
    try:
        return tuple(kind(v) for v in _json(raw, []))
    except (TypeError, ValueError):
        return ()


def _snapshot_rows(snapshot: Sequence[SnapshotEntry]) -> list[list[str]]:
    """A snapshot as it is stored: ``[video_id, played]`` pairs."""
    return [[e.video_id, e.played] for e in snapshot]


def _snapshot_entries(rows: Any) -> list[SnapshotEntry]:
    """Stored ``[video_id, played]`` pairs as snapshot entries (raises TypeError, ValueError or IndexError when they are not pairs)."""
    return [SnapshotEntry(str(e[0]), str(e[1])) for e in rows]


def _column_names(cur: sqlite3.Cursor, table: str) -> set[str]:
    """The names of ``table``'s columns."""
    cur.execute(f"PRAGMA table_info({table})")
    return {row[1] for row in cur.fetchall()}


def _add_missing_columns(cur: sqlite3.Cursor, table: str, columns: dict[str, str]) -> None:
    """Add each of ``columns`` (name: definition) that ``table`` does not have yet."""
    present = _column_names(cur, table)
    for name, definition in columns.items():
        if name not in present:
            cur.execute(f"ALTER TABLE {table} ADD COLUMN {name} {definition}")


def _row_to_play(row: sqlite3.Row) -> PlayRow:
    artists = _tuple_of(row["artists"], str)
    return PlayRow(
        id=row["id"],
        video_id=row["video_id"],
        artist=row["artist"],
        title=row["title"],
        artists=artists or (row["artist"],),
        album=row["album"],
        duration=row["duration"],
        detected_at=row["detected_at"],
        window_start=row["window_start"],
        timestamp=row["timestamp"],
        earliest=row["earliest"],
        latest=row["latest"],
        status=row["status"],
        reason=row["reason"],
        attempts=row["attempts"],
        source_artist=row["source_artist"],
        source_title=row["source_title"],
        position=row["position"],
        window_count=row["window_count"],
        shared=_tuple_of(row["shared"], int),
        next_window_start=row["next_window_start"],
        next_window_end=row["next_window_end"],
        next_window_count=row["next_window_count"],
        decided_at=row["decided_at"],
        held_at=row["held_at"],
    )


def _poll_dict(row: sqlite3.Row) -> dict[str, Any]:
    out = dict(row)
    out["error_values"] = _json(out.get("error_values"), {})
    return out


def _play_dict(row: sqlite3.Row) -> dict[str, Any]:
    out = dict(row)
    out["detail"] = _json(out.get("detail"), {})
    out["artists"] = _json(out.get("artists"), [])
    out["dry_run"] = bool(out.get("dry_run"))
    out["replay"] = bool(out.get("replay"))
    return out


class ScrobblerStore(SQLiteStore):
    """Thread-safe SQLite store for the history scrobbler."""

    _NAME = "Scrobbler DB"

    def __init__(self, db_path: str | Path):
        super().__init__(db_path)
        self._init_schema(
            _SCHEMA_SQL,
            _SCHEMA_VERSION,
            {2: self._migrate_v1_to_v2, 3: self._migrate_v2_to_v3, 4: self._migrate_v3_to_v4, 5: self._migrate_v4_to_v5, 6: self._migrate_v5_to_v6},
            then="CREATE INDEX IF NOT EXISTS idx_plays_open ON plays(next_window_end)",
        )

    @property
    def path(self) -> Path:
        """Location of the database file."""
        return self._db_path

    def _migrate_v1_to_v2(self, conn: sqlite3.Connection) -> None:
        """Migrate schema v1 to v2: the poll evidence, listening bounds, certainty, dry-run choice and basis of each play."""
        cur = conn.cursor()
        _add_missing_columns(cur, "plays", _COLUMNS_ADDED_IN_V2)
        cur.execute("UPDATE schema_version SET version = 2")
        log.info("Migrated scrobbler DB schema v1 to v2 (play evidence and decisions)")

    def load_snapshot(self) -> tuple[list[SnapshotEntry] | None, float | None]:
        """Return the last saved snapshot and when it was taken, or ``(None, None)``."""
        raw = self.get_meta(_META_SNAPSHOT)
        last = self.get_meta(_META_LAST_POLL)
        if raw is None:
            return None, None
        try:
            entries = _snapshot_entries(_json(raw, None))
        except (TypeError, ValueError, IndexError):
            log.warning("Scrobbler snapshot is unreadable; starting from a new baseline")
            return None, None
        try:
            taken = float(last) if last is not None else None
        except ValueError:
            taken = None
        return entries, taken

    def _write_snapshot(self, cur: sqlite3.Cursor, snapshot: Sequence[SnapshotEntry] | None, taken_at: float | None) -> None:
        """Write the confirmed snapshot and when it was observed, each when given."""
        if snapshot is not None:
            self._write_meta(cur, _META_SNAPSHOT, json.dumps(_snapshot_rows(snapshot)))
        if taken_at is not None:
            self._write_meta(cur, _META_LAST_POLL, repr(taken_at))

    def _write_pending(self, cur: sqlite3.Cursor, pending: Pending | None) -> None:
        payload = (
            "null"
            if pending is None
            else json.dumps(
                {
                    "snapshot": _snapshot_rows(pending.snapshot),
                    "new_ids": list(pending.new_ids),
                    "seen_at": pending.seen_at,
                    "kind": pending.kind,
                }
            )
        )
        self._write_meta(cur, _META_PENDING, payload)

    def load_pending(self) -> Pending | None:
        """The change seen once and waiting for the next poll to confirm it, if any."""
        raw = self.get_meta(_META_PENDING)
        try:
            data = _json(raw, None)
            if not isinstance(data, dict):
                return None
            return Pending(
                snapshot=tuple(_snapshot_entries(data["snapshot"])),
                new_ids=tuple(str(v) for v in data["new_ids"]),
                seen_at=float(data["seen_at"]),
                kind=str(data.get("kind") or "plays"),
            )
        except (TypeError, ValueError, KeyError, IndexError):
            return None

    def save_snapshot(self, snapshot: Sequence[SnapshotEntry], observed_at: float, pending: Pending | None = None) -> None:
        """Replace the confirmed snapshot without recording plays (a confirmed first list)."""
        with self._cursor() as cur:
            self._write_snapshot(cur, snapshot, observed_at)
            self._write_pending(cur, pending)

    def save_observed(self, observed_at: float | None, pending: Pending | None, snapshot: Sequence[SnapshotEntry] | None = None) -> None:
        """Record a poll that confirmed no play: move the observed time forward (if given) and replace the pending change.

        ``snapshot`` is the confirmed snapshot with refreshed shelves, when given.
        """
        with self._cursor() as cur:
            self._write_snapshot(cur, snapshot, observed_at)
            self._write_pending(cur, pending)

    def record_detection(
        self,
        snapshot: Sequence[SnapshotEntry],
        taken_at: float,
        window_start: float,
        plays: Sequence[NewPlay],
        *,
        poll_id: int | None,
        dry_run: bool,
        pending: Pending | None = None,
        observed_at: float | None = None,
    ) -> list[int]:
        """Store new plays (oldest first) and the new snapshot in one transaction.

        Either both are saved or neither is, so a crash can neither lose the
        plays (the next poll finds them again) nor record them twice. Each play
        becomes the successor of the one before it: the last play recorded
        earlier, then each other in order.
        """
        ids: list[int] = []
        with self._cursor() as cur:
            if plays:
                self._close_latest(cur, window_start, taken_at, len(plays))
            for play in plays:
                final = play.status not in OPEN_STATUSES
                cur.execute(
                    """INSERT INTO plays (poll_id, video_id, artist, title, artists, album, duration, played, replay,
                           detected_at, window_start, timestamp, earliest, latest, status, reason, dry_run, decided_at,
                           position, window_count, shared)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        poll_id,
                        play.video_id,
                        play.artist,
                        play.title,
                        json.dumps(list(play.artists)),
                        play.album,
                        play.duration,
                        play.played,
                        int(play.replay),
                        taken_at,
                        window_start,
                        play.timestamp,
                        play.earliest,
                        play.latest,
                        play.status,
                        play.reason,
                        int(dry_run),
                        taken_at if final else None,
                        play.position,
                        play.count,
                        json.dumps(list(play.shared)),
                    ),
                )
                ids.append(int(cur.lastrowid or 0))
            for earlier in ids[:-1]:
                self._set_next_window(cur, earlier, window_start, taken_at, len(plays))
            self._write_snapshot(cur, snapshot, taken_at if observed_at is None else observed_at)
            self._write_pending(cur, pending)
        return ids

    def _close_latest(self, cur: sqlite3.Cursor, window_start: float, window_end: float, count: int) -> None:
        """Mark the latest play as followed by a play that started in ``(window_start, window_end]``."""
        cur.execute("SELECT id FROM plays WHERE next_window_end IS NULL ORDER BY detected_at DESC, position DESC, id DESC LIMIT 1")
        row = cur.fetchone()
        if row is not None:
            self._set_next_window(cur, row["id"], window_start, window_end, count)

    @staticmethod
    def _set_next_window(cur: sqlite3.Cursor, play_id: int, start: float, end: float, count: int) -> None:
        """Record that ``count`` plays started after a play, in ``(start, end]``."""
        cur.execute(
            "UPDATE plays SET next_window_start = ?, next_window_end = ?, next_window_count = ? WHERE id = ?",
            (start, end, count, play_id),
        )

    def save_reset(
        self,
        snapshot: Sequence[SnapshotEntry],
        window_start: float,
        taken_at: float,
        pending: Pending | None = None,
        observed_at: float | None = None,
    ) -> None:
        """Replace the snapshot after the history changed beyond recognition.

        The latest play was certainly followed by others within the window, so
        it is closed there.
        """
        with self._cursor() as cur:
            self._close_latest(cur, window_start, taken_at, 1)
            self._write_snapshot(cur, snapshot, taken_at if observed_at is None else observed_at)
            self._write_pending(cur, pending)

    def _migrate_v2_to_v3(self, conn: sqlite3.Connection) -> None:
        """Migrate schema v2 to v3: when a play skipped as too old went back to waiting (``revived_at``)."""
        cur = conn.cursor()
        _add_missing_columns(cur, "plays", {"revived_at": "REAL"})
        cur.execute("UPDATE schema_version SET version = 3")
        log.info("Migrated scrobbler DB schema v2 to v3 (plays back from too old)")

    def _migrate_v3_to_v4(self, conn: sqlite3.Connection) -> None:
        """Migrate schema v3 to v4: the names the source answered move to neutral columns, and 2.x's stored values follow."""
        cur = conn.cursor()
        columns = _column_names(cur, "plays")
        for old, new in (("lastfm_artist", "source_artist"), ("lastfm_title", "source_title")):
            if old in columns and new not in columns:
                cur.execute(f"ALTER TABLE plays RENAME COLUMN {old} TO {new}")
        cur.execute("UPDATE plays SET reason = 'ignored_by_source' WHERE reason = 'ignored_by_lastfm'")
        for old, new in (("lastfm_unavailable", "source_unavailable"), ("lastfm_auth", "source_auth")):
            cur.execute("UPDATE meta SET value = ? WHERE key = 'error_kind' AND value = ?", (new, old))
        cur.execute("UPDATE schema_version SET version = 4")
        log.info("Migrated scrobbler DB schema v3 to v4 (neutral names for the source's answers)")

    def _migrate_v4_to_v5(self, conn: sqlite3.Connection) -> None:
        """Migrate schema v4 to v5: another track seen as now playing (``other``), and when a play began waiting for the source (``held_at``)."""
        cur = conn.cursor()
        _add_missing_columns(cur, "now_playing_seen", {"other": "INTEGER NOT NULL DEFAULT 0"})
        _add_missing_columns(cur, "plays", {"held_at": "REAL"})
        cur.execute("UPDATE schema_version SET version = 5")
        log.info("Migrated scrobbler DB schema v4 to v5 (now playing of another track, plays waiting for the source)")

    def _migrate_v5_to_v6(self, conn: sqlite3.Connection) -> None:
        """Migrate schema v5 to v6: the message a poll's error names and its values, which the dashboard translates."""
        cur = conn.cursor()
        _add_missing_columns(cur, "polls", {"error_message": "TEXT NOT NULL DEFAULT ''", "error_values": "TEXT NOT NULL DEFAULT '{}'"})
        cur.execute("UPDATE schema_version SET version = 6")
        log.info("Migrated scrobbler DB schema v5 to v6 (poll errors the dashboard translates)")

    def revive_too_old(self, at: float) -> int:
        """Put live plays skipped only as too old, and never sent, back to waiting; return how many.

        For a source without a maximum age: the plays a 14 day maximum age
        skipped can still be sent there.
        """
        with self._cursor() as cur:
            cur.execute(
                """UPDATE plays SET status = ?, reason = '', detail = '{}', decided_at = NULL, revived_at = ?
                   WHERE status = ? AND reason = 'too_old' AND dry_run = 0 AND attempts = 0""",
                (PENDING, at, SKIPPED),
            )
            return cur.rowcount

    def open_plays(self) -> list[PlayRow]:
        """Plays not decided yet (``pending``) or sent without a recorded answer (``sending``)."""
        with self._cursor() as cur:
            cur.execute("SELECT * FROM plays WHERE status IN (?, ?) ORDER BY timestamp, id", OPEN_STATUSES)
            return [_row_to_play(r) for r in cur.fetchall()]

    @contextmanager
    def exclusive(self) -> Iterator[bool]:
        """Try to hold the poll lock (a lock file next to the database), across processes.

        Yields False when another poll holds it.
        """
        lock_path = self._db_path.with_name(self._db_path.name + ".lock")
        with lock_path.open("a") as handle:
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                yield False
                return
            try:
                yield True
            finally:
                fcntl.flock(handle, fcntl.LOCK_UN)

    def duplicates_decided_since(self, since: float) -> list[tuple[PlayRow, dict[str, Any]]]:
        """Plays skipped as duplicates since ``since``, with the scrobble each was matched to."""
        with self._cursor() as cur:
            cur.execute("SELECT * FROM plays WHERE reason = 'duplicate' AND decided_at >= ? ORDER BY timestamp", (since,))
            rows = cur.fetchall()
        result: list[tuple[PlayRow, dict[str, Any]]] = []
        for row in rows:
            detail = _json(row["detail"], {})
            result.append((_row_to_play(row), detail if isinstance(detail, dict) else {}))
        return result

    def own_scrobbles_since(self, since_ts: int) -> list[PlayRow]:
        """The ledger: plays this scrobbler sent and the source accepted, from ``since_ts`` on."""
        with self._cursor() as cur:
            cur.execute("SELECT * FROM plays WHERE status = ? AND timestamp >= ? ORDER BY timestamp", (SCROBBLED, since_ts))
            return [_row_to_play(r) for r in cur.fetchall()]

    def decide(
        self,
        play_id: int,
        status: str,
        *,
        reason: str = "",
        detail: dict[str, Any] | None = None,
        decided_at: float,
        dry_run: bool,
        source_artist: str = "",
        source_title: str = "",
        listening: tuple[float, float, float, str, str] | None = None,
        held: bool = False,
    ) -> None:
        """Record a play's decision (or put it back to ``pending``).

        ``listening`` is ``(lo, hi, threshold, certainty, basis)`` from the played
        rule; when omitted, the stored values are kept. ``held`` marks a play
        kept waiting for the source: ``held_at`` keeps the first such time.
        """
        final = status not in OPEN_STATUSES
        with self._cursor() as cur:
            cur.execute(
                """UPDATE plays SET status = ?, reason = ?, detail = ?, decided_at = ?, dry_run = ?,
                       source_artist = ?, source_title = ?
                   WHERE id = ?""",
                (status, reason, json.dumps(detail or {}), decided_at if final else None, int(dry_run), source_artist, source_title, play_id),
            )
            if held:
                cur.execute("UPDATE plays SET held_at = COALESCE(held_at, ?) WHERE id = ?", (decided_at, play_id))
            if listening is not None:
                lo, hi, threshold, certainty, basis = listening
                cur.execute(
                    "UPDATE plays SET listen_lo = ?, listen_hi = ?, listen_threshold = ?, certainty = ?, basis = ? WHERE id = ?",
                    (lo, hi, threshold, certainty, basis, play_id),
                )

    def mark_sending(self, play_ids: Sequence[int]) -> None:
        """Mark plays as handed to the source, before the request goes out."""
        if not play_ids:
            return
        with self._cursor() as cur:
            cur.executemany(
                "UPDATE plays SET status = ?, attempts = attempts + 1 WHERE id = ? AND status = ?",
                [(SENDING, i, PENDING) for i in play_ids],
            )

    def dry_run_offer(self, oldest_timestamp: int | None) -> tuple[int, int]:
        """Count the dry run's "would scrobble" plays not offered yet: ``(still accepted by age, too old)``; None: no age limit."""
        oldest_timestamp = _NO_AGE_LIMIT if oldest_timestamp is None else oldest_timestamp
        with self._cursor() as cur:
            cur.execute(
                """SELECT SUM(timestamp >= ?) AS fresh, SUM(timestamp < ?) AS old
                   FROM plays WHERE status = ? AND dry_run_choice = ''""",
                (oldest_timestamp, oldest_timestamp, WOULD_SCROBBLE),
            )
            row = cur.fetchone()
            return int(row["fresh"] or 0), int(row["old"] or 0)

    def record_dry_run_choice(self, send: bool, oldest_timestamp: int | None, at: float) -> tuple[int, int]:
        """Record the answer to the offer for every "would scrobble" play not offered yet.

        Sending puts the plays the source still accepts back to pending, so the
        next poll checks and sends them like any other play; older ones are
        marked too old (None: no age limit). Keeping marks them all. Returns ``(queued or kept, too old)``.
        """
        oldest_timestamp = _NO_AGE_LIMIT if oldest_timestamp is None else oldest_timestamp
        with self._cursor() as cur:
            if not send:
                cur.execute(
                    "UPDATE plays SET dry_run_choice = ?, dry_run_choice_at = ? WHERE status = ? AND dry_run_choice = ''",
                    (CHOICE_KEEP, at, WOULD_SCROBBLE),
                )
                return cur.rowcount, 0
            cur.execute(
                """UPDATE plays SET dry_run_choice = ?, dry_run_choice_at = ?
                   WHERE status = ? AND dry_run_choice = '' AND timestamp < ?""",
                (CHOICE_TOO_OLD, at, WOULD_SCROBBLE, oldest_timestamp),
            )
            too_old = cur.rowcount
            cur.execute(
                """UPDATE plays SET dry_run_choice = ?, dry_run_choice_at = ?, status = ?, decided_at = NULL, dry_run = 0
                   WHERE status = ? AND dry_run_choice = '' AND timestamp >= ?""",
                (CHOICE_SEND, at, PENDING, WOULD_SCROBBLE, oldest_timestamp),
            )
            return cur.rowcount, too_old

    def pacing_state(self) -> tuple[float | None, float | None, int]:
        """``(last poll attempt, last change seen, history read failures in a row)`` for adaptive polling."""
        with self._cursor() as cur:
            cur.execute("SELECT MAX(started_at) AS last FROM polls")
            row = cur.fetchone()
        last_attempt = row["last"] if row and row["last"] is not None else None
        last_change = _number(self.get_meta(_META_LAST_CHANGE))
        errors = int(_number(self.get_meta(_META_HISTORY_ERRORS)) or 0)
        return last_attempt, last_change, errors

    def record_pacing(self, *, changed_at: float | None, history_failed: bool) -> None:
        """Remember a change of the history and count history read failures in a row."""
        if changed_at is not None:
            self.set_meta(_META_LAST_CHANGE, repr(changed_at))
        _last, _change, errors = self.pacing_state()
        self.set_meta(_META_HISTORY_ERRORS, str(errors + 1 if history_failed else 0))

    def start_poll(self, started_at: float, dry_run: bool) -> int:
        """Open a poll record and return its id."""
        with self._cursor() as cur:
            cur.execute("INSERT INTO polls (started_at, dry_run) VALUES (?, ?)", (started_at, int(dry_run)))
            return int(cur.lastrowid or 0)

    def finish_poll(self, poll_id: int, finished_at: float, status: str, **counts: Any) -> None:
        """Close a poll record with its outcome (``error_values`` is stored as JSON)."""
        allowed = (
            "history_rows",
            "history_repeats",
            "new_plays",
            "scrobbled",
            "would_scrobble",
            "skipped",
            "pending",
            "failed",
            "error",
            "error_message",
            "error_values",
        )
        fields = {k: json.dumps(v) if k == "error_values" else v for k, v in counts.items() if k in allowed}
        assignments = ", ".join(f"{k} = ?" for k in fields)
        sql = "UPDATE polls SET finished_at = ?, status = ?" + (f", {assignments}" if assignments else "") + " WHERE id = ?"
        with self._cursor() as cur:
            cur.execute(sql, (finished_at, status, *fields.values(), poll_id))

    def last_poll(self) -> dict[str, Any] | None:
        """The most recent finished poll."""
        with self._cursor() as cur:
            cur.execute("SELECT * FROM polls WHERE finished_at IS NOT NULL ORDER BY id DESC LIMIT 1")
            row = cur.fetchone()
            return _poll_dict(row) if row else None

    def recent_polls(self, limit: int = 20) -> list[dict[str, Any]]:
        """The latest finished polls, newest first."""
        with self._cursor() as cur:
            cur.execute("SELECT * FROM polls WHERE finished_at IS NOT NULL ORDER BY id DESC LIMIT ?", (max(1, limit),))
            return [_poll_dict(r) for r in cur.fetchall()]

    def list_plays(self, *, statuses: Sequence[str] | None = None, limit: int = 50, offset: int = 0) -> tuple[list[dict[str, Any]], int]:
        """Decision log, newest first, optionally filtered by status."""
        where = ""
        params: list[Any] = []
        if statuses:
            where = f"WHERE status IN ({', '.join('?' for _ in statuses)})"
            params.extend(statuses)
        with self._cursor() as cur:
            cur.execute(f"SELECT COUNT(*) FROM plays {where}", params)
            total = int(cur.fetchone()[0])
            cur.execute(f"SELECT * FROM plays {where} ORDER BY timestamp DESC, id DESC LIMIT ? OFFSET ?", [*params, max(1, limit), max(0, offset)])
            return [_play_dict(r) for r in cur.fetchall()], total

    def status_counts(self, since: float) -> dict[str, int]:
        """Number of plays per status detected since ``since`` (open plays are always counted)."""
        counts = dict.fromkeys(ALL_STATUSES, 0)
        with self._cursor() as cur:
            cur.execute(
                "SELECT status, COUNT(*) AS n FROM plays WHERE detected_at >= ? OR status IN (?, ?) GROUP BY status",
                (since, *OPEN_STATUSES),
            )
            for row in cur.fetchall():
                counts[row["status"]] = int(row["n"])
        return counts

    def record_now_playing(self, seen_at: float, playing: bool, other: bool = False) -> None:
        """Remember the now playing at ``seen_at``: the song on top of the history (``playing``), another track (``other``), or nothing."""
        with self._cursor() as cur:
            cur.execute(
                "INSERT OR REPLACE INTO now_playing_seen (seen_at, playing, other) VALUES (?, ?, ?)",
                (seen_at, int(playing), int(other and not playing)),
            )

    def saw_now_playing_since(self, since: float, *, any_track: bool = False) -> bool:
        """True when a poll since ``since`` saw the song on top of the history as now playing (with ``any_track``, any track)."""
        shown = "(playing = 1 OR other = 1)" if any_track else "playing = 1"
        with self._cursor() as cur:
            cur.execute(f"SELECT 1 FROM now_playing_seen WHERE {shown} AND seen_at >= ? LIMIT 1", (since,))
            return cur.fetchone() is not None

    def sightings_between(self, start: float, end: float) -> list[tuple[float, bool, bool]]:
        """The now playing sightings in ``[start, end]``, oldest first: ``(poll time, the song on top, another track)``."""
        with self._cursor() as cur:
            cur.execute("SELECT seen_at, playing, other FROM now_playing_seen WHERE seen_at BETWEEN ? AND ? ORDER BY seen_at", (start, end))
            return [(float(row["seen_at"]), bool(row["playing"]), bool(row["other"])) for row in cur.fetchall()]

    def now_playing_between(self, start: float, end: float) -> list[tuple[float, bool]]:
        """The now playing sightings in ``[start, end]``, oldest first: ``(poll time, playing the song on top)``."""
        return [(at, playing) for at, playing, _other in self.sightings_between(start, end)]

    def load_source_lag(self) -> SourceLag:
        """What the listens read so far showed about how far behind the source is (empty before any)."""
        raw = _json(self.get_meta(_META_SOURCE_LAG), {})
        if not isinstance(raw, dict):
            return SourceLag()
        return SourceLag(*(_as_number(raw.get(name)) for name in ("proven", "lag", "measured_at")))

    def save_source_lag(self, lag: SourceLag) -> None:
        """Remember ``lag`` for the next polls."""
        self.set_meta(_META_SOURCE_LAG, json.dumps({"proven": lag.proven, "lag": lag.lag, "measured_at": lag.measured_at}))

    def record_others_seen(self, at: float) -> None:
        """Remember that a read at ``at`` found listens another scrobbler sent."""
        self.set_meta(_META_OTHERS_SEEN, repr(at))

    def others_seen_since(self, since: float) -> bool:
        """True when a read since ``since`` found listens another scrobbler sent."""
        seen = _number(self.get_meta(_META_OTHERS_SEEN))
        return seen is not None and seen >= since

    def prune(self, now: float) -> None:
        """Drop decided plays older than 90 days, and polls and now playing sightings older than 30 days."""
        with self._cursor() as cur:
            cur.execute(
                "DELETE FROM plays WHERE detected_at < ? AND status NOT IN (?, ?)",
                (now - PLAYS_RETENTION_SECONDS, *OPEN_STATUSES),
            )
            cur.execute("DELETE FROM polls WHERE started_at < ?", (now - POLLS_RETENTION_SECONDS,))
            cur.execute("DELETE FROM now_playing_seen WHERE seen_at < ?", (now - POLLS_RETENTION_SECONDS,))

    def clear(self) -> None:
        """Forget everything: snapshot, polls, plays and now playing sightings (the next poll starts a new baseline)."""
        with self._cursor() as cur:
            cur.execute("DELETE FROM plays")
            cur.execute("DELETE FROM polls")
            cur.execute("DELETE FROM now_playing_seen")
            cur.execute("DELETE FROM meta")
