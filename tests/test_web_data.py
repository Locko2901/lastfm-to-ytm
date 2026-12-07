"""Unit tests for ``web.services.data`` - the web dashboard's data layer.

Covers the pure, file-backed data-shaping logic that powers the dashboard
panels, run against the hermetic ``web_paths`` / ``flask_app`` fixtures. See
the "What the web tests deliberately skip" section in ``docs/testing.md`` for
the full list of what is and isn't covered here, and why.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

import pytest

pytest.importorskip("flask")

from src.cache.search import SearchCache, SearchOverrides
from src.cache.tags import TagCache, TagOverrides
from src.sources.metadata import PROVIDER
from web.services import data


def _search_cache(web_paths) -> SearchCache:
    return SearchCache(str(web_paths["SEARCH_CACHE_FILE"]))


def _overrides(web_paths) -> SearchOverrides:
    return SearchOverrides(str(web_paths["OVERRIDES_FILE"]))


def _tag_cache(web_paths) -> TagCache:
    return TagCache(str(web_paths["TAG_CACHE_FILE"]))


def _tag_overrides(web_paths) -> TagOverrides:
    return TagOverrides(str(web_paths["TAG_OVERRIDES_FILE"]))


def test_get_cache_stats_counts_found_and_not_found(flask_app, web_paths):
    sc = _search_cache(web_paths)
    sc.set("Artist A", "Song A", "vidAAAAAAAA")
    sc.set("Artist B", "Song B", None)

    with flask_app.app_context():
        stats = data.get_cache_stats()

    assert stats == {"total": 2, "found": 1, "not_found": 1}


def test_get_not_found_tracks_sorted_desc_by_timestamp(flask_app, web_paths):
    now = datetime.now(UTC)
    older = (now - timedelta(hours=2)).isoformat()
    newer = now.isoformat()

    web_paths["SEARCH_CACHE_FILE"].write_text(
        json.dumps(
            {
                "a|old": {"artist": "A", "title": "old", "video_id": None, "timestamp": older},
                "b|new": {"artist": "B", "title": "new", "video_id": None, "timestamp": newer},
                "c|found": {"artist": "C", "title": "found", "video_id": "vidCCCCCCCC", "timestamp": newer},
            }
        )
    )

    with flask_app.app_context():
        result = data.get_not_found_tracks()

    assert [r["title"] for r in result] == ["new", "old"]


def test_get_cached_tracks_annotates_override_and_blacklist(flask_app, web_paths):
    sc = _search_cache(web_paths)
    sc.set("Artist A", "Song A", "vidAAAAAAAA", yt_title="Song A (Official)")
    sc.set("Artist B", "Song B", "vidBBBBBBBB")
    sc.set("Missing", "NoVid", None)

    ov = _overrides(web_paths)
    ov.set("Artist A", "Song A", "vidAAAAAAAA", reason="manual")
    ov.blacklist("Artist B", "Song B", reason="bad")

    with flask_app.app_context():
        tracks = {t["title"]: t for t in data.get_cached_tracks()}

    assert "NoVid" not in tracks
    assert tracks["Song A"]["has_override"] is True
    assert tracks["Song A"]["is_blacklisted"] is False
    assert tracks["Song B"]["has_override"] is False
    assert tracks["Song B"]["is_blacklisted"] is True


def test_get_overrides_data_splits_overrides_and_blacklist(flask_app, web_paths):
    ov = _overrides(web_paths)
    ov.set("Artist A", "Song A", "vidAAAAAAAA", reason="wrong version")
    ov.blacklist("Artist B", "Song B", reason="live only")

    with flask_app.app_context():
        overrides, blacklist = data.get_overrides_data()

    assert len(overrides) == 1
    assert overrides[0]["video_id"] == "vidAAAAAAAA"
    assert overrides[0]["reason"] == "wrong version"
    assert len(blacklist) == 1
    assert blacklist[0]["reason"] == "live only"


def test_load_run_log_missing_returns_empty(flask_app):
    with flask_app.app_context():
        log = data.load_run_log()

    assert log == {
        "mappings": [],
        "limit": 100,
        "timestamp": None,
        "total": 0,
        "resolved": 0,
        "in_playlist": 0,
    }


def test_load_run_log_enriches_from_cache_and_overrides(flask_app, web_paths):
    sc = _search_cache(web_paths)
    sc.set("Cached Artist", "Cached Song", "vidCACHEDXX", yt_title="Cached (Official)")

    ov = _overrides(web_paths)
    ov.set("Over Artist", "Over Song", "vidOVERRIDE0")

    run_log = {
        "timestamp": "2025-01-01T00:00:00",
        "total": 3,
        "mappings": [
            {"artist": "Cached Artist", "title": "Cached Song", "source": "cache"},
            {"artist": "Over Artist", "title": "Over Song", "source": "override"},
            {"artist": "Unknown", "title": "Pending", "source": "search"},  # not in cache -> pending_retry
        ],
    }
    web_paths["RUN_LOG_FILE"].write_text(json.dumps(run_log))

    with flask_app.app_context():
        result = data.load_run_log()

    by_title = {m["title"]: m for m in result["mappings"]}
    assert by_title["Cached Song"]["video_id"] == "vidCACHEDXX"
    assert by_title["Cached Song"]["yt_title"] == "Cached (Official)"
    assert by_title["Over Song"]["video_id"] == "vidOVERRIDE0"
    assert by_title["Pending"]["video_id"] is None
    assert by_title["Pending"]["pending_retry"] is True
    assert result["resolved"] == 2
    assert result["in_playlist"] == 3
    assert result["total"] == 3


def test_get_playlist_mappings_filters_and_annotates(flask_app, web_paths):
    sc = _search_cache(web_paths)
    sc.set("Cached Artist", "Cached Song", "vidCACHEDXX")

    ov = _overrides(web_paths)
    ov.set("Cached Artist", "Cached Song", "vidCACHEDXX")

    run_log = {
        "timestamp": "2025-01-01T00:00:00",
        "total": 2,
        "mappings": [
            {"artist": "Cached Artist", "title": "Cached Song", "source": "cache"},
            {"artist": "Nope", "title": "Unresolved", "source": "search"},
        ],
    }
    web_paths["RUN_LOG_FILE"].write_text(json.dumps(run_log))

    with flask_app.app_context():
        mappings, _run = data.get_playlist_mappings()

    titles = {m["title"] for m in mappings}
    assert "Cached Song" in titles
    resolved = next(m for m in mappings if m["title"] == "Cached Song")
    assert resolved["is_overridden"] is True
    assert resolved["ytm_url"] == "https://music.youtube.com/watch?v=vidCACHEDXX"


def test_failure_log_load_and_clear(flask_app, web_paths):
    with flask_app.app_context():
        assert data.load_failure_log() is None
        assert data.clear_failure_log() is False

    web_paths["FAILURE_LOG_FILE"].write_text(json.dumps({"error": "boom"}))

    with flask_app.app_context():
        assert data.load_failure_log() == {"error": "boom"}
        assert data.clear_failure_log() is True
        assert data.load_failure_log() is None


def test_get_playlist_links_main_and_weekly(flask_app, web_paths):
    cache_data = {
        "Recents (auto)": {"id": "MAINID"},
        "Recents week of 2025-01-06": {"id": "WK1"},
        "Recents week of 2025-01-13": {"id": "WK2"},
    }
    web_paths["PLAYLIST_CACHE_FILE"].write_text(json.dumps(cache_data))

    with flask_app.app_context():
        links = data.get_playlist_links()

    assert links["main_url"] == "https://music.youtube.com/playlist?list=MAINID"
    assert links["weekly_enabled"] is True
    assert links["weekly_url"] == "https://music.youtube.com/playlist?list=WK2"
    assert links["weekly_name"] == "Recents week of 2025-01-13"


def test_get_playlist_links_missing_cache(flask_app):
    with flask_app.app_context():
        links = data.get_playlist_links()

    assert links["main_url"] is None
    assert links["weekly_url"] is None


def test_get_setup_status_needs_setup_when_no_env(flask_app):
    with flask_app.app_context():
        status = data.get_setup_status()

    assert status["needs_setup"] is True
    assert status["has_env"] is False
    assert status["has_browser_json"] is False


def test_get_setup_status_with_user_config_and_browser(flask_app, web_paths):
    web_paths["ENV_FILE"].write_text("AUDIOSCROBBLER_USER=bob\n# a comment\n")
    web_paths["BROWSER_JSON_FILE"].write_text('{"cookie": "long-enough-value"}')

    with flask_app.app_context():
        status = data.get_setup_status()

    assert status["needs_setup"] is False
    assert status["has_env"] is True
    assert status["has_browser_json"] is True
    assert status["needs_auth"] is False


def test_env_has_user_config_ignores_auto_keys(web_paths):
    web_paths["ENV_FILE"].write_text("FLASK_SECRET_KEY=abc123\n")
    assert data._env_has_user_config(web_paths["ENV_FILE"]) is False

    web_paths["ENV_FILE"].write_text("FLASK_SECRET_KEY=abc\nAUDIOSCROBBLER_USER=bob\n")
    assert data._env_has_user_config(web_paths["ENV_FILE"]) is True

    web_paths["ENV_FILE"].write_text("export FLASK_SECRET_KEY=abc\n# LIMIT=5\n")
    assert data._env_has_user_config(web_paths["ENV_FILE"]) is False


def test_tag_cache_tracks_and_overrides(flask_app, web_paths):
    tc = _tag_cache(web_paths)
    tc.set("Rock Artist", "Rock Song", [{"name": "rock", "count": 80}, {"name": "rare", "count": 2}])

    to = _tag_overrides(web_paths)
    to.set("Pop Artist", "Pop Song", ["pop"], mode="replace", reason="fix")

    with flask_app.app_context():
        tracks = {t["title"]: t for t in data.get_tag_cache_tracks()}
        override_data = data.get_tag_overrides_data()
        tag_map = data.get_track_tags_map()
        suggestions = data.get_tag_suggestions()

    assert "rock" in tracks["Rock Song"]["source_tags"]
    assert tracks["Pop Song"]["has_override"] is True
    assert tracks["Pop Song"]["override_mode"] == "replace"

    assert len(override_data) == 1
    assert override_data[0]["mode"] == "replace"

    rock_key = "rock artist|rock song"
    assert tag_map[rock_key] == ["rock"]
    assert "rock" in suggestions
    assert "pop" in suggestions


def test_one_vote_musicbrainz_tags_show_in_every_tag_view(flask_app, web_paths):
    tc = _tag_cache(web_paths)
    tc.set("Niche", "One Vote", [{"name": "breakcore", "count": 1, "source": "track", "genre": True}], provider=PROVIDER)
    tc.set("Old", "Lastfm", [{"name": "rock", "count": 100}, {"name": "noise", "count": 5}])
    to = _tag_overrides(web_paths)
    to.set("Bare", "Replaced", ["jungle"], mode="replace")

    cfg = [{"name": "Breakcore", "tags": ["breakcore", "jungle"], "blacklist": []}]
    web_paths["CUSTOM_PLAYLISTS_FILE"].write_text(json.dumps({"playlists": cfg}))
    web_paths["PLAYLIST_CACHE_FILE"].write_text(json.dumps({"Breakcore": {"id": "PLID", "video_ids": ["vidNICHE0001", "vidBARE00001"]}}))
    sc = _search_cache(web_paths)
    sc.set("Niche", "One Vote", "vidNICHE0001")
    sc.set("Bare", "Replaced", "vidBARE00001")

    with flask_app.app_context():
        tracks = {t["title"]: t for t in data.get_tag_cache_tracks()}
        tag_map = data.get_track_tags_map()
        suggestions = data.get_tag_suggestions()
        preview = {t["title"]: t["tags"] for t in data.get_custom_playlist_tracks(0)}

    assert [t["name"] for t in tracks["One Vote"]["tags"]] == ["breakcore"]
    assert tag_map["niche|one vote"] == ["breakcore"]
    assert tag_map["bare|replaced"] == ["jungle"]
    assert {"breakcore", "jungle"} <= set(suggestions)
    assert preview == {"One Vote": ["breakcore"], "Replaced": ["jungle"]}
    # A 2.x entry keeps 2.x's rule (Last.fm weights) until a sync looks it up again.
    assert tracks["Lastfm"]["legacy"] is True
    assert tag_map["old|lastfm"] == ["rock"]
    assert "noise" not in suggestions


def test_custom_playlists_config_round_trip(flask_app, web_paths):
    payload = [
        {
            "name": "Chill",
            "description": "calm tracks",
            "tags": ["ambient", "chill"],
            "match": "any",
            "limit": 25,
            "blacklist": ["bad artist|bad song"],
            "backfill": True,
            "auto_sync": False,
        }
    ]

    with flask_app.app_context():
        data.save_custom_playlists_config(payload)

    assert web_paths["CUSTOM_PLAYLISTS_FILE"].exists()
    saved = json.loads(web_paths["CUSTOM_PLAYLISTS_FILE"].read_text())
    assert saved["playlists"][0]["name"] == "Chill"

    with flask_app.app_context():
        loaded = data.load_custom_playlists_config()

    assert len(loaded) == 1
    cfg = loaded[0]
    assert cfg["name"] == "Chill"
    assert cfg["tags"] == ["ambient", "chill"]
    assert cfg["auto_sync"] is False
    assert cfg["track_count"] == 0
    assert cfg["playlist_id"] is None


def test_get_custom_playlist_tracks_resolves_video_ids(flask_app, web_paths):
    cfg = [{"name": "Chill", "tags": ["chill"], "blacklist": []}]
    web_paths["CUSTOM_PLAYLISTS_FILE"].write_text(json.dumps({"playlists": cfg}))

    web_paths["PLAYLIST_CACHE_FILE"].write_text(json.dumps({"Chill": {"id": "PLID", "video_ids": ["vidCHILL0001"]}}))

    sc = _search_cache(web_paths)
    sc.set("Chill Artist", "Chill Song", "vidCHILL0001", yt_title="Chill (Official)")

    with flask_app.app_context():
        tracks = data.get_custom_playlist_tracks(0)

    assert len(tracks) == 1
    assert tracks[0]["artist"] == "Chill Artist"
    assert tracks[0]["video_id"] == "vidCHILL0001"
    assert tracks[0]["ytm_url"] == "https://music.youtube.com/watch?v=vidCHILL0001"


def test_get_custom_playlist_tracks_invalid_index(flask_app):
    with flask_app.app_context():
        assert data.get_custom_playlist_tracks(5) == []


def _export_tracks() -> list[dict[str, object]]:
    return [
        {"artist": "Boards of Canada", "title": "Roygbiv", "video_id": "vidROYGBIV01", "yt_title": "Roygbiv (Official)"},
        {"artist": "Aphex Twin", "title": "Xtal", "video_id": "vidXTAL00001", "yt_title": None},
    ]


def test_render_export_json_shape():
    from web.services.export import render_export

    body, mimetype, ext = render_export("My List", _export_tracks(), "json")
    assert mimetype == "application/json"
    assert ext == "json"
    payload = json.loads(body)
    assert payload["playlist"] == "My List"
    assert payload["track_count"] == 2
    assert payload["tracks"][0]["url"] == "https://music.youtube.com/watch?v=vidROYGBIV01"


def test_render_export_csv_has_header_and_rows():
    from web.services.export import render_export

    body, mimetype, ext = render_export("My List", _export_tracks(), "csv")
    assert mimetype == "text/csv"
    assert ext == "csv"
    lines = body.strip().splitlines()
    assert lines[0] == "artist,title,video_id,yt_title,url"
    assert "Boards of Canada" in lines[1]
    assert len(lines) == 3


def test_render_export_m3u_extinf_lines():
    from web.services.export import render_export

    body, mimetype, ext = render_export("My List", _export_tracks(), "m3u")
    assert mimetype == "audio/x-mpegurl"
    assert ext == "m3u8"
    assert body.startswith("#EXTM3U")
    assert "#PLAYLIST:My List" in body
    assert "#EXTINF:-1,Boards of Canada - Roygbiv" in body
    assert "https://music.youtube.com/watch?v=vidXTAL00001" in body


def test_render_export_unknown_format_returns_none():
    from web.services.export import render_export

    assert render_export("My List", _export_tracks(), "xml") is None


def test_render_export_custom_default_template():
    from web.services.export import render_export

    body, mimetype, ext = render_export("My List", _export_tracks(), "custom")
    assert mimetype == "text/plain; charset=utf-8"
    assert ext == "txt"
    lines = body.strip().splitlines()
    assert lines == ["Boards of Canada - Roygbiv", "Aphex Twin - Xtal"]


def test_render_export_custom_all_placeholders():
    from web.services.export import render_export

    template = "{index}/{count}: {artist} — {title} [{yt_title}] {video_id} {url} @{playlist}"
    body, _mimetype, _ext = render_export("My List", _export_tracks(), "custom", template)
    lines = body.strip().splitlines()
    assert lines[0] == ("1/2: Boards of Canada — Roygbiv [Roygbiv (Official)] vidROYGBIV01 https://music.youtube.com/watch?v=vidROYGBIV01 @My List")
    assert "[Xtal]" in lines[1]


def test_render_export_custom_leaves_unknown_and_literal_braces():
    from web.services.export import render_export

    body, _mimetype, _ext = render_export("My List", _export_tracks(), "custom", "{artist} {bogus} {{literal}}")
    first = body.splitlines()[0]
    assert first == "Boards of Canada {bogus} {{literal}}"


def test_render_export_custom_blank_template_uses_default():
    from web.services.export import render_export

    body, _mimetype, _ext = render_export("My List", _export_tracks(), "custom", "")
    assert body.splitlines()[0] == "Boards of Canada - Roygbiv"


def test_render_export_custom_extension_override():
    from web.services.export import render_export

    _body, _mimetype, ext = render_export("My List", _export_tracks(), "custom", "{title}", "  .MD! ")
    assert ext == "md"


def test_custom_output_error_flags_invalid_json():
    from web.services.export import custom_output_error

    assert custom_output_error("not json\nlines", "json") == "json"
    assert custom_output_error('{"ok": true}', "json") is None
    assert custom_output_error("anything at all", "txt") is None
    assert custom_output_error("a - b", "md") is None


def test_render_export_custom_json_array_is_valid():
    import json

    from web.services.export import custom_output_error, render_export

    body, _mimetype, ext = render_export(
        "My List",
        _export_tracks(),
        "custom",
        '  {"artist": "{artist}", "title": "{title}"}',
        "json",
        header="[\n",
        footer="\n]",
        separator=",\n",
    )
    assert ext == "json"
    assert custom_output_error(body, ext) is None
    parsed = json.loads(body)
    assert parsed == [
        {"artist": "Boards of Canada", "title": "Roygbiv"},
        {"artist": "Aphex Twin", "title": "Xtal"},
    ]


def test_sanitize_export_format_keeps_wrapper_when_non_default():
    from web.services.export import sanitize_export_format

    fmt = sanitize_export_format({"name": "Arr", "template": "{artist}", "extension": "json", "header": "[", "footer": "]", "separator": ","})
    assert fmt == {"name": "Arr", "template": "{artist}", "extension": "json", "header": "[", "footer": "]", "separator": ","}


def test_sanitize_export_format_drops_default_wrapper():
    from web.services.export import sanitize_export_format

    fmt = sanitize_export_format({"name": "Plain", "template": "{artist}", "extension": "txt", "separator": "\n"})
    assert fmt == {"name": "Plain", "template": "{artist}", "extension": "txt"}


def test_default_export_formats_includes_json_array():
    from web.services.export import DEFAULT_EXPORT_FORMATS

    assert any(f["name"] == "JSON array" and f["extension"] == "json" for f in DEFAULT_EXPORT_FORMATS)


def test_sanitize_export_formats_dedupes_and_drops_invalid():
    from web.services.export import sanitize_export_formats

    result = sanitize_export_formats(
        [
            {"name": "A", "template": "{artist}", "extension": "txt"},
            {"name": "a", "template": "{title}", "extension": "md"},
            {"name": "", "template": "x"},
            "not-a-dict",
        ]
    )
    assert [f["name"] for f in result] == ["A"]
    assert result[0]["extension"] == "txt"


def test_load_export_formats_config_seeds_defaults(flask_app):
    from web.services import data

    with flask_app.app_context():
        formats = data.load_export_formats_config()
    assert len(formats) >= 1
    assert all({"name", "template", "extension"} <= set(f) for f in formats)


def test_save_and_reload_export_formats_config(flask_app):
    from web.services import data

    with flask_app.app_context():
        saved = data.save_export_formats_config([{"name": "Custom", "template": "{url}", "extension": "m3u8"}])
        assert saved == [{"name": "Custom", "template": "{url}", "extension": "m3u8"}]
        assert data.load_export_formats_config() == saved


def test_load_export_formats_config_migrates_legacy_file(flask_app, web_paths):
    import json

    from web.services import data
    from web.services.export import EXPORT_FORMATS_SEED_VERSION

    web_paths["EXPORT_FORMATS_FILE"].write_text(
        json.dumps({"formats": [{"name": "Artist - Title", "template": "{artist} - {title}", "extension": "txt"}]})
    )

    with flask_app.app_context():
        loaded = data.load_export_formats_config()

    names = {f["name"] for f in loaded}
    assert {"JSON lines", "JSON array"} <= names
    on_disk = json.loads(web_paths["EXPORT_FORMATS_FILE"].read_text())
    assert on_disk["_seed_version"] == EXPORT_FORMATS_SEED_VERSION


def test_load_export_formats_config_respects_current_seed_version(flask_app, web_paths):
    import json

    from web.services import data
    from web.services.export import EXPORT_FORMATS_SEED_VERSION

    web_paths["EXPORT_FORMATS_FILE"].write_text(
        json.dumps({"_seed_version": EXPORT_FORMATS_SEED_VERSION, "formats": [{"name": "Only", "template": "{artist}", "extension": "txt"}]})
    )

    with flask_app.app_context():
        loaded = data.load_export_formats_config()

    assert [f["name"] for f in loaded] == ["Only"]


def test_get_discovery_seed_options_from_search_cache(flask_app, web_paths, monkeypatch):
    monkeypatch.setattr(data, "get_local_scrobble_db", lambda: None)
    sc = _search_cache(web_paths)
    sc.set("Boards of Canada", "Roygbiv", "vidROYGBIV01")
    sc.set("Aphex Twin", "Xtal", "vidXTAL00001")
    sc.set("Aphex Twin", "Windowlicker", "vidWINDOW001")

    with flask_app.app_context():
        options = data.get_discovery_seed_options()

    assert options["source"] == "search_cache"
    assert options["artists"] == ["Aphex Twin", "Boards of Canada"]
    track_pairs = {(t["artist"], t["title"]) for t in options["tracks"]}
    assert ("Boards of Canada", "Roygbiv") in track_pairs
    assert ("Aphex Twin", "Xtal") in track_pairs
    assert len(options["tracks"]) == 3


def test_get_discovery_seed_options_from_local_db(flask_app, monkeypatch):
    class _FakeDB:
        def get_scoring_rows(self, min_plays=1):  # noqa: ARG002
            return [
                ("Radiohead", "Idioteque", "Kid A", 50, 0, 0),
                ("Radiohead", "Everything In Its Right Place", "Kid A", 30, 0, 0),
                ("Aphex Twin", "Xtal", "SAW 85-92", 20, 0, 0),
            ]

    monkeypatch.setattr(data, "get_local_scrobble_db", _FakeDB)

    with flask_app.app_context():
        options = data.get_discovery_seed_options()

    assert options["source"] == "local_db"
    assert options["artists"] == ["Radiohead", "Aphex Twin"]
    assert options["tracks"][0] == {"artist": "Radiohead", "title": "Idioteque"}
    assert len(options["tracks"]) == 3


def test_the_dashboard_template_gets_every_context_field_and_the_scrobbler_intervals():
    from dataclasses import fields

    from web.services.dashboard import SCROBBLER_INTERVALS, DashboardContext

    values = {f.name: object() for f in fields(DashboardContext)}
    assert DashboardContext(**values).to_template_context() == {**values, "scrobbler_intervals": SCROBBLER_INTERVALS}
