"""Tests for ``resolve_tags_for_tracks`` (cache-first, batched lookups, override modes)."""

from __future__ import annotations

from src.cache.tags import TagCache, TagOverrides
from src.listens import Scrobble
from src.sources.metadata import PROVIDER
from src.tags.resolver import resolve_tags_for_tracks


class FakeMetadata:
    """Stands in for ``Metadata``: answers tags by (artist, title) and records the batches asked."""

    def __init__(self, answers=None):
        self.answers = answers or {}
        self.batches: list[list[tuple[str, str]]] = []

    def tags(self, tracks):
        self.batches.append(list(tracks))
        return {t: self.answers.get(t) for t in tracks}


def _scrobble(artist: str, track: str) -> Scrobble:
    return Scrobble(artist=artist, track=track, album="Album", ts=0)


def _tag_cache(tmp_path) -> TagCache:
    return TagCache(str(tmp_path / ".tag_cache.json"))


def _tag_overrides(tmp_path) -> TagOverrides:
    return TagOverrides(str(tmp_path / "tag_overrides.json"))


def test_cache_hit_skips_the_lookup(tmp_path):
    cache = _tag_cache(tmp_path)
    cache.set("Artist", "Title", [{"name": "rock", "count": 5}], provider=PROVIDER)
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
    assert cache.get("Artist", "Title", provider=PROVIDER)[0]["name"] == "breakcore"


def test_lookups_populate_the_cache_and_tell_no_tags_from_not_found(tmp_path):
    cache = _tag_cache(tmp_path)
    meta = FakeMetadata({("A", "Tagged"): [{"name": "pop", "count": 8}], ("A", "Bare"): []})

    result = resolve_tags_for_tracks([_scrobble("A", "Tagged"), _scrobble("A", "Bare"), _scrobble("A", "Unknown")], cache, meta)

    assert result[("a", "tagged")] == [{"name": "pop", "count": 8}]
    assert result[("a", "bare")] == []
    assert result[("a", "unknown")] == []
    entries = {e["title"]: e for _k, e in cache.items()}
    assert (entries["Bare"]["found"], entries["Unknown"]["found"]) == (True, False)
    assert {e["provider"] for e in entries.values()} == {PROVIDER}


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
