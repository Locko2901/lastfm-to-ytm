"""Bring an install from 2.x to v3 on start: the ``.env`` names, the source, the history DB file.

Safe to run on every start, in every process: it holds a lock file, changes
only what still has an old name, backs ``.env`` up before the first change,
and writes ``.env`` in place (Docker mounts it as a single file, which a
rename would break). ``scrobbler.db`` migrates itself when it is opened, and
Teleporter reads bundles of both versions.
"""

from __future__ import annotations

import contextlib
import fcntl
import logging
import os
import shutil
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from .config import ENV_RENAMES, PROJECT_ROOT, RUNTIME_DIR, resolve_source

log = logging.getLogger(__name__)

OLD_HISTORY_DB_NAME = "lastfm_history.db"
HISTORY_DB_NAME = "listen_history.db"
OLD_DEFAULT_PLAYLIST_NAME = "Last.fm Recents (auto)"
_SQLITE_SIDE_FILES = ("", "-wal", "-shm", "-journal")


@dataclass
class MigrationReport:
    """What one run changed (empty when the install was already on v3)."""

    renamed_keys: list[str] = field(default_factory=list)
    dropped_keys: list[str] = field(default_factory=list)
    source: str | None = None
    pinned_playlist_name: bool = False
    moved_files: list[str] = field(default_factory=list)
    backup: str | None = None

    @property
    def changed(self) -> bool:
        """True when anything was migrated."""
        return bool(self.renamed_keys or self.dropped_keys or self.source or self.pinned_playlist_name or self.moved_files)


@contextlib.contextmanager
def _locked(runtime_dir: Path) -> Iterator[None]:
    runtime_dir.mkdir(parents=True, exist_ok=True)
    with (runtime_dir / ".migration.lock").open("a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def _key_of(line: str) -> str:
    """The key a ``KEY=value`` line sets (``export KEY=value`` too); empty for comments and blank lines."""
    stripped = line.strip()
    if not stripped or stripped.startswith("#") or "=" not in stripped:
        return ""
    key = stripped.split("=", 1)[0].strip()
    if key.startswith("export "):
        key = key[len("export ") :].strip()
    return key


def _value_of(line: str) -> str:
    """The value of a ``KEY=value # comment`` line, without the comment and the spaces around it."""
    raw = line.split("=", 1)[1].rstrip("\r\n")
    if raw.lstrip().startswith("#"):
        return ""
    for marker in (" #", "\t#"):
        idx = raw.find(marker)
        if idx != -1:
            raw = raw[:idx]
    return raw.strip()


def _old_default_history_db(value: str, runtime_dir: Path) -> bool:
    """True when a history DB path is 2.x's default (``runtime/``, ``cache/``, or absolute in the runtime dir)."""
    p = Path(value.strip("\"'"))
    if p.name != OLD_HISTORY_DB_NAME:
        return False
    if not p.is_absolute():
        return p.parent.as_posix() in ("runtime", "cache", ".")
    return p.parent == runtime_dir


def migrate_env(env_file: Path, runtime_dir: Path, report: MigrationReport) -> None:
    """Rename the 2.x keys of ``env_file``; for a 2.x file also write the source down and keep 2.x's playlist name.

    Lines keep their place, spacing, comments and line ending; only the key
    changes (and 2.x's default history DB file name). A key whose new name is
    already set is dropped: the new one wins, as it does in the environment.
    """
    try:
        with env_file.open(encoding="utf-8", newline="") as handle:
            lines = handle.read().splitlines(keepends=True)
    except OSError:
        return
    newline = "\r\n" if any(line.endswith("\r\n") for line in lines) else "\n"
    present = {_key_of(line) for line in lines} - {""}
    was_2x = bool(present & set(ENV_RENAMES))
    out: list[str] = []
    values: dict[str, str] = {}
    for line in lines:
        key = _key_of(line)
        new = ENV_RENAMES.get(key)
        if new is None:
            if key:
                values[key] = _value_of(line)
            out.append(line)
            continue
        if new in present:
            report.dropped_keys.append(key)
            continue
        renamed = line.replace(key, new, 1)
        if key == "LASTFM_LOCAL_DB_FILE" and _old_default_history_db(_value_of(line), runtime_dir):
            renamed = renamed.replace(OLD_HISTORY_DB_NAME, HISTORY_DB_NAME, 1)
        out.append(renamed)
        values[new] = _value_of(renamed)
        present.add(new)
        report.renamed_keys.append(key)

    if was_2x and not values.get("SCROBBLE_SOURCE"):
        source = resolve_source(
            None,
            audioscrobbler_user=values.get("AUDIOSCROBBLER_USER", ""),
            audioscrobbler_api_key=values.get("AUDIOSCROBBLER_API_KEY", ""),
            listenbrainz_user=values.get("LISTENBRAINZ_USER", ""),
        )
        report.source = source
        out = [line for line in out if _key_of(line) != "SCROBBLE_SOURCE"]
        out.insert(0, f"SCROBBLE_SOURCE={source}{newline}")
    if was_2x and "PLAYLIST_NAME" not in present:
        if out and not out[-1].endswith("\n"):
            out[-1] += newline
        out.append(f"PLAYLIST_NAME={OLD_DEFAULT_PLAYLIST_NAME}{newline}")
        report.pinned_playlist_name = True

    if not report.changed:
        return
    report.backup = _backup(env_file, runtime_dir)
    with env_file.open("w", encoding="utf-8", newline="") as handle:
        handle.write("".join(out))


def _backup(env_file: Path, runtime_dir: Path) -> str | None:
    backups = runtime_dir / "backups"
    try:
        backups.mkdir(parents=True, exist_ok=True)
        backups.chmod(0o700)
        target = backups / f"env-before-v3-{datetime.now(UTC).strftime('%Y%m%d-%H%M%S')}"
        shutil.copy2(env_file, target)
        target.chmod(0o600)
    except OSError as e:
        log.warning("Could not back up .env before the v3 migration: %s", e)
        return None
    return str(target)


def _resolve_db_path(value: str, runtime_dir: Path) -> Path:
    """A configured DB path, with relative ``runtime/`` and ``cache/`` paths in the runtime dir (where the app finds them)."""
    p = Path(value)
    if not p.is_absolute() and p.parts and p.parts[0] in ("runtime", "cache"):
        return runtime_dir.joinpath(*p.parts[1:])
    return p


def move_history_db(env_file: Path, runtime_dir: Path, report: MigrationReport) -> None:
    """Rename 2.x's ``lastfm_history.db`` (and its SQLite side files) to ``listen_history.db`` when nothing is there yet."""
    configured = os.getenv("LOCAL_HISTORY_DB_FILE") or os.getenv("LASTFM_LOCAL_DB_FILE") or ""
    with contextlib.suppress(OSError):
        for line in env_file.read_text(encoding="utf-8").splitlines():
            if _key_of(line) == "LOCAL_HISTORY_DB_FILE" and _value_of(line):
                configured = _value_of(line).strip("\"'")
    target = _resolve_db_path(configured, runtime_dir) if configured else runtime_dir / HISTORY_DB_NAME
    if target.name != HISTORY_DB_NAME:
        return
    old = target.with_name(OLD_HISTORY_DB_NAME)
    if target.exists() or not old.exists():
        return
    for suffix in _SQLITE_SIDE_FILES:
        src = old.with_name(old.name + suffix)
        if src.exists():
            src.replace(target.with_name(target.name + suffix))
    report.moved_files.append(f"{old} -> {target}")


def migrate_install(env_file: Path | None = None, runtime_dir: Path | None = None) -> MigrationReport:
    """Run the v3 migration on ``env_file`` (the install's ``.env``) and ``runtime_dir``; log what it did and return it."""
    report = MigrationReport()
    env_file = env_file or PROJECT_ROOT / ".env"
    runtime_dir = runtime_dir or RUNTIME_DIR
    try:
        with _locked(runtime_dir):
            if env_file.exists():
                migrate_env(env_file, runtime_dir, report)
            move_history_db(env_file, runtime_dir, report)
    except OSError as e:
        log.warning("The v3 migration could not finish: %s", e)
        return report
    if report.changed:
        log.info(
            "Migrated this install to v3: renamed %s; source %s; playlist name kept: %s; moved %s; .env backup %s",
            ", ".join(report.renamed_keys) or "nothing",
            report.source or "unchanged",
            "yes" if report.pinned_playlist_name else "no",
            ", ".join(report.moved_files) or "nothing",
            report.backup or "none",
        )
    return report
