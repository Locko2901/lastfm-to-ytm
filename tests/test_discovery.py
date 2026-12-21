from dataclasses import dataclass

from src.config import CustomPlaylistConfig
from src.listens import Scrobble
from src.tags import discovery


@dataclass
class _StubSettings:
    discovery_rediscover_days: int = 0


class FakeMetadata:
    """Stands in for ``Metadata``: similar tracks per seed track, similar artists' tracks per seed artist."""

    def __init__(self, similar_tracks=None, similar_artist_tracks=None):
        self._tracks = similar_tracks or (lambda *_a: [])
        self._artists = similar_artist_tracks or (lambda *_a: [])

    def similar_tracks(self, artist, track, limit=40):
        return self._tracks(artist, track, limit)

    def similar_artist_tracks(self, artist, similar_artists=6, tracks_per_artist=6):
        return self._artists(artist, similar_artists, tracks_per_artist)


def _scrobble(artist, track, ts=0):
    return Scrobble(artist=artist, track=track, album="", ts=ts)


def test_discovery_tracks_seed_excludes_scrobbled_and_ranks(monkeypatch):
    recents = [
        _scrobble("Seed Artist", "Seed Song"),
        _scrobble("Seed Artist", "Seed Song"),  # most played -> top seed
        _scrobble("Other", "Old Favorite"),
    ]

    def fake_similar_tracks(artist, track, limit):
        # Only the most-played seed returns candidates; other seeds return nothing.
        if (artist, track) != ("Seed Artist", "Seed Song"):
            return []
        return [
            {"artist": "New Band", "track": "Fresh Track", "match": 0.9},
            {"artist": "Other", "track": "Old Favorite", "match": 0.8},  # already scrobbled -> excluded
            {"artist": "Second Band", "track": "Another New", "match": 0.4},
        ]

    meta = FakeMetadata(similar_tracks=fake_similar_tracks)

    config = CustomPlaylistConfig(name="Discover", kind="discovery", discovery_seed="tracks", limit=10)
    candidates = discovery.generate_discovery_candidates(config, recents, _StubSettings(), meta)

    keys = [(c.artist, c.track) for c in candidates]
    assert ("Other", "Old Favorite") not in keys
    assert keys[0] == ("New Band", "Fresh Track")
    assert ("Second Band", "Another New") in keys


def test_discovery_tracks_seed_respects_blacklists(monkeypatch):
    recents = [_scrobble("Seed Artist", "Seed Song")]

    def fake_similar_tracks(artist, track, limit):
        return [
            {"artist": "Blocked Artist", "track": "X", "match": 0.9},
            {"artist": "Band", "track": "Blocked Track", "match": 0.8},
            {"artist": "Band", "track": "Allowed", "match": 0.7},
        ]

    meta = FakeMetadata(similar_tracks=fake_similar_tracks)

    config = CustomPlaylistConfig(
        name="Discover",
        kind="discovery",
        discovery_seed="tracks",
        limit=10,
        blacklist=frozenset({"band|blocked track"}),
        blacklist_artists=frozenset({"blocked artist"}),
    )
    candidates = discovery.generate_discovery_candidates(config, recents, _StubSettings(), meta)

    keys = [(c.artist, c.track) for c in candidates]
    assert keys == [("Band", "Allowed")]


def test_discovery_artists_seed_pulls_top_tracks_of_similar_artists(monkeypatch):
    recents = [_scrobble("Top Artist", "Song A"), _scrobble("Top Artist", "Song B")]

    def fake_similar_artist_tracks(artist, similar_artists, tracks_per_artist):
        assert artist == "Top Artist"
        return [
            {"artist": "Similar One", "track": "Their Hit", "match": 0.9},
            {"artist": "Top Artist", "track": "Own Song", "match": 1.0},  # the user's own seed: skipped
        ]

    meta = FakeMetadata(similar_artist_tracks=fake_similar_artist_tracks)

    config = CustomPlaylistConfig(name="Discover", kind="discovery", discovery_seed="artists", limit=10)
    candidates = discovery.generate_discovery_candidates(config, recents, _StubSettings(), meta)

    keys = [(c.artist, c.track) for c in candidates]
    assert keys == [("Similar One", "Their Hit")]


def test_discovery_manual_track_seeds_override_auto(monkeypatch):
    recents = [_scrobble("Auto Seed", "Auto Song"), _scrobble("Auto Seed", "Auto Song")]
    seen = []

    def fake_similar_tracks(artist, track, limit):
        seen.append((artist, track))
        return [{"artist": "New Band", "track": "Fresh", "match": 0.9}]

    meta = FakeMetadata(similar_tracks=fake_similar_tracks)

    config = CustomPlaylistConfig(
        name="Discover",
        kind="discovery",
        discovery_seed="tracks",
        discovery_seed_auto=False,
        discovery_seed_tracks=(("Manual Artist", "Manual Song"),),
        limit=10,
    )
    candidates = discovery.generate_discovery_candidates(config, recents, _StubSettings(), meta)

    assert seen == [("Manual Artist", "Manual Song")]
    assert [(c.artist, c.track) for c in candidates] == [("New Band", "Fresh")]


def test_discovery_manual_artist_seeds_override_auto(monkeypatch):
    recents = [_scrobble("Auto Seed", "Auto Song")]
    seen = []

    def fake_similar_artist_tracks(artist, similar_artists, tracks_per_artist):
        seen.append(artist)
        return [{"artist": "Similar One", "track": "Their Hit", "match": 0.9}]

    meta = FakeMetadata(similar_artist_tracks=fake_similar_artist_tracks)

    config = CustomPlaylistConfig(
        name="Discover",
        kind="discovery",
        discovery_seed="artists",
        discovery_seed_auto=False,
        discovery_seed_artists=("Manual Artist",),
        limit=10,
    )
    candidates = discovery.generate_discovery_candidates(config, recents, _StubSettings(), meta)

    assert seen == ["Manual Artist"]
    assert [(c.artist, c.track) for c in candidates] == [("Similar One", "Their Hit")]


def test_discovery_rediscover_window_allows_old_favorites(monkeypatch):
    now = 1_000_000_000
    recents = [
        _scrobble("Seed Artist", "Seed Song", ts=now),
        _scrobble("Recent", "Recent Play", ts=now),
        _scrobble("Old", "Old Favorite", ts=now - 60 * 86400),  # 60 days ago -> eligible
    ]

    def fake_similar_tracks(artist, track, limit):
        return [
            {"artist": "Recent", "track": "Recent Play", "match": 0.9},
            {"artist": "Old", "track": "Old Favorite", "match": 0.8},
        ]

    meta = FakeMetadata(similar_tracks=fake_similar_tracks)
    monkeypatch.setattr(discovery.time, "time", lambda: now)

    config = CustomPlaylistConfig(name="Discover", kind="discovery", discovery_seed="tracks", limit=10)
    settings = _StubSettings(discovery_rediscover_days=30)
    candidates = discovery.generate_discovery_candidates(config, recents, settings, meta)

    keys = [(c.artist, c.track) for c in candidates]
    assert ("Recent", "Recent Play") not in keys
    assert ("Old", "Old Favorite") in keys


def test_discovery_exclude_scrobbled_off_keeps_heard_tracks(monkeypatch):
    recents = [
        _scrobble("Seed Artist", "Seed Song"),
        _scrobble("Heard Band", "Heard Song"),  # already scrobbled
    ]

    def fake_similar_tracks(artist, track, limit):
        return [
            {"artist": "Heard Band", "track": "Heard Song", "match": 0.9},
            {"artist": "New Band", "track": "Fresh", "match": 0.5},
        ]

    meta = FakeMetadata(similar_tracks=fake_similar_tracks)

    config = CustomPlaylistConfig(
        name="Discover",
        kind="discovery",
        discovery_seed="tracks",
        discovery_exclude_scrobbled=False,
        limit=10,
    )
    candidates = discovery.generate_discovery_candidates(config, recents, _StubSettings(), meta)

    keys = [(c.artist, c.track) for c in candidates]
    # With exclusion off, the already-scrobbled track stays in the pool.
    assert ("Heard Band", "Heard Song") in keys
    assert ("New Band", "Fresh") in keys


def test_discovery_empty_response_returns_empty_with_warning(monkeypatch, caplog):
    recents = [_scrobble("Obscure Artist", "Obscure Song")]

    def fake_similar_tracks(artist, track, limit):
        # ListenBrainz has nothing similar for these obscure seeds.
        return []

    meta = FakeMetadata(similar_tracks=fake_similar_tracks)

    config = CustomPlaylistConfig(name="Discover", kind="discovery", discovery_seed="tracks", limit=10)
    with caplog.at_level("WARNING"):
        candidates = discovery.generate_discovery_candidates(config, recents, _StubSettings(), meta)

    assert candidates == []
    assert any("no similar tracks" in r.message.lower() for r in caplog.records)


def test_discovery_all_filtered_out_reports_distinct_warning(monkeypatch, caplog):
    recents = [_scrobble("Seed Artist", "Seed Song")]

    def fake_similar_tracks(artist, track, limit):
        # ListenBrainz returns results, but every one is already scrobbled.
        return [{"artist": "Seed Artist", "track": "Seed Song", "match": 0.9}]

    meta = FakeMetadata(similar_tracks=fake_similar_tracks)

    config = CustomPlaylistConfig(name="Discover", kind="discovery", discovery_seed="tracks", limit=10)
    with caplog.at_level("WARNING"):
        candidates = discovery.generate_discovery_candidates(config, recents, _StubSettings(), meta)

    assert candidates == []
    assert any("filtered out" in r.message.lower() for r in caplog.records)
