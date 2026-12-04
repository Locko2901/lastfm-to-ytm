"""Tests for ``resolve_tags_for_tracks`` (cache-first, batched lookups, override modes)."""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

from src.cache.tags import TagCache, TagOverrides
from src.listens import Scrobble
from src.sources.metadata import LOOKUP_VERSION, PROVIDER, TrackTags, current_entry
from src.tags.resolver import resolve_tags_for_tracks


class FakeMetadata:
    """Stands in for ``Metadata``: answers tags by (artist, title) (a list: found; missing: not found) and records the batches asked."""

    def __init__(self, answers=None, on_track=None):
        self.answers = answers or {}
        self.batches: list[list[tuple[str, str]]] = []
        self.on_track = on_track

    def tags(self, tracks, progress=None):
        self.batches.append(list(tracks))
        for _track in tracks:
            if self.on_track:
                self.on_track()
            if progress:
                progress()
        return {t: TrackTags(t in self.answers, self.answers.get(t) or []) for t in tracks}


def _scrobble(artist: str, track: str) -> Scrobble:
    return Scrobble(artist=artist, track=track, album="Album", ts=0)


def _tag_cache(tmp_path) -> TagCache:
    return TagCache(str(tmp_path / ".tag_cache.json"))


def _tag_overrides(tmp_path) -> TagOverrides:
    return TagOverrides(str(tmp_path / "tag_overrides.json"))


def test_cache_hit_skips_the_lookup(tmp_path):
    cache = _tag_cache(tmp_path)
    cache.set("Artist", "Title", [{"name": "rock", "count": 5}], provider=PROVIDER, version=LOOKUP_VERSION)
    meta = FakeMetadata()

    result = resolve_tags_for_tracks([_scrobble("Artist", "Title")], cache, meta)

    assert result[("artist", "title")] == [{"name": "rock", "count": 5}]
    assert meta.batches == []


def test_tags_of_another_provider_are_looked_up_again(tmp_path):
    cache = _tag_cache(tmp_path)
    cache.set("Artist", "Title", [{"name": "lastfm tag", "count": 100}])
    meta = FakeMetadata({("Artist", "Title"): [{"name": "breakcore", "count": 3, "source": "track", "genre": True}]})

    result = resolve_tags_for_tracks([_scrobble("Artist", "Title")], cache, meta)

    assert [t["name"] for t in result[("artist", "title")]] == ["breakcore"]
    assert meta.batches == [[("Artist", "Title")]]
    assert cache.get("Artist", "Title", current=current_entry)[0]["name"] == "breakcore"


def test_lookups_populate_the_cache_and_tell_no_tags_from_not_found(tmp_path):
    cache = _tag_cache(tmp_path)
    meta = FakeMetadata({("A", "Tagged"): [{"name": "pop", "count": 8}], ("A", "Bare"): []})

    result = resolve_tags_for_tracks([_scrobble("A", "Tagged"), _scrobble("A", "Bare"), _scrobble("A", "Unknown")], cache, meta)

    assert result[("a", "tagged")] == [{"name": "pop", "count": 8}]
    assert result[("a", "bare")] == []
    assert result[("a", "unknown")] == []
    entries = {e["title"]: e for _k, e in cache.items()}
    assert (entries["Bare"]["found"], entries["Unknown"]["found"]) == (True, False)
    assert {(e["provider"], e["version"]) for e in entries.values()} == {(PROVIDER, LOOKUP_VERSION)}


def test_duplicate_tracks_are_looked_up_once_and_batches_are_bounded(tmp_path):
    cache = _tag_cache(tmp_path)
    meta = FakeMetadata()
    tracks = [_scrobble("Artist", "Title"), _scrobble("artist", "title")] + [_scrobble("B", f"T{i}") for i in range(5)]

    resolve_tags_for_tracks(tracks, cache, meta, batch_size=4)

    assert [len(b) for b in meta.batches] == [4, 2]


def test_override_replace_mode_skips_the_lookup(tmp_path):
    cache = _tag_cache(tmp_path)
    overrides = _tag_overrides(tmp_path)
    overrides.set("Artist", "Title", ["metal"], mode="replace")
    meta = FakeMetadata()

    result = resolve_tags_for_tracks([_scrobble("Artist", "Title")], cache, meta, tag_overrides=overrides)

    assert [t["name"] for t in result[("artist", "title")]] == ["metal"]
    assert meta.batches == []


def test_override_add_mode_merges_with_the_looked_up_tags(tmp_path):
    cache = _tag_cache(tmp_path)
    overrides = _tag_overrides(tmp_path)
    overrides.set("Artist", "Title", ["custom"], mode="add")
    meta = FakeMetadata({("Artist", "Title"): [{"name": "rock", "count": 9}]})

    result = resolve_tags_for_tracks([_scrobble("Artist", "Title")], cache, meta, tag_overrides=overrides)

    names = [t["name"] for t in result[("artist", "title")]]
    assert "custom" in names
    assert "rock" in names


def _progress(caplog) -> list[str]:
    return [r.getMessage().split(": ", 1)[1].split(" ", 1)[0] for r in caplog.records if r.getMessage().startswith("Tag progress")]


def test_progress_is_logged_every_25_tracks_and_at_the_end(tmp_path, caplog):
    tracks = [_scrobble("Artist", f"Title {i}") for i in range(60)]
    with caplog.at_level(logging.INFO, logger="src.tags.resolver"):
        resolve_tags_for_tracks(tracks, _tag_cache(tmp_path), FakeMetadata(), clock=lambda: 0.0)
    assert _progress(caplog) == ["25/60", "50/60", "60/60"]


def test_progress_is_logged_every_10_seconds_when_the_lookup_is_slow(tmp_path, caplog):
    now = [0.0]

    def four_seconds_a_track() -> None:
        now[0] += 4.0

    tracks = [_scrobble("Artist", f"Title {i}") for i in range(7)]
    with caplog.at_level(logging.INFO, logger="src.tags.resolver"):
        resolve_tags_for_tracks(tracks, _tag_cache(tmp_path), FakeMetadata(on_track=four_seconds_a_track), clock=lambda: now[0])
    assert _progress(caplog) == ["3/7", "6/7", "7/7"]


def _age(cache: TagCache, artist: str, title: str, days: int) -> None:
    cache._cache[cache._make_key(artist, title)]["timestamp"] = (datetime.now(UTC) - timedelta(days=days)).isoformat()


def test_tracks_musicbrainz_did_not_know_are_looked_up_again_after_seven_days(tmp_path):
    cache = _tag_cache(tmp_path)
    for title in ("Missed long ago", "Missed lately"):
        cache.set("A", title, [], provider=PROVIDER, found=False, version=LOOKUP_VERSION)
    cache.set("A", "Found long ago", [{"name": "pop", "count": 2}], provider=PROVIDER, found=True, version=LOOKUP_VERSION)
    _age(cache, "A", "Missed long ago", 8)
    _age(cache, "A", "Missed lately", 6)
    _age(cache, "A", "Found long ago", 8)
    meta = FakeMetadata({("A", "Missed long ago"): [{"name": "breakcore", "count": 1}]})

    result = resolve_tags_for_tracks([_scrobble("A", t) for t in ("Missed long ago", "Missed lately", "Found long ago")], cache, meta)

    assert meta.batches == [[("A", "Missed long ago")]]
    assert result[("a", "missed long ago")] == [{"name": "breakcore", "count": 1}]
    assert cache.get_entry("A", "Missed long ago")["found"] is True


def test_entries_from_before_the_lookup_version_pick_up_the_new_rule(tmp_path):
    cache = _tag_cache(tmp_path)
    cache.set("A", "Old shape", [{"name": "pop", "count": 2, "source": "track"}], provider=PROVIDER, found=True)
    cache.set("A", "Old miss", [], provider=PROVIDER, found=False)
    meta = FakeMetadata({("A", "Old shape"): [{"name": "pop", "count": 2, "source": "track"}, {"name": "breakcore", "count": 1, "source": "artist"}]})

    result = resolve_tags_for_tracks([_scrobble("A", "Old shape"), _scrobble("A", "Old miss")], cache, meta)

    assert meta.batches == [[("A", "Old shape"), ("A", "Old miss")]]
    assert [t["name"] for t in result[("a", "old shape")]] == ["pop", "breakcore"]
    assert {e["version"] for _k, e in cache.items()} == {LOOKUP_VERSION}
    resolve_tags_for_tracks([_scrobble("A", "Old shape"), _scrobble("A", "Old miss")], cache, meta)
    assert len(meta.batches) == 1
