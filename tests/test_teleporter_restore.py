"""Teleporter restore of files Docker bind-mounts one at a time.

``.env`` and ``browser.json`` are single-file bind mounts in Docker, where a
rename onto them fails with EBUSY. The restore must rewrite them in place
instead of skipping them.
"""

from __future__ import annotations

import errno
import os
from pathlib import Path

import pytest

pytest.importorskip("argon2")
pytest.importorskip("cryptography")

from web.services import teleporter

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
    env, _browser = config_files
    blob = teleporter.export_config(_PASSWORD)
    env.write_text("AUDIOSCROBBLER_USER=changed\n", encoding="utf-8")
    monkeypatch.setattr(Path, "replace", _fail_rename_onto({env}, errno.EACCES))

    result = teleporter.import_config(blob, _PASSWORD)

    assert "env" in result["skipped"]
    assert "browser_json" in result["restored"]
    assert env.read_text(encoding="utf-8") == "AUDIOSCROBBLER_USER=changed\n"
    assert not env.with_name(".env.tmp").exists()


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
