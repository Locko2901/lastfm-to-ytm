"""Teleporter round-trip coverage for the local listen history database.

Keeps the test hermetic by emptying the config/cache file lists (so no real
``.env``/cache files are touched), stubbing ``Settings.from_env`` with a
namespace that points the local DB at ``tmp_path``, and starting without the
web's shared DB instances.
"""

from __future__ import annotations

import time
import types

import pytest

pytest.importorskip("argon2")
pytest.importorskip("cryptography")

from src.listens import LocalScrobbleDB, Scrobble
from web.services import data, teleporter

_PASSWORD = "correct horse battery"


def _fake_settings(tmp_path, db_file):
    return types.SimpleNamespace(
        history_db_enabled=False,
        history_db_file=str(tmp_path / "history.db"),
        use_local_history_db=True,
        local_history_db_file=str(db_file),
    )


@pytest.fixture(autouse=True)
def no_shared_dbs(monkeypatch):
    monkeypatch.setattr(data, "_history_db", None)
    monkeypatch.setattr(data, "_local_scrobble_db", None)


def test_teleporter_roundtrips_listen_history_db(tmp_path, monkeypatch):
    monkeypatch.setattr(teleporter, "_CONFIG_FILES", [])
    monkeypatch.setattr(teleporter, "_CACHE_FILES", {})

    src_db = tmp_path / "listen_history.db"
    src = LocalScrobbleDB(src_db)
    now = int(time.time())
    src.ingest_scrobbles([Scrobble("A", "Hit", "", now), Scrobble("A", "Hit", "", now), Scrobble("B", "Deep", "", now)])
    src.close()

    fake = _fake_settings(tmp_path, src_db)
    monkeypatch.setattr("src.config.Settings.from_env", lambda: fake)

    blob = teleporter.export_config(_PASSWORD, cache_keys=["listen_history_db"])

    preview = teleporter.preview_config(blob, _PASSWORD)
    assert "listen_history.db" in preview["files"]

    restored_db = tmp_path / "restored.db"
    fake.local_history_db_file = str(restored_db)
    data.reset_local_scrobble_db()  # the shared DB follows changed settings once reset, as after a settings save
    result = teleporter.import_config(blob, _PASSWORD)
    assert "listen_history_db" in result["restored"]

    dst = LocalScrobbleDB(restored_db)
    assert dst.get_track_count() == 2
    assert dst.get_total_plays() == 3


def test_teleporter_skips_listen_history_db_when_disabled(tmp_path, monkeypatch):
    monkeypatch.setattr(teleporter, "_CONFIG_FILES", [])
    monkeypatch.setattr(teleporter, "_CACHE_FILES", {})

    src_db = tmp_path / "listen_history.db"
    src = LocalScrobbleDB(src_db)
    src.ingest_scrobbles([Scrobble("A", "Hit", "", int(time.time()))])
    src.close()

    fake = _fake_settings(tmp_path, src_db)
    monkeypatch.setattr("src.config.Settings.from_env", lambda: fake)
    blob = teleporter.export_config(_PASSWORD, cache_keys=["listen_history_db"])

    fake.use_local_history_db = False
    fake.local_history_db_file = str(tmp_path / "restored.db")
    data.reset_local_scrobble_db()
    result = teleporter.import_config(blob, _PASSWORD)
    assert "listen_history_db" in result["skipped"]
    assert not (tmp_path / "restored.db").exists()


def test_teleporter_roundtrips_the_history_db(tmp_path, monkeypatch):
    from src.history import HistoryDB

    monkeypatch.setattr(teleporter, "_CONFIG_FILES", [])
    monkeypatch.setattr(teleporter, "_CACHE_FILES", {})
    src = HistoryDB(tmp_path / "history.db")
    src.record_track("A", "Hit", video_id="vid00000001", source="search")
    src.close()
    fake = _fake_settings(tmp_path, tmp_path / "unused.db")
    fake.history_db_enabled = True
    fake.use_local_history_db = False
    monkeypatch.setattr("src.config.Settings.from_env", lambda: fake)

    blob = teleporter.export_config(_PASSWORD, cache_keys=["history_db", "listen_history_db"])
    assert teleporter.preview_config(blob, _PASSWORD)["files"] == ["history.db"]

    fake.history_db_file = str(tmp_path / "restored.db")
    data.reset_history_db()
    result = teleporter.import_config(blob, _PASSWORD)
    assert "history_db" in result["restored"]
    assert HistoryDB(tmp_path / "restored.db").get_track_history("A", "Hit")["video_id"] == "vid00000001"


def test_teleporter_without_settings_leaves_the_history_dbs_out(tmp_path, monkeypatch):
    monkeypatch.setattr(teleporter, "_CONFIG_FILES", [])
    monkeypatch.setattr(teleporter, "_CACHE_FILES", {})
    src_db = tmp_path / "listen_history.db"
    LocalScrobbleDB(src_db).ingest_scrobbles([Scrobble("A", "Hit", "", int(time.time()))])
    fake = _fake_settings(tmp_path, src_db)
    monkeypatch.setattr("src.config.Settings.from_env", lambda: fake)
    blob = teleporter.export_config(_PASSWORD, cache_keys=["listen_history_db"])
    data.reset_local_scrobble_db()

    def unreadable():
        raise ValueError("no .env")

    monkeypatch.setattr("src.config.Settings.from_env", unreadable)
    assert teleporter.preview_config(teleporter.export_config(_PASSWORD, cache_keys=["listen_history_db"]), _PASSWORD)["files"] == []
    result = teleporter.import_config(blob, _PASSWORD)
    assert "listen_history_db" in result["skipped"]
