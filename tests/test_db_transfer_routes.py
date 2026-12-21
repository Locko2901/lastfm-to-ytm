"""The History DB and local history DB export and import routes."""

from __future__ import annotations

import io
import json
import re
import time

import pytest

from src.history.db import HistoryDB
from src.listens import LocalScrobbleDB, Scrobble

DBS = [
    pytest.param("history", "get_history_db", "History", id="history"),
    pytest.param("listen-history", "get_local_scrobble_db", "Local history", id="listen-history"),
]


def _filled(kind, path):
    if kind == "history":
        db = HistoryDB(path)
        db.record_track("A", "Hit", video_id="vid00000001", source="search")
        return db
    db = LocalScrobbleDB(path)
    now = int(time.time())
    db.ingest_scrobbles([Scrobble("A", "Hit", "", now), Scrobble("A", "Hit", "", now)])
    return db


def _upload(client, kind, body: bytes, mode="merge"):
    return client.post(f"/api/{kind}/import", data={"file": (io.BytesIO(body), "dump.json"), "mode": mode}, content_type="multipart/form-data")


@pytest.mark.parametrize(("kind", "getter", "_log_name"), DBS)
def test_export_downloads_the_dump_and_import_merges_it(client, monkeypatch, tmp_path, kind, getter, _log_name):
    from web.routes import api

    source = _filled(kind, tmp_path / "a.db")
    monkeypatch.setattr(api, getter, lambda: source)
    export = client.get(f"/api/{kind}/export")
    assert export.status_code == 200
    assert export.mimetype == "application/json"
    assert re.fullmatch(rf'attachment; filename="{kind}-\d{{8}}-\d{{6}}\.json"', export.headers["Content-Disposition"])

    target = HistoryDB(tmp_path / "b.db") if kind == "history" else LocalScrobbleDB(tmp_path / "b.db")
    monkeypatch.setattr(api, getter, lambda: target)
    body = _upload(client, kind, export.get_data()).get_json()
    assert (body["status"], body["mode"]) == ("ok", "merge")
    assert {k: v for k, v in target.export_to_dict().items() if k != "exported_at"} == {
        k: v for k, v in json.loads(export.get_data()).items() if k != "exported_at"
    }


@pytest.mark.parametrize(("kind", "getter", "log_name"), DBS)
def test_import_refuses_what_it_cannot_use(client, monkeypatch, tmp_path, caplog, kind, getter, log_name):
    from web.routes import api

    db = _filled(kind, tmp_path / "a.db")
    monkeypatch.setattr(api, getter, lambda: db)

    no_file = client.post(f"/api/{kind}/import", data={"mode": "merge"}, content_type="multipart/form-data")
    assert (no_file.status_code, no_file.get_json()["error"]) == (400, "No file uploaded")
    bad_mode = _upload(client, kind, b"{}", mode="append")
    assert (bad_mode.status_code, bad_mode.get_json()["error"]) == (400, "Invalid import mode")
    not_json = _upload(client, kind, b"not json")
    assert not_json.status_code == 400
    assert not_json.get_json()["error"].startswith("Invalid JSON file: ")
    unusable = _upload(client, kind, json.dumps({"schema_version": 999, "version": 999}).encode())
    assert (unusable.status_code, unusable.get_json()["error"]) == (400, "Invalid import file")
    assert f"{log_name} import failed" in caplog.text
