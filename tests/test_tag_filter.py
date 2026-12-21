import logging

from src.cache.tags import TagCache, TagOverrides
from src.config import CustomPlaylistConfig
from src.listens import Scrobble
from src.sources.metadata import LOOKUP_VERSION, PROVIDER
from src.tags.filter import blacklisted, filter_tracks_by_artists, filter_tracks_by_tags
from src.tags.resolver import resolve_tags_for_tracks


def _track(artist, title):
    return Scrobble(artist=artist, track=title, album="", ts=0)


def _blacklists(tracks=(), artists=()):
    return CustomPlaylistConfig(name="Mix", blacklist=frozenset(tracks), blacklist_artists=frozenset(artists))


def _tag_map(**entries):
    out = {}
    for key, tags in entries.items():
        artist, title = key.split("|")
        out[(artist.lower(), title.lower())] = [{"name": n, "count": c} for n, c in tags]
    return out


def test_filter_any_match():
    tracks = [_track("A", "Rock Song"), _track("B", "Pop Song")]
    tag_map = _tag_map(**{"A|Rock Song": [("rock", 100)], "B|Pop Song": [("pop", 100)]})
    result = filter_tracks_by_tags(tracks, tag_map, {"rock"}, match="any")
    assert [t.track for t in result] == ["Rock Song"]


def test_filter_all_match_requires_every_tag():
    tracks = [_track("A", "Both"), _track("B", "OnlyRock")]
    tag_map = _tag_map(**{"A|Both": [("rock", 100), ("electronic", 100)], "B|OnlyRock": [("rock", 100)]})
    result = filter_tracks_by_tags(tracks, tag_map, {"rock", "electronic"}, match="all")
    assert [t.track for t in result] == ["Both"]


def test_filter_one_vote_musicbrainz_tag_matches():
    # MusicBrainz counts are votes, and niche tracks have one or two: TAG_MIN_COUNT was
    # applied at lookup as a share of the top tag's votes, so the filter keeps every tag.
    tracks = [_track("A", "Niche"), _track("B", "Other")]
    tag_map = {
        ("a", "niche"): [{"name": "breakcore", "count": 1, "source": "track", "genre": True}],
        ("b", "other"): [{"name": "ambient", "count": 1, "source": "track", "genre": True}],
    }
    result = filter_tracks_by_tags(tracks, tag_map, {"breakcore", "jungle"}, match="any")
    assert [t.track for t in result] == ["Niche"]


def test_filter_skips_blacklisted():
    tracks = [_track("A", "Rock Song")]
    tag_map = _tag_map(**{"A|Rock Song": [("rock", 100)]})
    result = filter_tracks_by_tags(tracks, tag_map, {"rock"}, match="any", config=_blacklists(tracks={"a|rock song"}))
    assert result == []


def test_filter_skips_blacklisted_artists():
    tracks = [_track("A", "Rock Song"), _track("B", "Other Rock")]
    tag_map = _tag_map(**{"A|Rock Song": [("rock", 100)], "B|Other Rock": [("rock", 100)]})
    result = filter_tracks_by_tags(tracks, tag_map, {"rock"}, match="any", config=_blacklists(artists={"a"}))
    assert [t.track for t in result] == ["Other Rock"]


def test_filter_skips_tracks_without_tags():
    tracks = [_track("A", "Untagged")]
    result = filter_tracks_by_tags(tracks, {}, {"rock"}, match="any")
    assert result == []


def test_filter_case_insensitive_keys_and_tags():
    tracks = [_track("Artist", "Song")]
    tag_map = _tag_map(**{"Artist|Song": [("ROCK", 100)]})
    result = filter_tracks_by_tags(tracks, tag_map, {"rock"}, match="any")
    assert len(result) == 1


def test_filter_empty_tracks():
    assert filter_tracks_by_tags([], {}, {"rock"}) == []


def test_filter_by_artists_matches_case_insensitive():
    tracks = [_track("Radiohead", "Creep"), _track("Other", "Song")]
    result = filter_tracks_by_artists(tracks, {"radiohead"})
    assert [t.track for t in result] == ["Creep"]


def test_filter_by_artists_multiple():
    tracks = [_track("A", "1"), _track("B", "2"), _track("C", "3")]
    result = filter_tracks_by_artists(tracks, {"a", "c"})
    assert [t.track for t in result] == ["1", "3"]


def test_filter_by_artists_respects_blacklists():
    tracks = [_track("A", "Keep"), _track("A", "Drop"), _track("B", "Banned")]
    result = filter_tracks_by_artists(
        tracks,
        {"a", "b"},
        config=_blacklists(tracks={"a|drop"}, artists={"b"}),
    )
    assert [t.track for t in result] == ["Keep"]


def test_filter_by_artists_empty():
    assert filter_tracks_by_artists([], {"a"}) == []


def test_cached_one_vote_tags_and_overrides_match_a_tag_playlist(tmp_path):
    cache = TagCache(str(tmp_path / "tags.json"))
    cache.set("Niche", "One Vote", [{"name": "breakcore", "count": 1, "source": "track", "genre": True}], provider=PROVIDER, version=LOOKUP_VERSION)
    cache.set("Plain", "Added", [{"name": "ambient", "count": 3, "source": "track", "genre": True}], provider=PROVIDER, version=LOOKUP_VERSION)
    cache.set("Other", "Song", [{"name": "ambient", "count": 1, "source": "artist", "genre": True}], provider=PROVIDER, version=LOOKUP_VERSION)
    overrides = TagOverrides(str(tmp_path / "overrides.json"))
    overrides.set("Bare", "Replaced", ["breakcore"], mode="replace")
    overrides.set("Plain", "Added", ["jungle"], mode="add")

    class NoLookups:
        def tags(self, pairs):
            raise AssertionError(f"unexpected lookup of {pairs}")

    tracks = [_track("Niche", "One Vote"), _track("Bare", "Replaced"), _track("Plain", "Added"), _track("Other", "Song")]
    tag_map = resolve_tags_for_tracks(tracks, cache, NoLookups(), tag_overrides=overrides)

    result = filter_tracks_by_tags(tracks, tag_map, {"breakcore", "jungle"}, match="any")
    assert [t.track for t in result] == ["One Vote", "Replaced", "Added"]


def test_blacklisted_by_artist_or_track_whatever_the_case(caplog):
    config = _blacklists(tracks={"a|drop"}, artists={"banned"})
    with caplog.at_level(logging.DEBUG, logger="src.tags.filter"):
        assert blacklisted("BANNED", "Any", config)
        assert blacklisted("a", "DROP", config)
        assert not blacklisted("A", "Keep", config)
    assert [r.getMessage() for r in caplog.records] == [
        "Per-playlist artist blacklisted: BANNED - Any",
        "Per-playlist blacklisted: a - DROP",
    ]
