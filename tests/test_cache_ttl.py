"""The one TTL rule of the caches: ``older_than`` and the caches that use it."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

import pytest

from src.cache import JSONCache, older_than
from src.cache.search import NOT_FOUND, SearchCache
from src.cache.tags import TagCache
from src.sources.metadata import LOOKUP_VERSION, MbidCache


def _iso(days_ago: float, *, naive: bool = False) -> str:
    at = datetime.now(UTC) - timedelta(days=days_ago)
    return (at.replace(tzinfo=None) if naive else at).isoformat()


def test_older_than_compares_the_stamp_with_the_age_limit():
    assert older_than(_iso(10), 7)
    assert not older_than(_iso(3), 7)


@pytest.mark.parametrize("stamp", [None, "", 1_700_000_000])
def test_a_missing_stamp_is_expired(stamp):
    assert older_than(stamp, 7)
    assert older_than(stamp, 0)


def test_an_unparseable_stamp_is_expired():
    assert older_than("yesterday", 7)
    assert older_than("yesterday", 0)


def test_a_naive_stamp_is_read_as_utc():
    assert older_than(_iso(10, naive=True), 7)
    assert not older_than(_iso(3, naive=True), 7)


def test_no_age_limit_keeps_any_real_stamp():
    assert not older_than(_iso(10_000), 0)
    assert not older_than(_iso(10_000), -1)


def test_drop_where_deletes_matching_entries_and_saves(tmp_path):
    path = tmp_path / ".cache.json"
    cache = JSONCache(str(path))
    cache._cache = {"a": {"n": 1}, "b": {"n": 2}, "c": {"n": 3}}

    assert cache._drop_where(lambda e: e["n"] > 1) == 2
    assert json.loads(path.read_text()) == {"a": {"n": 1}}
    assert cache._drop_where(lambda e: e["n"] > 1) == 0


def _write(path, entries):
    path.write_text(json.dumps(entries))
    return str(path)


def test_the_search_cache_applies_the_rule_at_the_edges(tmp_path):
    path = _write(
        tmp_path / ".search_cache.json",
        {
            "a|missing": {"artist": "A", "title": "Missing", "video_id": "v1"},
            "a|garbled": {"artist": "A", "title": "Garbled", "video_id": "v2", "timestamp": "last week"},
            "a|naive old": {"artist": "A", "title": "Naive old", "video_id": "v3", "timestamp": _iso(40, naive=True)},
            "a|naive fresh": {"artist": "A", "title": "Naive fresh", "video_id": "v4", "timestamp": _iso(1, naive=True)},
            "a|naive miss": {"artist": "A", "title": "Naive miss", "video_id": None, "timestamp": _iso(1, naive=True)},
        },
    )

    cache = SearchCache(path, ttl_days=30, notfound_ttl_days=7)

    assert sorted(k for k, _ in cache.items()) == ["a|naive fresh", "a|naive miss"]
    assert cache.get("A", "Naive fresh") == "v4"
    assert cache.get("A", "Naive miss") == NOT_FOUND


def test_the_tag_cache_applies_the_rule_at_the_edges(tmp_path):
    tags = [{"name": "rock", "count": 3}]
    path = _write(
        tmp_path / ".tag_cache.json",
        {
            "a|missing": {"artist": "A", "title": "Missing", "tags": tags},
            "a|garbled": {"artist": "A", "title": "Garbled", "tags": tags, "timestamp": "last week"},
            "a|naive old": {"artist": "A", "title": "Naive old", "tags": tags, "timestamp": _iso(100, naive=True)},
            "a|naive fresh": {"artist": "A", "title": "Naive fresh", "tags": tags, "timestamp": _iso(1, naive=True)},
        },
    )

    cache = TagCache(path, ttl_days=90)

    assert [k for k, _ in cache.items()] == ["a|naive fresh"]
    assert cache.get("A", "Naive fresh") == tags


def test_the_mbid_cache_applies_the_rule_at_the_edges(tmp_path):
    entry = {"mbid": "m1", "artists": [], "version": LOOKUP_VERSION}
    path = _write(
        tmp_path / "mbid.json",
        {
            "recording:a|missing": entry,
            "recording:a|garbled": {**entry, "at": "last week"},
            "recording:a|naive": {**entry, "at": _iso(1, naive=True)},
        },
    )

    cache = MbidCache(path)

    assert not cache.lookup("recording", "A", "Missing")[0]
    assert not cache.lookup("recording", "A", "Garbled")[0]
    assert cache.lookup("recording", "A", "Naive")[0]
