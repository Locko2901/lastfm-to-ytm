"""The track key the caches and config files store as text stays byte for byte what it was."""

from __future__ import annotations

import json

from src.cache import split_track_id_key, track_id, track_id_key
from src.cache.search import SearchCache, SearchOverrides
from src.cache.tags import TagCache, TagOverrides

PAIRS = [
    ("SEWERSLVT", "Pretty Cvnt"),
    ("R\u00f6yksopp", "\u00c5lesund"),
    ("\u0130stanbul", "\u1e9eIG"),
    ("A|B", "C | D"),
    ("  Spaced  ", "Title  "),
    ("\u30a4\u30a2 / IA", "I wish"),
    ("\u01c4", "\u01c5"),
]
# What f"{artist.lower()}|{title.lower()}" stored before the helper, spelled out.
STORED = [
    "sewerslvt|pretty cvnt",
    "r\u00f6yksopp|\u00e5lesund",
    "i\u0307stanbul|\u00dfig",
    "a|b|c | d",
    "  spaced  |title  ",
    "\u30a4\u30a2 / ia|i wish",
    "\u01c6|\u01c6",
]


def test_the_key_is_what_the_caches_always_stored():
    assert [track_id_key(a, t) for a, t in PAIRS] == STORED
    assert [track_id_key(a, t) for a, t in PAIRS] == [f"{a.lower()}|{t.lower()}" for a, t in PAIRS]
    assert [track_id(a, t) for a, t in PAIRS] == [(a.lower(), t.lower()) for a, t in PAIRS]


def test_every_cache_and_config_writes_the_same_keys(tmp_path):
    search, tags = SearchCache(str(tmp_path / "search.json")), TagCache(str(tmp_path / "tags.json"))
    search_overrides, tag_overrides = SearchOverrides(str(tmp_path / "so.json")), TagOverrides(str(tmp_path / "to.json"))
    for artist, title in PAIRS:
        search.set(artist, title, "vid0000000001")
        tags.set(artist, title, [{"name": "rock", "count": 1}])
        search_overrides.set(artist, title, "vid0000000002")
        search_overrides.blacklist(artist, title)
        tag_overrides.set(artist, title, ["rock"])
    assert list(json.loads((tmp_path / "search.json").read_text())) == STORED
    assert list(json.loads((tmp_path / "tags.json").read_text())) == STORED
    written = json.loads((tmp_path / "so.json").read_text())
    assert (list(written["_overrides"]), list(written["_blacklist"])) == (STORED, STORED)
    assert list(json.loads((tmp_path / "to.json").read_text())["_overrides"]) == STORED


def test_files_written_before_still_hit(tmp_path):
    stamp = "2099-01-01T00:00:00+00:00"
    old_tags = {
        k: {"artist": a, "title": t, "tags": [{"name": "x", "count": 1}], "timestamp": stamp} for k, (a, t) in zip(STORED, PAIRS, strict=True)
    }
    (tmp_path / "tags.json").write_text(json.dumps(old_tags))
    (tmp_path / "so.json").write_text(
        json.dumps({"_overrides": {k: {"video_id": "vid0000000002"} for k in STORED}, "_blacklist": {k: {} for k in STORED}})
    )
    (tmp_path / "to.json").write_text(json.dumps({"_overrides": {k: {"tags": ["rock"], "mode": "replace"} for k in STORED}}))
    tags = TagCache(str(tmp_path / "tags.json"))
    search_overrides = SearchOverrides(str(tmp_path / "so.json"))
    tag_overrides = TagOverrides(str(tmp_path / "to.json"))
    for artist, title in PAIRS:
        assert tags.get(artist, title) == [{"name": "x", "count": 1}]
        assert search_overrides.get(artist, title) == "vid0000000002"
        assert search_overrides.is_blacklisted(artist, title)
        assert tag_overrides.get(artist, title) is not None


def test_a_key_splits_back_at_its_first_bar():
    assert split_track_id_key("daft punk|one more time") == ("daft punk", "one more time")
    assert split_track_id_key("a|b|c | d") == ("a", "b|c | d")
    assert split_track_id_key("|title") == ("", "title")
    assert split_track_id_key("no bar") is None


def test_the_web_reads_a_key_without_a_bar_as_all_artist():
    from web.services.data import _parse_artist_title_from_key

    assert _parse_artist_title_from_key("a|b|c") == ("a", "b|c")
    assert _parse_artist_title_from_key("no bar") == ("no bar", "")


def test_the_run_log_entry_of_a_track_is_found_by_its_track_id(tmp_path, monkeypatch):
    from web.routes import api
    from web.services import data

    entry = {"artist": "R\u00f6yksopp", "title": "\u00c5lesund", "source": "search"}
    log_file = tmp_path / ".last_run_log.json"
    log_file.write_text(json.dumps({"mappings": [{"artist": "Other", "title": "Song"}, entry]}))
    monkeypatch.setattr(data, "RUN_LOG_FILE", log_file)

    assert api._get_run_log_entry("R\u00d6YKSOPP", "\u00e5lesund") == entry
    assert api._get_run_log_entry("R\u00f6yksopp", "Other") is None
