"""The v3 migration of a 2.x install: ``.env`` names, the source, the playlist name and the history DB file."""

from __future__ import annotations

import os
import sqlite3
import stat
from pathlib import Path

import pytest

from src.config import ENV_RENAMES, LISTEN_HISTORY_DB_NAME, Settings
from src.migration import OLD_HISTORY_DB_NAME, migrate_install

FIXTURE_283 = Path(__file__).parent / "fixtures" / "env-2.8.3.env"
_ALL_SETTING_KEYS = {*ENV_RENAMES, *ENV_RENAMES.values(), "SCROBBLE_SOURCE", "PLAYLIST_NAME", "LISTENBRAINZ_USER"}


@pytest.fixture
def install(tmp_path):
    """An empty install: ``.env`` beside a ``runtime/`` directory."""
    runtime = tmp_path / "runtime"
    runtime.mkdir()
    return tmp_path / ".env", runtime


def _keys(text: str) -> list[str]:
    return [line.split("=", 1)[0] for line in text.splitlines() if line and not line.startswith("#") and "=" in line]


def test_a_283_env_is_renamed_in_place_with_a_backup(install):
    env, runtime = install
    original = FIXTURE_283.read_bytes()
    env.write_bytes(original)

    report = migrate_install(env_file=env, runtime_dir=runtime)

    migrated = env.read_bytes().decode()
    assert not set(_keys(migrated)) & set(ENV_RENAMES)
    assert sorted(report.renamed_keys) == sorted(k for k in ENV_RENAMES if k in _keys(original.decode()))
    lines = migrated.split("\r\n")
    assert lines[0] == "SCROBBLE_SOURCE=lastfm"
    assert "AUDIOSCROBBLER_USER=demo-listener" in lines
    assert "LOCAL_HISTORY_DB_FILE=runtime/listen_history.db # Path to the local Last.fm history database file" in lines
    assert "SOURCE_MAX_RETRIES=5         # Last.fm API retry attempts" in lines
    assert migrated.count("\r\n") == migrated.count("\n"), "line endings stay CRLF"
    assert len(lines) == len(original.decode().split("\r\n")) + 1
    backup = Path(report.backup)
    assert backup.parent == runtime / "backups"
    assert backup.name.startswith("env-before-v3-")
    assert backup.read_bytes() == original
    assert stat.S_IMODE(backup.stat().st_mode) == 0o600
    assert stat.S_IMODE(backup.parent.stat().st_mode) == 0o700


def test_the_migrated_283_env_reads_like_before(install, monkeypatch):
    env, runtime = install
    env.write_bytes(FIXTURE_283.read_bytes())
    migrate_install(env_file=env, runtime_dir=runtime)
    monkeypatch.setattr(os, "environ", {k: v for k, v in os.environ.items() if k not in _ALL_SETTING_KEYS})
    from dotenv import load_dotenv

    monkeypatch.setattr("src.config.load_dotenv", lambda *_a, **_k: load_dotenv(env, override=True))
    settings = Settings.from_env()

    assert settings.scrobble_source == "lastfm"
    assert (settings.audioscrobbler_user, settings.audioscrobbler_api_key) == ("demo-listener", "made-up-api-key")
    assert settings.audioscrobbler_session_user == "demo-listener"
    assert settings.use_local_history_db is True
    assert settings.local_history_db_file.endswith(LISTEN_HISTORY_DB_NAME)
    assert settings.playlist_name == "Last.fm Recents (auto)"


def test_a_second_start_changes_nothing(install):
    env, runtime = install
    env.write_bytes(FIXTURE_283.read_bytes())
    migrate_install(env_file=env, runtime_dir=runtime)
    after_first = env.read_bytes()

    report = migrate_install(env_file=env, runtime_dir=runtime)

    assert not report.changed
    assert report.backup is None
    assert env.read_bytes() == after_first
    assert len(list((runtime / "backups").iterdir())) == 1


def test_a_v3_env_is_left_alone(install):
    env, runtime = install
    env.write_text("AUDIOSCROBBLER_USER=alice\nAUDIOSCROBBLER_API_KEY=k\n", encoding="utf-8")

    report = migrate_install(env_file=env, runtime_dir=runtime)

    assert not report.changed
    assert env.read_text(encoding="utf-8") == "AUDIOSCROBBLER_USER=alice\nAUDIOSCROBBLER_API_KEY=k\n"
    assert not (runtime / "backups").exists()


def test_without_lastfm_credentials_the_install_lands_on_listenbrainz(install):
    env, runtime = install
    env.write_text("LASTFM_USER=\nLASTFM_API_KEY=\nPLAYLIST_NAME=Mine\n", encoding="utf-8")

    report = migrate_install(env_file=env, runtime_dir=runtime)

    assert report.source == "listenbrainz"
    assert env.read_text(encoding="utf-8") == "SCROBBLE_SOURCE=listenbrainz\nAUDIOSCROBBLER_USER=\nAUDIOSCROBBLER_API_KEY=\nPLAYLIST_NAME=Mine\n"


def test_an_explicit_source_is_kept(install):
    env, runtime = install
    env.write_text("LASTFM_USER=bob\nLASTFM_API_KEY=k\nSCROBBLE_SOURCE=listenbrainz\nPLAYLIST_NAME=Mine\n", encoding="utf-8")

    report = migrate_install(env_file=env, runtime_dir=runtime)

    assert report.source is None
    assert env.read_text(encoding="utf-8").splitlines()[2] == "SCROBBLE_SOURCE=listenbrainz"


def test_the_2x_playlist_name_is_kept_when_it_was_the_default(install):
    """2.x defaulted to "Last.fm Recents (auto)"; a new default would start a second playlist."""
    env, runtime = install
    env.write_text("LASTFM_USER=bob\nLASTFM_API_KEY=k", encoding="utf-8")

    report = migrate_install(env_file=env, runtime_dir=runtime)

    assert report.pinned_playlist_name
    assert env.read_text(encoding="utf-8").splitlines()[-2:] == ["AUDIOSCROBBLER_API_KEY=k", "PLAYLIST_NAME=Last.fm Recents (auto)"]


def test_a_new_name_already_set_wins_and_the_old_line_goes(install):
    env, runtime = install
    env.write_text("LASTFM_USER=old\nAUDIOSCROBBLER_USER=new\nexport LASTFM_MAX_RETRIES=7\nPLAYLIST_NAME=x\n", encoding="utf-8")

    report = migrate_install(env_file=env, runtime_dir=runtime)

    assert report.dropped_keys == ["LASTFM_USER"]
    assert report.renamed_keys == ["LASTFM_MAX_RETRIES"]
    text = env.read_text(encoding="utf-8")
    assert "LASTFM_USER" not in text
    assert "AUDIOSCROBBLER_USER=new\n" in text
    assert "export SOURCE_MAX_RETRIES=7\n" in text


def _history_db(path: Path, rows: int = 3) -> None:
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE t (n INTEGER)")
    conn.executemany("INSERT INTO t VALUES (?)", [(i,) for i in range(rows)])
    conn.commit()
    conn.close()


def test_the_history_db_file_is_renamed_with_its_side_files(install):
    env, runtime = install
    env.write_bytes(FIXTURE_283.read_bytes())
    _history_db(runtime / OLD_HISTORY_DB_NAME)
    (runtime / f"{OLD_HISTORY_DB_NAME}-wal").write_bytes(b"")

    report = migrate_install(env_file=env, runtime_dir=runtime)

    assert report.moved_files
    assert not (runtime / OLD_HISTORY_DB_NAME).exists()
    assert (runtime / f"{LISTEN_HISTORY_DB_NAME}-wal").exists()
    conn = sqlite3.connect(runtime / LISTEN_HISTORY_DB_NAME)
    assert conn.execute("SELECT COUNT(*) FROM t").fetchone() == (3,)
    conn.close()


def test_a_quoted_default_history_db_path_is_renamed_too(install):
    env, runtime = install
    env.write_text('LASTFM_USER=bob\nLASTFM_LOCAL_DB_FILE="runtime/lastfm_history.db" # 2.x default\nPLAYLIST_NAME=x\n', encoding="utf-8")
    _history_db(runtime / OLD_HISTORY_DB_NAME)

    migrate_install(env_file=env, runtime_dir=runtime)

    assert f'LOCAL_HISTORY_DB_FILE="runtime/{LISTEN_HISTORY_DB_NAME}" # 2.x default\n' in env.read_text(encoding="utf-8")
    assert (runtime / LISTEN_HISTORY_DB_NAME).exists()
    assert not (runtime / OLD_HISTORY_DB_NAME).exists()


def test_the_history_db_is_renamed_without_a_setting(install):
    env, runtime = install
    _history_db(runtime / OLD_HISTORY_DB_NAME)

    migrate_install(env_file=env, runtime_dir=runtime)

    assert (runtime / LISTEN_HISTORY_DB_NAME).exists()
    assert not env.exists()


def test_an_existing_new_history_db_is_never_overwritten(install):
    env, runtime = install
    _history_db(runtime / OLD_HISTORY_DB_NAME, rows=3)
    _history_db(runtime / LISTEN_HISTORY_DB_NAME, rows=5)

    report = migrate_install(env_file=env, runtime_dir=runtime)

    assert not report.moved_files
    assert (runtime / OLD_HISTORY_DB_NAME).exists()
    conn = sqlite3.connect(runtime / LISTEN_HISTORY_DB_NAME)
    assert conn.execute("SELECT COUNT(*) FROM t").fetchone() == (5,)
    conn.close()


def test_a_custom_history_db_path_is_kept(install, tmp_path):
    env, runtime = install
    custom = tmp_path / "elsewhere" / "my-scrobbles.db"
    custom.parent.mkdir()
    _history_db(custom)
    env.write_text(f"LASTFM_USER=bob\nLASTFM_LOCAL_DB_FILE={custom}\nPLAYLIST_NAME=x\n", encoding="utf-8")

    report = migrate_install(env_file=env, runtime_dir=runtime)

    assert f"LOCAL_HISTORY_DB_FILE={custom}\n" in env.read_text(encoding="utf-8")
    assert not report.moved_files
    assert custom.exists()


def test_the_backup_goes_next_to_env_when_runtime_backups_cannot_be_written(install):
    env, runtime = install
    env.write_text("LASTFM_USER=bob\n", encoding="utf-8")
    (runtime / "backups").write_text("not a folder", encoding="utf-8")

    report = migrate_install(env_file=env, runtime_dir=runtime)

    backup = Path(report.backup)
    assert backup.parent == env.parent
    assert backup.name.startswith("env-before-v3-")
    assert backup.read_text(encoding="utf-8") == "LASTFM_USER=bob\n"


def test_an_env_that_cannot_be_written_is_reported_not_raised(install, monkeypatch):
    env, runtime = install
    env.write_text("LASTFM_USER=bob\n", encoding="utf-8")

    def refuse(*_a, **_k):
        raise PermissionError("read-only")

    real_open = Path.open

    def open_(self, mode="r", *a, **k):
        if self == env and "w" in mode:
            refuse()
        return real_open(self, mode, *a, **k)

    monkeypatch.setattr(Path, "open", open_)
    migrate_install(env_file=env, runtime_dir=runtime)

    assert env.read_text(encoding="utf-8") == "LASTFM_USER=bob\n"
