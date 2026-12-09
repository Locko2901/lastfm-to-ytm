"""Teleporter restore of files Docker bind-mounts one at a time.

``.env`` and ``browser.json`` are single-file bind mounts in Docker, where a
rename onto them fails with EBUSY. The restore must rewrite them in place
instead of skipping them.
"""

from __future__ import annotations

import errno
import io
import os
import shutil
import stat
import time
import types
from pathlib import Path

import pytest

pytest.importorskip("argon2")
pytest.importorskip("cryptography")

from web.services import data, teleporter

_real_get_settings = data._get_settings  # web_paths stubs it; these tests read the restored .env through it

_PASSWORD = "correct horse battery"


@pytest.fixture
def config_files(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    browser = tmp_path / "browser.json"
    monkeypatch.setattr(teleporter, "_CONFIG_FILES", [("env", env), ("browser_json", browser)])
    monkeypatch.setattr(teleporter, "_CACHE_FILES", {})
    monkeypatch.setattr(teleporter, "_MIGRATION_RUNTIME_DIR", tmp_path / "runtime")
    env.write_text("AUDIOSCROBBLER_USER=alice\n", encoding="utf-8")
    browser.write_text('{"cookie": "abc"}', encoding="utf-8")
    return env, browser


def _fail_rename_onto(targets, err):
    """Return a ``Path.replace`` that raises ``err`` when renaming onto ``targets``."""
    real_replace = Path.replace

    def replace(self, target):
        if Path(target) in targets:
            raise OSError(err, os.strerror(err))
        return real_replace(self, target)

    return replace


def test_restore_rewrites_bind_mounted_files_in_place(config_files, monkeypatch):
    env, browser = config_files
    blob = teleporter.export_config(_PASSWORD)
    env.write_text("AUDIOSCROBBLER_USER=changed\n", encoding="utf-8")
    browser.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(Path, "replace", _fail_rename_onto({env, browser}, errno.EBUSY))

    result = teleporter.import_config(blob, _PASSWORD)

    assert set(result["restored"]) == {"env", "browser_json"}
    assert env.read_text(encoding="utf-8") == "AUDIOSCROBBLER_USER=alice\n"
    assert browser.read_text(encoding="utf-8") == '{"cookie": "abc"}'
    assert not env.with_name(".env.tmp").exists()
    assert not browser.with_name("browser.json.tmp").exists()


def test_restore_rewrites_in_place_when_the_folder_is_not_writable(config_files, monkeypatch):
    """In Docker, /app belongs to the image's build-time user, so no temporary file can be made beside .env."""
    env, browser = config_files
    blob = teleporter.export_config(_PASSWORD)
    env.write_text("AUDIOSCROBBLER_USER=changed\n", encoding="utf-8")
    browser.write_text("{}", encoding="utf-8")
    real_write_text = Path.write_text

    def write_text(self, *args, **kwargs):
        if self.name.endswith(".tmp"):
            raise PermissionError(errno.EACCES, os.strerror(errno.EACCES))
        return real_write_text(self, *args, **kwargs)

    monkeypatch.setattr(Path, "write_text", write_text)

    result = teleporter.import_config(blob, _PASSWORD)

    assert {"env", "browser_json"} <= set(result["restored"])
    assert env.read_text(encoding="utf-8") == "AUDIOSCROBBLER_USER=alice\n"
    assert browser.read_text(encoding="utf-8") == '{"cookie": "abc"}'


def test_restore_skips_file_on_other_write_errors(config_files, monkeypatch):
    _env, browser = config_files
    blob = teleporter.export_config(_PASSWORD)
    browser.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(Path, "replace", _fail_rename_onto({browser}, errno.EACCES))

    result = teleporter.import_config(blob, _PASSWORD)

    assert "browser_json" in result["skipped"]
    assert "env" in result["restored"]
    assert browser.read_text(encoding="utf-8") == "{}"
    assert not browser.with_name("browser.json.tmp").exists()


def test_a_restored_env_is_written_in_place_for_its_owner_only(config_files):
    """``.env`` goes through ``write_env``: never a temporary file and a rename, and readable by its owner only."""
    env, _browser = config_files
    blob = teleporter.export_config(_PASSWORD)
    env.write_text("AUDIOSCROBBLER_USER=changed\n", encoding="utf-8")
    env.chmod(0o644)
    inode = env.stat().st_ino

    result = teleporter.import_config(blob, _PASSWORD)

    assert "env" in result["restored"]
    assert env.read_text(encoding="utf-8") == "AUDIOSCROBBLER_USER=alice\n"
    assert env.stat().st_ino == inode
    assert stat.S_IMODE(env.stat().st_mode) == 0o600


def test_a_restored_2x_env_is_migrated(config_files, tmp_path):
    env, _browser = config_files
    env.write_text("LASTFM_USER=alice\nLASTFM_API_KEY=made-up\n", encoding="utf-8")
    blob = teleporter.export_config(_PASSWORD)
    env.write_text("AUDIOSCROBBLER_USER=changed\n", encoding="utf-8")

    result = teleporter.import_config(blob, _PASSWORD)

    assert "env" in result["restored"]
    assert env.read_text(encoding="utf-8").splitlines() == [
        "SCROBBLE_SOURCE=lastfm",
        "AUDIOSCROBBLER_USER=alice",
        "AUDIOSCROBBLER_API_KEY=made-up",
        "PLAYLIST_NAME=Last.fm Recents (auto)",
    ]
    assert list((tmp_path / "runtime" / "backups").iterdir())


def test_a_2x_bundle_names_the_local_history_db_by_its_old_key():
    upgraded = teleporter.upgrade_bundle_files({"env": "A=1", "lastfm_db": "{}"})
    assert upgraded == {"env": "A=1", "listen_history_db": "{}"}
    assert teleporter.upgrade_bundle_files({"lastfm_db": "old", "listen_history_db": "new"})["listen_history_db"] == "new"


@pytest.fixture
def env_names_the_dbs(web_paths, tmp_path, monkeypatch):
    """A restorable .env whose HISTORY_DB_FILE and LOCAL_HISTORY_DB_FILE the settings follow, without shared DB instances yet."""
    from web.services.env import parse_env_file

    env = web_paths["ENV_FILE"]
    monkeypatch.setattr(teleporter, "_CONFIG_FILES", [("env", env)])
    monkeypatch.setattr(teleporter, "_CACHE_FILES", {})
    monkeypatch.setattr(teleporter, "_MIGRATION_RUNTIME_DIR", tmp_path / "runtime")

    def settings_from_env():
        values = parse_env_file()
        return types.SimpleNamespace(
            history_db_enabled=True,
            history_db_file=values["HISTORY_DB_FILE"],
            use_local_history_db=True,
            local_history_db_file=values["LOCAL_HISTORY_DB_FILE"],
        )

    monkeypatch.setattr("src.config.Settings.from_env", settings_from_env)
    monkeypatch.setattr(data, "_get_settings", _real_get_settings)
    monkeypatch.setattr(data, "_history_db", None)
    monkeypatch.setattr(data, "_local_scrobble_db", None)
    yield env
    data.reset_history_db()
    data.reset_local_scrobble_db()


def _point_env_at(env, folder):
    folder.mkdir(exist_ok=True)
    env.write_text(
        f"SCROBBLE_SOURCE=lastfm\nHISTORY_DB_FILE={folder / 'history.db'}\nLOCAL_HISTORY_DB_FILE={folder / 'listen_history.db'}\n",
        encoding="utf-8",
    )


def _fill_dbs(folder):
    from src.history import HistoryDB
    from src.listens import LocalScrobbleDB, Scrobble

    history = HistoryDB(folder / "history.db")
    history.record_track("A", "Hit", video_id="vid00000001", source="search")
    history.close()
    library = LocalScrobbleDB(folder / "listen_history.db")
    library.ingest_scrobbles([Scrobble("A", "Hit", "", int(time.time()))])
    library.close()


def _track_counts(folder):
    from src.history import HistoryDB
    from src.listens import LocalScrobbleDB

    history = HistoryDB(folder / "history.db")
    library = LocalScrobbleDB(folder / "listen_history.db")
    try:
        return history.get_overview_stats()["total_tracks"], library.get_track_count()
    finally:
        history.close()
        library.close()


def _restore(client, blob):
    resp = client.post("/api/teleporter/import", data={"password": _PASSWORD, "file": (io.BytesIO(blob), "teleporter-backup.bin")})
    assert resp.status_code == 200
    return resp.get_json()


def test_the_next_request_after_a_restore_opens_the_restored_db_paths(client, env_names_the_dbs, tmp_path):
    """A restored .env may point the History DBs elsewhere: the shared instances follow it, as after a settings save."""
    env = env_names_the_dbs
    _point_env_at(env, tmp_path / "restored")
    _fill_dbs(tmp_path / "restored")
    blob = teleporter.export_config(_PASSWORD)
    _point_env_at(env, tmp_path / "before")

    before = client.get("/api/history/status").get_json()
    assert (before["total_tracks"], before["library_tracks"]) == (0, 0)

    assert "env" in _restore(client, blob)["restored"]

    after = client.get("/api/history/status").get_json()
    assert (after["total_tracks"], after["library_tracks"]) == (1, 1)


def test_a_restore_merges_the_history_dbs_into_the_files_the_restored_env_names(client, env_names_the_dbs, tmp_path):
    """The bundle's History DB rows land in the DBs its .env names, not in the ones open before the restore."""
    env = env_names_the_dbs
    _point_env_at(env, tmp_path / "bundle")
    _fill_dbs(tmp_path / "bundle")
    blob = teleporter.export_config(_PASSWORD, cache_keys=["history_db", "listen_history_db"])
    data.reset_history_db()
    data.reset_local_scrobble_db()
    shutil.rmtree(tmp_path / "bundle")
    _point_env_at(env, tmp_path / "before")
    assert client.get("/api/history/status").get_json()["total_tracks"] == 0

    result = _restore(client, blob)

    assert {"env", "history_db", "listen_history_db"} <= set(result["restored"])
    assert _track_counts(tmp_path / "bundle") == (1, 1)
    assert _track_counts(tmp_path / "before") == (0, 0)
