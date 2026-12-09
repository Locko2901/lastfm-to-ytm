"""Unit tests for the web dashboard's HTTP routes (``web.routes.api`` + ``actions``).

Exercises the file-backed JSON/redirect endpoints through Flask's
``test_client`` against the hermetic ``web_paths`` fixture. See the
"What the web tests deliberately skip" section in ``docs/testing.md`` for the
full list of what is and isn't covered here, and why.
"""

from __future__ import annotations

import json
import re
from urllib.parse import urlencode

import pytest

pytest.importorskip("flask")

from src.cache.search import SearchCache, SearchOverrides
from src.cache.tags import TagCache


def test_cache_stats_endpoint(client, web_paths):
    sc = SearchCache(str(web_paths["SEARCH_CACHE_FILE"]))
    sc.set("A", "1", "vidAAAAAAAA")
    sc.set("B", "2", None)

    resp = client.get("/api/cache-stats")
    assert resp.status_code == 200
    assert resp.get_json() == {"total": 2, "found": 1, "not_found": 1}


def test_mappings_endpoint_empty(client):
    resp = client.get("/api/mappings")
    assert resp.status_code == 200
    assert resp.get_json()["mappings"] == []


def test_healthz_returns_ok(client):
    resp = client.get("/api/healthz")
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["status"] == "ok"
    assert body["instance"] == client.get("/api/healthz").get_json()["instance"]


def test_healthz_instance_changes_with_the_server_process(client, monkeypatch):
    from web.routes import api

    first = client.get("/api/healthz").get_json()["instance"]
    monkeypatch.setattr(api.os, "getpid", lambda: 999_999)
    second = client.get("/api/healthz").get_json()["instance"]
    assert second != first
    assert second.startswith("999999-")


def test_readyz_ready_when_prereqs_present(client, monkeypatch, tmp_path):
    from web.routes import api

    browser = tmp_path / "browser.json"
    browser.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(api, "BROWSER_JSON_FILE", browser)
    monkeypatch.setattr(api, "CACHE_DIR", tmp_path)

    resp = client.get("/api/readyz")
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["ready"] is True
    assert body["checks"] == {"browser_json": True, "cache_dir_writable": True}


def test_readyz_unready_when_browser_json_missing(client, monkeypatch, tmp_path):
    from web.routes import api

    monkeypatch.setattr(api, "BROWSER_JSON_FILE", tmp_path / "missing.json")
    monkeypatch.setattr(api, "CACHE_DIR", tmp_path)

    resp = client.get("/api/readyz")
    assert resp.status_code == 503
    body = resp.get_json()
    assert body["ready"] is False
    assert body["checks"]["browser_json"] is False


def test_preview_result_empty(client):
    resp = client.get("/preview_result")
    assert resp.status_code == 200
    assert resp.get_json() == {"available": False}


def test_preview_result_returns_saved_preview(client, web_paths):
    import json as _json

    preview = {
        "timestamp": "2026-01-01T00:00:00+00:00",
        "kind": "main",
        "playlists": [
            {
                "playlist_name": "My Playlist",
                "playlist_id": "PL123",
                "exists": True,
                "summary": {"current_count": 1, "desired_count": 2, "added": 1, "removed": 0, "unchanged": 1, "reordered": False},
                "added": [{"video_id": "vidBBBBBBBB", "artist": "B", "title": "Song B", "score": 0.8, "plays": 2, "source": "search"}],
                "removed": [],
                "misses": 0,
            }
        ],
    }
    web_paths["DRY_RUN_PREVIEW_FILE"].write_text(_json.dumps(preview), encoding="utf-8")

    resp = client.get("/preview_result")
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["available"] is True
    assert body["kind"] == "main"
    assert body["playlists"][0]["playlist_name"] == "My Playlist"
    assert body["playlists"][0]["summary"]["added"] == 1
    assert body["playlists"][0]["added"][0]["video_id"] == "vidBBBBBBBB"


def test_overrides_endpoint(client, web_paths):
    ov = SearchOverrides(str(web_paths["OVERRIDES_FILE"]))
    ov.set("A", "1", "vidAAAAAAAA", reason="r")
    ov.blacklist("B", "2", reason="bl")

    resp = client.get("/api/overrides")
    body = resp.get_json()
    assert len(body["overrides"]) == 1
    assert len(body["blacklist"]) == 1


def test_settings_completeness_endpoint(client, web_paths, monkeypatch):
    from web.services import env as env_mod

    monkeypatch.setattr(env_mod, "ENV_EXAMPLE_FILE", web_paths["ENV_FILE"].parent / ".env.example")
    web_paths["ENV_FILE"].write_text("A=1\n", encoding="utf-8")
    env_mod.ENV_EXAMPLE_FILE.write_text("A=1\nB=2\n", encoding="utf-8")

    resp = client.get("/api/settings/completeness")
    assert resp.status_code == 200
    assert resp.get_json()["missing_keys"] == ["B"]


def test_settings_reconcile_endpoint(client, web_paths, monkeypatch):
    from web.services import env as env_mod

    monkeypatch.setattr(env_mod, "ENV_EXAMPLE_FILE", web_paths["ENV_FILE"].parent / ".env.example")
    web_paths["ENV_FILE"].write_text("A=keep\n", encoding="utf-8")
    env_mod.ENV_EXAMPLE_FILE.write_text("A=default\nB=new # c\n", encoding="utf-8")

    resp = client.post("/api/settings/reconcile")
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["status"] == "ok"
    assert body["imported"] == ["B"]
    assert "A=keep" in web_paths["ENV_FILE"].read_text(encoding="utf-8")


def test_stats_endpoint(client, web_paths):
    sc = SearchCache(str(web_paths["SEARCH_CACHE_FILE"]))
    sc.set("A", "1", "vidAAAAAAAA")

    resp = client.get("/api/stats")
    body = resp.get_json()
    assert body["cached"] == 1
    assert body["overrides"] == 0
    assert "last_sync" in body


def test_settings_get_returns_all_keys(client):
    resp = client.get("/api/settings")
    body = resp.get_json()
    assert "PLAYLIST_NAME" in body
    assert "DEDUPLICATE" in body
    assert isinstance(body["DEDUPLICATE"], bool)
    assert "USE_LOCAL_HISTORY_DB" in body
    assert isinstance(body["USE_LOCAL_HISTORY_DB"], bool)


def test_listen_history_status_disabled(client):
    resp = client.get("/api/listen-history/status")
    assert resp.status_code == 200
    assert resp.get_json() == {"enabled": False}


def test_listen_history_clear_disabled_returns_400(client, monkeypatch):
    from web.routes import api

    monkeypatch.setattr(api, "get_local_scrobble_db", lambda: None)
    resp = client.post("/api/listen-history/clear")
    assert resp.status_code == 400
    assert "error" in resp.get_json()


def test_listen_history_export_import_roundtrip(client, monkeypatch, tmp_path):
    import io
    import time

    from src.listens import LocalScrobbleDB, Scrobble
    from web.routes import api

    now = int(time.time())
    db = LocalScrobbleDB(tmp_path / "lfm.db")
    db.ingest_scrobbles([Scrobble("A", "Hit", "", now), Scrobble("A", "Hit", "", now)])
    monkeypatch.setattr(api, "get_local_scrobble_db", lambda: db)

    export = client.get("/api/listen-history/export")
    assert export.status_code == 200
    assert "attachment" in export.headers["Content-Disposition"]
    dump = export.get_data()

    db2 = LocalScrobbleDB(tmp_path / "lfm2.db")
    monkeypatch.setattr(api, "get_local_scrobble_db", lambda: db2)
    resp = client.post(
        "/api/listen-history/import",
        data={"file": (io.BytesIO(dump), "dump.json"), "mode": "merge"},
        content_type="multipart/form-data",
    )
    body = resp.get_json()
    assert body["status"] == "ok"
    assert body["imported"] == 1
    assert db2.get_total_plays() == 2


def test_history_status_does_not_clobber_total_tracks(client, monkeypatch, tmp_path):
    import time

    from src.listens import LocalScrobbleDB, Scrobble
    from web.routes import api

    class _FakeHistoryDB:
        def get_overview_stats(self):
            return {"total_tracks": 5, "found_tracks": 3, "not_found_tracks": 2, "total_syncs": 1}

        def get_db_size_bytes(self):
            return 100

        def get_near_miss_count(self):
            return 0

    now = int(time.time())
    local = LocalScrobbleDB(tmp_path / "lfm.db")
    local.ingest_scrobbles([Scrobble("A", "Hit", "", now), Scrobble("A", "Hit", "", now), Scrobble("B", "Deep", "", now)])

    monkeypatch.setattr(api, "is_history_enabled", lambda: True)
    monkeypatch.setattr(api, "get_history_db", _FakeHistoryDB)
    monkeypatch.setattr(api, "get_local_scrobble_db", lambda: local)

    body = client.get("/api/history/status").get_json()
    assert body["total_tracks"] == 5
    assert body["found_tracks"] + body["not_found_tracks"] == body["total_tracks"]
    assert body["local_history_enabled"] is True
    assert body["library_tracks"] == 2
    assert body["library_plays"] == 3
    assert "total_plays" not in body


def test_history_status_without_local_history(client, monkeypatch):
    """Only History DB enabled: no library_* keys, local flag False."""
    from web.routes import api

    class _FakeHistoryDB:
        def get_overview_stats(self):
            return {"total_tracks": 5, "found_tracks": 3, "not_found_tracks": 2, "total_syncs": 1}

        def get_db_size_bytes(self):
            return 100

        def get_near_miss_count(self):
            return 0

    monkeypatch.setattr(api, "is_history_enabled", lambda: True)
    monkeypatch.setattr(api, "get_history_db", _FakeHistoryDB)
    monkeypatch.setattr(api, "get_local_scrobble_db", lambda: None)

    body = client.get("/api/history/status").get_json()
    assert body["total_tracks"] == 5
    assert body["local_history_enabled"] is False
    assert "library_tracks" not in body
    assert "library_plays" not in body
    assert "library_last_sync_at" not in body


def test_history_status_disabled_returns_enabled_false(client, monkeypatch):
    """History DB off: status short-circuits."""
    from web.routes import api

    monkeypatch.setattr(api, "is_history_enabled", lambda: False)
    body = client.get("/api/history/status").get_json()
    assert body == {"enabled": False}


def test_history_top_tracks_uses_history_when_local_disabled(client, monkeypatch):
    """Only History DB enabled: top-tracks come from the resolution log."""
    from web.routes import api

    class _FakeHistoryDB:
        def get_top_tracks(self, _limit):
            return [{"artist": "A", "title": "X", "video_id": "v", "times_found": 3}]

    monkeypatch.setattr(api, "get_history_db", _FakeHistoryDB)
    monkeypatch.setattr(api, "get_local_scrobble_db", lambda: None)

    body = client.get("/api/history/top-tracks").get_json()
    assert body["source"] == "history"
    assert body["tracks"][0]["title"] == "X"


def test_history_top_tracks_requires_history_db(client, monkeypatch):
    """History DB off: top-tracks is unavailable even if the local listen history has data."""
    from web.routes import api

    monkeypatch.setattr(api, "get_history_db", lambda: None)
    resp = client.get("/api/history/top-tracks")
    assert resp.status_code == 400


def test_history_near_misses_returns_ranked_rows(client, monkeypatch):
    """Near-misses endpoint returns rows with the cutoff from the first row."""
    from web.routes import api

    class _FakeHistoryDB:
        def get_near_misses(self, limit, offset):
            assert (limit, offset) == (50, 0)
            return [
                {"artist": "A", "title": "Close", "video_id": "v1", "score": 0.42, "plays": 3, "rank": 101, "cutoff": 100},
            ]

        def get_near_miss_count(self):
            return 1

    monkeypatch.setattr(api, "get_history_db", _FakeHistoryDB)
    body = client.get("/api/history/near-misses").get_json()
    assert body["total"] == 1
    assert body["cutoff"] == 100
    assert body["near_misses"][0]["title"] == "Close"


def test_history_near_misses_empty_cutoff_none(client, monkeypatch):
    """With no near-misses stored, cutoff is null."""
    from web.routes import api

    class _FakeHistoryDB:
        def get_near_misses(self, _limit, _offset):
            return []

        def get_near_miss_count(self):
            return 0

    monkeypatch.setattr(api, "get_history_db", _FakeHistoryDB)
    body = client.get("/api/history/near-misses").get_json()
    assert body["total"] == 0
    assert body["cutoff"] is None
    assert body["near_misses"] == []


def test_history_near_misses_requires_history_db(client, monkeypatch):
    """History DB off: near-misses endpoint returns 400."""
    from web.routes import api

    monkeypatch.setattr(api, "get_history_db", lambda: None)
    resp = client.get("/api/history/near-misses")
    assert resp.status_code == 400


def test_local_scrobble_db_singleton_reset_on_disable(monkeypatch, tmp_path):
    """Activate the local history DB then deactivate: reset clears the cached singleton."""
    pytest.importorskip("flask")

    import types

    from web.services import data

    db_file = tmp_path / "lfm.db"
    enabled = types.SimpleNamespace(use_local_history_db=True, local_history_db_file=str(db_file))
    monkeypatch.setattr(data, "_local_scrobble_db", None)
    monkeypatch.setattr(data.Settings, "from_env", staticmethod(lambda: enabled))

    first = data.get_local_scrobble_db()
    assert first is not None
    assert data.get_local_scrobble_db() is first  # cached singleton

    data.reset_local_scrobble_db()
    disabled = types.SimpleNamespace(use_local_history_db=False, local_history_db_file=str(db_file))
    monkeypatch.setattr(data.Settings, "from_env", staticmethod(lambda: disabled))
    assert data.get_local_scrobble_db() is None


def test_history_db_singleton_reset_on_disable(monkeypatch, tmp_path):
    """Activate History DB then deactivate: reset clears the cached singleton."""
    pytest.importorskip("flask")

    import types

    from web.services import data

    db_file = tmp_path / "hist.db"
    enabled = types.SimpleNamespace(history_db_enabled=True, history_db_file=str(db_file))
    monkeypatch.setattr(data, "_history_db", None)
    monkeypatch.setattr(data.Settings, "from_env", staticmethod(lambda: enabled))

    first = data.get_history_db()
    assert first is not None
    assert data.get_history_db() is first  # cached singleton

    data.reset_history_db()
    disabled = types.SimpleNamespace(history_db_enabled=False, history_db_file=str(db_file))
    monkeypatch.setattr(data.Settings, "from_env", staticmethod(lambda: disabled))
    assert data.get_history_db() is None


def test_history_top_tracks_delegates_to_local(client, monkeypatch, tmp_path):
    import time

    from src.listens import LocalScrobbleDB, Scrobble
    from web.routes import api

    now = int(time.time())
    local = LocalScrobbleDB(tmp_path / "lfm.db")
    local.ingest_scrobbles([Scrobble("A", "Hit", "", now), Scrobble("A", "Hit", "", now), Scrobble("B", "Deep", "", now)])

    monkeypatch.setattr(api, "get_history_db", object)
    monkeypatch.setattr(api, "get_local_scrobble_db", lambda: local)

    resp = client.get("/api/history/top-tracks?limit=10")
    body = resp.get_json()
    assert body["source"] == "local_history"
    assert body["tracks"][0]["title"] == "Hit"
    assert body["tracks"][0]["plays"] == 2
    assert body["tracks"][0]["times_found"] == 2
    assert body["tracks"][0]["video_id"] is None


def test_setup_status_endpoint(client):
    resp = client.get("/api/setup/status")
    body = resp.get_json()
    assert body["needs_setup"] is True
    assert body["has_env"] is False


def test_scheduler_status_endpoint(client):
    resp = client.get("/api/scheduler/status")
    body = resp.get_json()
    assert "enabled" in body
    assert "available" in body


def test_cache_summary_endpoint(client):
    resp = client.get("/api/cache/summary")
    body = resp.get_json()
    assert set(body) == {"search", "tags", "playlists"}


def test_tag_overrides_and_suggestions_endpoints(client, web_paths):
    tc = TagCache(str(web_paths["TAG_CACHE_FILE"]))
    tc.set("A", "1", [{"name": "rock", "count": 50}])

    resp = client.get("/api/tag-overrides")
    assert resp.get_json() == {"overrides": []}

    resp = client.get("/api/tags/suggestions")
    assert "rock" in resp.get_json()["tags"]


def test_the_tags_panel_links_tracks_without_tags_to_musicbrainz(client, web_paths):
    from src.sources.metadata import LOOKUP_VERSION, PROVIDER, MbidCache

    tc = TagCache(str(web_paths["TAG_CACHE_FILE"]))
    tc.set("Known", "Bare", [], provider=PROVIDER, found=True, version=LOOKUP_VERSION)
    tc.set("Lost", "Song", [], provider=PROVIDER, found=False, version=LOOKUP_VERSION)
    tc.set("Nobody Knows", "Song", [], provider=PROVIDER, found=False, version=LOOKUP_VERSION)
    tc.set("Tagged", "Song", [{"name": "pop", "count": 2, "source": "artist"}], provider=PROVIDER, found=False, version=LOOKUP_VERSION)
    mbids = MbidCache(str(web_paths["MBID_CACHE_FILE"]))
    mbids.store("recording", ["Known", "Bare"], "rec1", ["art1"])
    mbids.store("artist", ["Lost"], "art9")
    mbids.store("artist", ["Tagged"], "art5")
    mbids.save()

    html = client.get("/api/panel/tags").get_data(as_text=True)

    def row(artist):
        start = html.index(f'data-original-artist="{artist}"')
        return html[start : html.index('class="track-actions"', start)]

    known = row("Known")
    assert 'href="https://musicbrainz.org/artist/art1/tags"' in known
    assert 'href="https://musicbrainz.org/recording/rec1/tags"' in known
    assert 'target="_blank" rel="noopener"' in known
    assert "No tags found" in known
    lost = row("Lost")
    assert 'href="https://musicbrainz.org/artist/art9/tags"' in lost
    assert "recording/" not in lost
    assert "Not found on MusicBrainz" in lost
    nobody = row("Nobody Knows")
    assert 'href="https://musicbrainz.org/search?query=Nobody+Knows&amp;type=artist&amp;method=indexed"' in nobody
    assert "musicbrainz.org" not in row("Tagged")


def test_custom_playlists_get_empty(client):
    resp = client.get("/api/custom-playlists")
    assert resp.get_json() == {"playlists": []}


def test_failure_log_get_and_delete(client, web_paths):
    resp = client.get("/api/failure_log")
    assert resp.get_json() == {"has_failure": False}

    web_paths["FAILURE_LOG_FILE"].write_text(json.dumps({"error": "boom"}))
    resp = client.get("/api/failure_log")
    body = resp.get_json()
    assert body["has_failure"] is True
    assert body["error"] == "boom"

    resp = client.delete("/api/failure_log")
    assert resp.get_json() == {"status": "cleared"}
    resp = client.delete("/api/failure_log")
    assert resp.get_json() == {"status": "no_log"}


def test_panel_unknown_returns_404(client):
    resp = client.get("/api/panel/does-not-exist")
    assert resp.status_code == 404


def test_settings_post_no_data_returns_400(client):
    resp = client.post("/api/settings", json={})
    assert resp.status_code == 400


def test_settings_post_valid_writes_env(client, web_paths):
    resp = client.post("/api/settings", json={"PLAYLIST_NAME": "My List"})
    assert resp.status_code == 200
    assert "PLAYLIST_NAME" in resp.get_json()["updated"]
    assert "PLAYLIST_NAME=My List" in web_paths["ENV_FILE"].read_text()


def test_settings_post_invalid_cron_returns_400(client):
    resp = client.post(
        "/api/settings",
        json={
            "AUTO_SYNC_ENABLED": True,
            "AUTO_SYNC_TYPE": "cron",
            "AUTO_SYNC_CRON": "not a cron expr",
        },
    )
    assert resp.status_code == 400
    assert "error" in resp.get_json()


def test_settings_post_checks_a_changed_cron_against_the_saved_schedule(client, web_paths):
    # A save sends only what changed: the schedule's other values come from .env.
    web_paths["ENV_FILE"].write_text("AUTO_SYNC_ENABLED=true\nAUTO_SYNC_TYPE=cron\nAUTO_SYNC_CRON=0 * * * *\n", encoding="utf-8")
    resp = client.post("/api/settings", json={"AUTO_SYNC_CRON": "not a cron expr"})
    assert resp.status_code == 400
    assert "AUTO_SYNC_CRON=0 * * * *" in web_paths["ENV_FILE"].read_text()


def test_notices_panel_follows_the_saved_source(client, monkeypatch):
    from web.routes import api

    monkeypatch.setattr(api, "get_scrobble_source", lambda: "lastfm")
    assert 'id="unsupportedSourceNotice"' in client.get("/api/panel/notices").get_data(as_text=True)
    monkeypatch.setattr(api, "get_scrobble_source", lambda: "listenbrainz")
    assert 'id="unsupportedSourceNotice"' not in client.get("/api/panel/notices").get_data(as_text=True)


@pytest.mark.parametrize(
    ("env_text", "shown"),
    [("", "INFO"), ("LOG_LEVEL=\n", "INFO"), ("LOG_LEVEL=debug\n", "DEBUG"), ("LOG_LEVEL=WARNING\n", "WARNING")],
)
def test_settings_show_the_log_level_the_app_uses(client, web_paths, env_text, shown):
    web_paths["ENV_FILE"].write_text(env_text, encoding="utf-8")
    assert client.get("/api/settings").get_json()["LOG_LEVEL"] == shown


def test_the_log_level_settings_show_for_a_missing_line_is_the_apps_default():
    from src.config import LOG_LEVEL_DEFAULT
    from web.services.env import missing_setting_value

    assert missing_setting_value("LOG_LEVEL") == LOG_LEVEL_DEFAULT == "INFO"


def test_settings_post_invalid_start_time_returns_400(client):
    resp = client.post("/api/settings", json={"AUTO_SYNC_START_TIME": "99:99"})
    assert resp.status_code == 400


def test_custom_playlists_post_requires_playlists_key(client):
    resp = client.post("/api/custom-playlists", json={})
    assert resp.status_code == 400


def test_custom_playlists_post_rejects_non_list(client):
    resp = client.post("/api/custom-playlists", json={"playlists": "nope"})
    assert resp.status_code == 400


def test_custom_playlists_post_cleans_and_saves(client, web_paths):
    payload = {
        "playlists": [
            {"name": "Chill", "tags": ["Ambient", " Chill "], "match": "bogus", "limit": -3},
            {"name": "", "tags": ["x"]},
            {"name": "NoTags", "tags": []},
        ]
    }
    resp = client.post("/api/custom-playlists", json=payload)
    assert resp.status_code == 200
    assert resp.get_json()["count"] == 1

    saved = json.loads(web_paths["CUSTOM_PLAYLISTS_FILE"].read_text())["playlists"]
    assert len(saved) == 1
    cleaned = saved[0]
    assert cleaned["tags"] == ["ambient", "chill"]
    assert cleaned["match"] == "any"
    assert cleaned["limit"] == 50


def test_custom_playlists_post_saves_discovery(client, web_paths):
    payload = {
        "playlists": [
            {"name": "Discover", "kind": "discovery", "discovery_seed": "tracks", "limit": 30},
            {"name": "BadSeed", "kind": "discovery", "discovery_seed": "bogus"},
        ]
    }
    resp = client.post("/api/custom-playlists", json=payload)
    assert resp.status_code == 200
    assert resp.get_json()["count"] == 2

    saved = json.loads(web_paths["CUSTOM_PLAYLISTS_FILE"].read_text())["playlists"]
    assert saved[0]["kind"] == "discovery"
    assert saved[0]["discovery_seed"] == "tracks"
    assert saved[1]["discovery_seed"] == "artists"


def test_custom_playlists_post_saves_manual_discovery_seeds(client, web_paths):
    payload = {
        "playlists": [
            {
                "name": "Discover Manual",
                "kind": "discovery",
                "discovery_seed": "tracks",
                "discovery_seed_auto": False,
                "discovery_seed_artists": ["Radiohead", "  "],
                "discovery_seed_tracks": [
                    {"artist": "Radiohead", "track": "Idioteque"},
                    {"artist": " ", "track": "skip"},
                ],
                "limit": 30,
            }
        ]
    }
    resp = client.post("/api/custom-playlists", json=payload)
    assert resp.status_code == 200

    saved = json.loads(web_paths["CUSTOM_PLAYLISTS_FILE"].read_text())["playlists"]
    cleaned = saved[0]
    assert cleaned["discovery_seed_auto"] is False
    assert cleaned["discovery_seed_artists"] == ["Radiohead"]
    assert cleaned["discovery_seed_tracks"] == [{"artist": "Radiohead", "track": "Idioteque"}]


def test_custom_playlists_post_saves_exclude_scrobbled(client, web_paths):
    payload = {
        "playlists": [
            {"name": "Default", "kind": "discovery"},
            {"name": "Include Heard", "kind": "discovery", "discovery_exclude_scrobbled": False},
        ]
    }
    resp = client.post("/api/custom-playlists", json=payload)
    assert resp.status_code == 200

    saved = json.loads(web_paths["CUSTOM_PLAYLISTS_FILE"].read_text())["playlists"]
    assert saved[0]["discovery_exclude_scrobbled"] is True
    assert saved[1]["discovery_exclude_scrobbled"] is False


def test_custom_playlists_post_saves_filter(client, web_paths):
    payload = {
        "playlists": [
            {"name": "Top 30", "kind": "filter", "filter_template": "top_tracks_30d", "limit": 40},
            {
                "name": "Summer",
                "kind": "filter",
                "filter_template": "custom",
                "filters": {
                    "min_plays": 3,
                    "max_plays": -2,
                    "months": [8, 6, 6, 13],
                    "sort": "stale",
                },
            },
            {"name": "BadTemplate", "kind": "filter", "filter_template": "bogus"},
        ]
    }
    resp = client.post("/api/custom-playlists", json=payload)
    assert resp.status_code == 200
    assert resp.get_json()["count"] == 3

    saved = json.loads(web_paths["CUSTOM_PLAYLISTS_FILE"].read_text())["playlists"]
    assert saved[0]["kind"] == "filter"
    assert saved[0]["filter_template"] == "top_tracks_30d"
    # Custom filters are validated/normalised.
    assert saved[1]["filters"]["min_plays"] == 3
    assert saved[1]["filters"]["max_plays"] == 0  # negative coerced
    assert saved[1]["filters"]["months"] == [6, 8]  # deduped, sorted, out-of-range dropped
    assert saved[1]["filters"]["sort"] == "stale"
    # Invalid template falls back to custom.
    assert saved[2]["filter_template"] == "custom"


def test_discovery_seed_options_endpoint(client):
    resp = client.get("/api/discovery/seed-options")
    assert resp.status_code == 200
    data = resp.get_json()
    assert "artists" in data
    assert "tracks" in data
    assert isinstance(data["artists"], list)
    assert isinstance(data["tracks"], list)


def test_cache_clear_search_all(client, web_paths):
    sc = SearchCache(str(web_paths["SEARCH_CACHE_FILE"]))
    sc.set("A", "1", "vidAAAAAAAA")
    sc.set("B", "2", "vidBBBBBBBB")

    resp = client.delete("/api/cache/search/all")
    assert resp.get_json() == {"deleted": 2}


def test_cache_clear_search_notfound(client, web_paths):
    sc = SearchCache(str(web_paths["SEARCH_CACHE_FILE"]))
    sc.set("A", "1", "vidAAAAAAAA")
    sc.set("B", "2", None)

    resp = client.delete("/api/cache/search/notfound")
    assert resp.get_json() == {"deleted": 1}


def test_cache_bulk_delete_search_validates_keys(client):
    resp = client.delete("/api/cache/search/bulk", json={"keys": "notalist"})
    assert resp.status_code == 400


def test_cache_bulk_delete_search(client, web_paths):
    sc = SearchCache(str(web_paths["SEARCH_CACHE_FILE"]))
    sc.set("A", "1", "vidAAAAAAAA")
    sc.set("B", "2", "vidBBBBBBBB")

    resp = client.delete("/api/cache/search/bulk", json={"keys": ["a|1"]})
    assert resp.get_json() == {"deleted": 1}


def test_cache_bulk_delete_tags_validates_keys(client):
    resp = client.delete("/api/cache/tags/bulk", json={"keys": "notalist"})
    assert resp.status_code == 400


def test_cache_clear_playlist_entry_not_found(client):
    resp = client.delete("/api/cache/playlist/entry", json={"name": "ghost"})
    assert resp.status_code == 404


def test_cache_clear_playlist_entry_requires_name(client):
    resp = client.delete("/api/cache/playlist/entry", json={})
    assert resp.status_code == 400


def test_cache_clear_playlist_track_requires_fields(client):
    resp = client.delete("/api/cache/playlist/track", json={"name": "x"})
    assert resp.status_code == 400


def test_cache_playlist_tracks_requires_name(client):
    resp = client.get("/api/cache/playlist-tracks")
    assert resp.status_code == 400


def test_action_blacklist_redirects_and_persists(client, web_paths):
    resp = client.post("/blacklist", data={"artist": "A", "title": "1", "reason": "bad"})
    assert resp.status_code == 302

    ov = SearchOverrides(str(web_paths["OVERRIDES_FILE"]))
    assert ov.is_blacklisted("A", "1")


def test_action_override_invalid_video_id_returns_400(client):
    resp = client.post("/override", data={"artist": "A", "title": "1", "video_id": "short"})
    assert resp.status_code == 400


def test_action_override_missing_artist_returns_400(client):
    resp = client.post("/override", data={"artist": "", "title": "", "video_id": "dQw4w9WgXcQ"})
    assert resp.status_code == 400


def test_action_override_success_redirects_and_persists(client, web_paths):
    resp = client.post(
        "/override",
        data={"artist": "A", "title": "1", "video_id": "dQw4w9WgXcQ", "reason": "fix"},
    )
    assert resp.status_code == 302

    ov = SearchOverrides(str(web_paths["OVERRIDES_FILE"]))
    assert ov.get("A", "1") == "dQw4w9WgXcQ"


def test_action_override_extracts_id_from_url(client, web_paths):
    resp = client.post(
        "/override",
        data={"artist": "A", "title": "1", "video_id": "https://music.youtube.com/watch?v=dQw4w9WgXcQ"},
    )
    assert resp.status_code == 302
    ov = SearchOverrides(str(web_paths["OVERRIDES_FILE"]))
    assert ov.get("A", "1") == "dQw4w9WgXcQ"


def test_action_tag_override_requires_tags(client):
    resp = client.post("/tag_override", data={"artist": "A", "title": "1", "tags": ""})
    assert resp.status_code == 400


def test_action_tag_override_success(client):
    resp = client.post(
        "/tag_override",
        data={"artist": "A", "title": "1", "tags": "Rock, Metal", "mode": "replace"},
    )
    assert resp.status_code == 302


def test_export_import_round_trip(client, web_paths):
    ov = SearchOverrides(str(web_paths["OVERRIDES_FILE"]))
    ov.set("A", "1", "dQw4w9WgXcQ", reason="r")
    ov.blacklist("B", "2", reason="bl")

    resp = client.get("/export?type=all")
    exported = resp.get_json()
    assert "overrides" in exported
    assert "blacklist" in exported
    assert exported["_export_meta"]["type"] == "all"

    web_paths["OVERRIDES_FILE"].unlink()
    resp = client.post("/import", json=exported)
    body = resp.get_json()
    assert body["status"] == "ok"
    assert body["imported_overrides"] == 1
    assert body["imported_blacklist"] == 1


def test_import_no_data_returns_400(client):
    resp = client.post("/import", json={})
    assert resp.status_code == 400


def _seed_playlist_cache(web_paths, name: str, video_ids: list[str]) -> None:
    from src.cache.playlist import PlaylistCache

    pc = PlaylistCache(str(web_paths["PLAYLIST_CACHE_FILE"]))
    pc.set_template(name, "PLID", video_ids)


def test_playlist_export_json(client, web_paths):
    _seed_playlist_cache(web_paths, "Recents", ["vidAAAAAAAA1"])
    sc = SearchCache(str(web_paths["SEARCH_CACHE_FILE"]))
    sc.set("Artist", "Song", "vidAAAAAAAA1", yt_title="Song (Official)")

    resp = client.get("/api/playlist/export?name=Recents&format=json")
    assert resp.status_code == 200
    assert "attachment" in resp.headers["Content-Disposition"]
    assert 'filename="Recents.json"' in resp.headers["Content-Disposition"]
    payload = json.loads(resp.get_data(as_text=True))
    assert payload["track_count"] == 1


def test_playlist_export_m3u_and_csv(client, web_paths):
    _seed_playlist_cache(web_paths, "Recents", ["vidAAAAAAAA1"])
    sc = SearchCache(str(web_paths["SEARCH_CACHE_FILE"]))
    sc.set("Artist", "Song", "vidAAAAAAAA1")

    resp = client.get("/api/playlist/export?name=Recents&format=m3u")
    assert resp.status_code == 200
    assert resp.get_data(as_text=True).startswith("#EXTM3U")

    resp = client.get("/api/playlist/export?name=Recents&format=csv")
    assert resp.status_code == 200
    assert resp.headers["Content-Disposition"].endswith('.csv"')


def test_playlist_export_bad_format_returns_400(client, web_paths):
    _seed_playlist_cache(web_paths, "Recents", ["vidAAAAAAAA1"])
    sc = SearchCache(str(web_paths["SEARCH_CACHE_FILE"]))
    sc.set("Artist", "Song", "vidAAAAAAAA1")

    resp = client.get("/api/playlist/export?name=Recents&format=xml")
    assert resp.status_code == 400


def test_playlist_export_empty_returns_404(client):
    resp = client.get("/api/playlist/export?name=Ghost&format=json")
    assert resp.status_code == 404


def test_custom_playlist_export(client, web_paths):
    cfg = [{"name": "Chill", "tags": ["chill"], "blacklist": []}]
    web_paths["CUSTOM_PLAYLISTS_FILE"].write_text(json.dumps({"playlists": cfg}))
    _seed_playlist_cache(web_paths, "Chill", ["vidCHILL0001"])
    sc = SearchCache(str(web_paths["SEARCH_CACHE_FILE"]))
    sc.set("Chill Artist", "Chill Song", "vidCHILL0001")

    resp = client.get("/api/custom-playlists/0/export?format=json")
    assert resp.status_code == 200
    assert "attachment" in resp.headers["Content-Disposition"]


def test_playlist_export_custom_template(client, web_paths):
    _seed_playlist_cache(web_paths, "Recents", ["vidAAAAAAAA1"])
    sc = SearchCache(str(web_paths["SEARCH_CACHE_FILE"]))
    sc.set("Artist", "Song", "vidAAAAAAAA1", yt_title="Song (Official)")

    resp = client.get("/api/playlist/export?name=Recents&format=custom&template=%7Bindex%7D.%20%7Bartist%7D%20-%20%7Btitle%7D")
    assert resp.status_code == 200
    assert resp.headers["Content-Disposition"].endswith('.txt"')
    assert resp.get_data(as_text=True).strip() == "1. Artist - Song"


def test_playlist_export_custom_extension(client, web_paths):
    _seed_playlist_cache(web_paths, "Recents", ["vidAAAAAAAA1"])
    sc = SearchCache(str(web_paths["SEARCH_CACHE_FILE"]))
    sc.set("Artist", "Song", "vidAAAAAAAA1")

    resp = client.get("/api/playlist/export?name=Recents&format=custom&template=%7Btitle%7D&ext=md")
    assert resp.status_code == 200
    assert resp.headers["Content-Disposition"].endswith('.md"')


def test_playlist_export_custom_json_extension_rejects_mangled(client, web_paths):
    _seed_playlist_cache(web_paths, "Recents", ["vidAAAAAAAA1", "vidBBBBBBBB2"])
    sc = SearchCache(str(web_paths["SEARCH_CACHE_FILE"]))
    sc.set("Artist", "Song", "vidAAAAAAAA1")
    sc.set("Other", "Tune", "vidBBBBBBBB2")

    resp = client.get("/api/playlist/export?name=Recents&format=custom&template=%7Bartist%7D&ext=json")
    assert resp.status_code == 400
    assert "json" in resp.get_json()["error"].lower()


def test_playlist_export_custom_json_extension_allows_valid_json(client, web_paths):
    _seed_playlist_cache(web_paths, "Recents", ["vidAAAAAAAA1"])
    sc = SearchCache(str(web_paths["SEARCH_CACHE_FILE"]))
    sc.set("Artist", "Song", "vidAAAAAAAA1")

    resp = client.get("/api/playlist/export?name=Recents&format=custom&template=%7B%22a%22%3A%22%7Bartist%7D%22%7D&ext=json")
    assert resp.status_code == 200
    assert resp.headers["Content-Disposition"].endswith('.json"')


def test_playlist_export_custom_json_array_via_wrapper(client, web_paths):
    _seed_playlist_cache(web_paths, "Recents", ["vidAAAAAAAA1", "vidBBBBBBBB2"])
    sc = SearchCache(str(web_paths["SEARCH_CACHE_FILE"]))
    sc.set("Artist", "Song", "vidAAAAAAAA1")
    sc.set("Other", "Tune", "vidBBBBBBBB2")

    params = urlencode(
        {
            "name": "Recents",
            "format": "custom",
            "template": '{"artist": "{artist}"}',
            "ext": "json",
            "header": "[",
            "sep": ",",
            "footer": "]",
        }
    )
    resp = client.get(f"/api/playlist/export?{params}")
    assert resp.status_code == 200
    assert resp.headers["Content-Disposition"].endswith('.json"')
    payload = json.loads(resp.get_data(as_text=True))
    assert payload == [{"artist": "Artist"}, {"artist": "Other"}]


def test_export_fields_lists_placeholders(client):
    resp = client.get("/api/export/fields")
    assert resp.status_code == 200
    data = json.loads(resp.get_data(as_text=True))
    names = {f["name"] for f in data["fields"]}
    assert {"artist", "title", "url", "video_id", "index", "count", "source", "tags"} <= names
    assert data["default_template"] == "{artist} - {title}"


def test_export_formats_get_returns_defaults(client):
    resp = client.get("/api/export-formats")
    assert resp.status_code == 200
    data = json.loads(resp.get_data(as_text=True))
    assert isinstance(data["formats"], list)
    assert len(data["formats"]) >= 1


def test_export_formats_put_saves_and_sanitizes(client):
    body = {"formats": [{"name": "  My Fmt  ", "template": "{artist}", "extension": ".M3U8!"}, {"name": "", "template": "x"}]}
    resp = client.put("/api/export-formats", json=body)
    assert resp.status_code == 200
    saved = json.loads(resp.get_data(as_text=True))["formats"]
    assert len(saved) == 1
    assert saved[0] == {"name": "My Fmt", "template": "{artist}", "extension": "m3u8"}

    got = json.loads(client.get("/api/export-formats").get_data(as_text=True))["formats"]
    assert [{k: v for k, v in f.items() if k != "builtin"} for f in got] == saved
    assert got[0]["builtin"] is False


def test_export_formats_get_flags_builtins(client):
    got = json.loads(client.get("/api/export-formats").get_data(as_text=True))["formats"]
    by_name = {f["name"]: f for f in got}
    assert by_name["JSON array"]["builtin"] is True


def test_export_formats_restore_defaults_readds_missing(client):
    client.put("/api/export-formats", json={"formats": [{"name": "Mine", "template": "{artist}", "extension": "txt"}]})
    resp = client.post("/api/export-formats/restore-defaults")
    assert resp.status_code == 200
    names = {f["name"] for f in json.loads(resp.get_data(as_text=True))["formats"]}
    assert "Mine" in names
    assert {"JSON lines", "JSON array"} <= names


def test_export_formats_put_rejects_non_list(client):
    resp = client.put("/api/export-formats", json={"formats": "nope"})
    assert resp.status_code == 400


def test_custom_playlist_export_invalid_index_returns_404(client, web_paths):
    web_paths["CUSTOM_PLAYLISTS_FILE"].write_text(json.dumps({"playlists": []}))
    resp = client.get("/api/custom-playlists/9/export?format=json")
    assert resp.status_code == 404


def test_export_import_includes_export_formats(client):
    client.put("/api/export-formats", json={"formats": [{"name": "RoundTrip", "template": "{url}", "extension": "m3u8"}]})

    exported = client.get("/export?type=all").get_json()
    assert any(f["name"] == "RoundTrip" for f in exported["export_formats"])

    exported["export_formats"].append({"name": "Imported", "template": "{title}", "extension": "txt"})
    body = client.post("/import", json=exported).get_json()
    assert body["imported_export_formats"] == 1

    names = {f["name"] for f in client.get("/api/export-formats").get_json()["formats"]}
    assert {"RoundTrip", "Imported"} <= names


def test_a_switch_missing_from_env_reads_as_its_settings_default(client, web_paths):
    web_paths["ENV_FILE"].write_text("AUDIOSCROBBLER_USER=me\nUSE_ANON_SEARCH=false\n", encoding="utf-8")
    body = client.get("/api/settings").get_json()
    assert body["DEDUPLICATE"] is True
    assert body["WEEKLY_ENABLED"] is True
    assert body["FORCE_IPV4"] is True
    assert body["USE_ANON_SEARCH"] is False
    assert body["HISTORY_DB_ENABLED"] is False
    assert body["PLAYLIST_NAME"] == ""


def test_every_switch_missing_from_env_reads_as_its_runtime_default(client, web_paths, monkeypatch):
    from src import config
    from web.services import dashboard, scheduler
    from web.services.env import BOOL_SETTINGS

    web_paths["ENV_FILE"].write_text("AUDIOSCROBBLER_USER=me\nAUDIOSCROBBLER_API_KEY=key\n", encoding="utf-8")
    for key in BOOL_SETTINGS:
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("AUDIOSCROBBLER_USER", "me")
    monkeypatch.setenv("AUDIOSCROBBLER_API_KEY", "key")
    monkeypatch.setattr(config, "load_dotenv", lambda *_args, **_kwargs: False)
    settings = config.Settings.from_env()
    scheduled = scheduler._parse_scheduler_settings()
    page = client.get("/").get_data(as_text=True)
    browser = json.loads(re.search(r"window\.__switchDefaults__ = (\{.*?\});", page).group(1))

    runtime = {key: getattr(settings, key.lower()) for key in BOOL_SETTINGS if hasattr(settings, key.lower())}
    runtime |= {
        "DISPLAY_TIPS": dashboard._display_tips_enabled(),
        "NOW_PLAYING_ENABLED": browser["NOW_PLAYING_ENABLED"],
        "USE_24_HOUR_CLOCK": browser["USE_24_HOUR_CLOCK"],
        "AUTO_SYNC_ENABLED": scheduled["enabled"],
        "AUTO_TAG_SYNC_ENABLED": scheduled["tag_sync_enabled"],
    }
    assert set(runtime) == BOOL_SETTINGS
    body = client.get("/api/settings").get_json()
    assert {key: body[key] for key in BOOL_SETTINGS} == runtime


def test_scrobbler_interval_inputs_take_their_limits_from_the_context(client, web_paths, monkeypatch):
    from web.services import dashboard

    web_paths["ENV_FILE"].write_text("AUDIOSCROBBLER_USER=me\nAUDIOSCROBBLER_API_KEY=key\n", encoding="utf-8")
    monkeypatch.setattr(dashboard, "SCROBBLER_INTERVALS", {"min": 3, "max": 45, "fastest": 4, "idle": 12})
    page = client.get("/").get_data(as_text=True)
    limits = {}
    for name in ("SCROBBLER_POLL_MINUTES", "SCROBBLER_IDLE_MINUTES"):
        tag = re.search(rf'<input type="number" id="{name}"[^>]*>', page).group(0)
        attributes = dict(re.findall(r'(\w+)="([^"]*)"', tag))
        limits[name] = [attributes["min"], attributes["max"], attributes["placeholder"]]
    assert limits == {"SCROBBLER_POLL_MINUTES": ["3", "45", "4"], "SCROBBLER_IDLE_MINUTES": ["3", "45", "12"]}
    assert "while it changes (3-45)" in page
    assert "up to 45)" in page


@pytest.mark.parametrize("force_ipv4", [True, False])
def test_now_playing_follows_force_ipv4(client, monkeypatch, force_ipv4):
    from src.config import Settings
    from src.sources import NowPlaying
    from web.routes import api
    from web.services import http
    from web.services import scrobbler as service

    sessions = []

    class Source:
        def now_playing(self):
            return NowPlaying("Artist", "Song", "Album")

    def build_source(_settings, session=None):
        sessions.append(session)
        return Source()

    monkeypatch.setattr(api, "load_settings", lambda: Settings(listenbrainz_user="me", force_ipv4=force_ipv4))
    monkeypatch.setattr(service, "build_source", build_source)
    body = client.get("/api/now-playing").get_json()
    assert (body["playing"], body["artist"], body["track"]) == (True, "Artist", "Song")
    assert sessions == [http.ipv4_session() if force_ipv4 else None]
