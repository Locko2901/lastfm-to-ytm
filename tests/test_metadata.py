"""Tags and similar tracks from ListenBrainz and MusicBrainz, against fakes."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

import pytest

from src.sources.base import SourceError
from src.sources.http import Pacer
from src.sources.metadata import ARTIST, TRACK, MbidCache, Metadata, MusicBrainzSearch, Recording, select_tags, tags_of

pytestmark = pytest.mark.usefixtures("no_network")


def credit(*names):
    return [{"name": n, "joinphrase": "", "artist": {"id": f"id-{n}", "name": n}} for n in names]


class MbTransport:
    def __init__(self, *answers):
        self.answers = list(answers)
        self.calls = []

    def __call__(self, url, params):
        self.calls.append((url, dict(params)))
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


def search(*answers, sleeps=None):
    sleeps = sleeps if sleeps is not None else []
    pacer = Pacer(0.0, clock=lambda: 0.0, sleep=sleeps.append)
    transport = MbTransport(*answers)
    return MusicBrainzSearch(transport=transport, pacer=pacer, sleep=sleeps.append), transport


def test_the_search_takes_the_same_track_on_most_releases():
    recordings = [
        {"id": "remix", "title": "Song (VIP Remix)", "score": 100, "artist-credit": credit("Artist"), "releases": [1, 2, 3]},
        {"id": "other", "title": "Song", "score": 100, "artist-credit": credit("Someone Else"), "releases": [1, 2, 3]},
        {"id": "single", "title": "Song", "score": 100, "artist-credit": credit("Artist"), "releases": [1]},
        {"id": "album", "title": "Song", "score": 95, "artist-credit": credit("Artist", "Guest"), "releases": [1, 2]},
    ]
    mb, transport = search((200, {"recordings": recordings}, {}))
    found = mb.recording("Artist", "Song (feat. Guest)")
    assert found == Recording("album", ("id-Artist", "id-Guest"))
    assert 'recording:"Song \\(feat. Guest\\)"' in transport.calls[0][1]["query"]


def test_the_search_finds_nothing_without_the_same_track():
    mb, _ = search((200, {"recordings": [{"id": "x", "title": "Song (Live)", "artist-credit": credit("Artist")}]}, {}))
    assert mb.recording("Artist", "Song") is None


def test_the_search_retries_when_musicbrainz_is_busy_and_gives_up_on_a_bad_request():
    sleeps = []
    mb, transport = search((503, None, {"Retry-After": "4"}), (200, {"artists": [{"id": "a1", "name": "Röyksopp", "score": 100}]}, {}), sleeps=sleeps)
    assert mb.artist("Royksopp") == "a1"
    assert 4.0 in sleeps
    assert len(transport.calls) == 2
    mb, _ = search((400, None, {}))
    with pytest.raises(SourceError):
        mb.artist("x")


def test_the_search_says_at_info_when_it_waits_for_musicbrainz(caplog):
    import requests

    mb, _ = search((503, None, {}), requests.ConnectionError("refused"), (200, {"artists": []}, {}))
    with caplog.at_level("INFO", logger="src.sources.metadata"):
        assert mb.artist("Name") is None
    waits = [r.getMessage() for r in caplog.records if r.levelname == "INFO"]
    assert waits == ["MusicBrainz is busy (HTTP 503), waiting 5 s", "MusicBrainz did not answer (network error: refused), waiting 10 s"]


def test_an_artist_needs_a_good_score_and_its_own_name():
    mb, _ = search((200, {"artists": [{"id": "low", "name": "Name", "score": 50}, {"id": "other", "name": "Other Name", "score": 100}]}, {}))
    assert mb.artist("Name") is None


def test_tags_keep_a_share_of_the_top_votes_and_mark_genres():
    groups = [
        [{"tag": "Breakcore", "count": 6, "genre_mbid": "g1"}, {"tag": "ph_3_stars", "count": 1}],
        [{"tag": "breakcore", "count": 2}, {"tag": "jungle", "count": 3, "genre_mbid": "g2"}],
    ]
    tags = select_tags(groups, TRACK, 0.2)
    assert tags == [
        {"name": "breakcore", "count": 8, "source": TRACK, "genre": True},
        {"name": "jungle", "count": 3, "source": TRACK, "genre": True},
    ]
    assert [t["name"] for t in select_tags(groups, TRACK, 0.0)] == ["breakcore", "jungle", "ph_3_stars"]


def test_track_tags_come_first_and_artist_tags_stand_in():
    meta = {"tag": {"recording": [], "release_group": [{"tag": "hyperpop", "count": 2}], "artist": [{"tag": "pop", "count": 9}]}}
    assert [(t["name"], t["source"]) for t in tags_of(meta, 0.1)] == [("hyperpop", TRACK)]
    meta["tag"]["release_group"] = []
    assert [(t["name"], t["source"]) for t in tags_of(meta, 0.1)] == [("pop", ARTIST)]
    assert tags_of({}, 0.1) == []


def test_the_mbid_cache_remembers_matches_longer_than_misses(tmp_path):
    cache = MbidCache(str(tmp_path / "mbid.json"))
    cache.store("recording", ["A", "Song"], "m1", ["a1"])
    cache.store("recording", ["A", "Missing"], None)
    cache.save()
    again = MbidCache(str(tmp_path / "mbid.json"))
    assert again.lookup("recording", "a", "SONG") == (True, {"mbid": "m1", "artists": ["a1"], "at": again._cache["recording:a|song"]["at"]})
    assert again.lookup("recording", "A", "Missing")[0]
    old = (datetime.now(UTC) - timedelta(days=8)).isoformat()
    data = json.loads((tmp_path / "mbid.json").read_text())
    data["recording:a|missing"]["at"] = old
    data["recording:a|song"]["at"] = old
    (tmp_path / "mbid.json").write_text(json.dumps(data))
    again = MbidCache(str(tmp_path / "mbid.json"))
    assert not again.lookup("recording", "A", "Missing")[0]
    assert again.lookup("recording", "A", "Song")[0]


class FakeLB:
    def __init__(self, token="TOKEN"):
        self.token = token
        self.lookups = []
        self.lookup_answer = {}
        self.recording_meta = {}
        self.metadata_calls = []
        self.radio = {}
        self.similar = []
        self.fail = None

    def lookup_recordings(self, items):
        self.lookups.append(list(items))
        if self.fail:
            raise self.fail
        return [self.lookup_answer.get(i, {}) for i in items]

    def metadata(self, entity, mbids, inc="tag artist"):
        self.metadata_calls.append((entity, list(mbids), inc))
        return {m: self.recording_meta[m] for m in mbids if m in self.recording_meta} if entity == "recording" else {}

    def radio_artist(self, mbid, *, similar_artists, recordings_per_artist):  # noqa: ARG002
        return self.radio

    def labs_similar_recordings(self, mbid, algorithm):  # noqa: ARG002
        return self.similar


class FakeMB:
    def __init__(self, recordings=None, artists=None):
        self.recordings = recordings or {}
        self.artists = artists or {}
        self.calls = []

    def recording(self, artist, title):
        self.calls.append((artist, title))
        return self.recordings.get((artist, title))

    def artist(self, name):
        self.calls.append(name)
        return self.artists.get(name)


def metadata(tmp_path, lb=None, mb=None):
    lb = lb or FakeLB()
    mb = mb or FakeMB()
    return Metadata(lb, mb, MbidCache(str(tmp_path / "mbid.json")), labs=lb, min_share=0.1), lb, mb


def test_recordings_use_the_listenbrainz_mapper_then_the_search_and_cache_both(tmp_path):
    lb = FakeLB()
    lb.lookup_answer = {
        ("A", "Song"): {"recording_mbid": "m1", "recording_name": "Song", "artist_credit_name": "A", "artist_mbids": ["a1"]},
        ("B", "Wrong"): {"recording_mbid": "m9", "recording_name": "Something Else", "artist_credit_name": "B"},
    }
    mb = FakeMB(recordings={("B", "Wrong"): Recording("m2")})
    meta, lb, mb = metadata(tmp_path, lb, mb)
    found = meta.recordings([("A", "Song"), ("B", "Wrong"), ("C", "Nothing")])
    assert found == {("A", "Song"): Recording("m1", ("a1",)), ("B", "Wrong"): Recording("m2"), ("C", "Nothing"): None}
    assert mb.calls == [("B", "Wrong"), ("C", "Nothing")]
    meta.recordings([("A", "Song"), ("C", "Nothing")])
    assert len(lb.lookups) == 1
    assert mb.calls == [("B", "Wrong"), ("C", "Nothing")]


def test_without_a_token_only_the_search_is_used(tmp_path):
    meta, lb, _mb = metadata(tmp_path, FakeLB(token=""), FakeMB(recordings={("A", "Song"): Recording("m1")}))
    assert meta.recordings([("A", "Song")]) == {("A", "Song"): Recording("m1")}
    assert lb.lookups == []


def test_a_failing_mapper_falls_back_to_the_search(tmp_path):
    lb = FakeLB()
    lb.fail = SourceError("503")
    meta, _, _mb = metadata(tmp_path, lb, FakeMB(recordings={("A", "Song"): Recording("m1")}))
    assert meta.recordings([("A", "Song")])[("A", "Song")] == Recording("m1")


def test_tags_tell_not_found_from_no_tags(tmp_path):
    lb = FakeLB(token="")
    lb.recording_meta = {"m1": {"tag": {"recording": [{"tag": "breakcore", "count": 2, "genre_mbid": "g"}]}}, "m2": {"tag": {}}}
    meta, _, _ = metadata(tmp_path, lb, FakeMB(recordings={("A", "One"): Recording("m1"), ("A", "Two"): Recording("m2")}))
    tags = meta.tags([("A", "One"), ("A", "Two"), ("A", "Three")])
    assert [t["name"] for t in tags[("A", "One")]] == ["breakcore"]
    assert tags[("A", "Two")] == []
    assert tags[("A", "Three")] is None


def test_similar_tracks_are_scaled_to_the_best_score(tmp_path):
    lb = FakeLB(token="")
    lb.similar = [
        {"recording_name": "X", "artist_credit_name": "Band", "score": 200},
        {"recording_name": "Y", "artist_credit_name": "Other", "score": 50},
        {"recording_name": "", "artist_credit_name": "Nameless", "score": 10},
    ]
    meta, _, _ = metadata(tmp_path, lb, FakeMB(recordings={("A", "Seed"): Recording("m1")}))
    assert meta.similar_tracks("A", "Seed") == [{"artist": "Band", "track": "X", "match": 1.0}, {"artist": "Other", "track": "Y", "match": 0.25}]
    assert meta.similar_tracks("A", "Unknown") == []


def test_similar_tracks_fall_back_to_the_artist_radio(tmp_path):
    lb = FakeLB(token="")
    lb.radio = {"s1": [{"recording_mbid": "r1"}]}
    lb.recording_meta = {"r1": {"recording": {"name": "One"}, "artist": {"name": "First", "artists": [{"artist_mbid": "s1"}]}}}
    meta, _, _ = metadata(tmp_path, lb, FakeMB(recordings={("Seed", "Song"): Recording("m1")}, artists={"Seed": "seed"}))
    assert [(t["artist"], t["track"]) for t in meta.similar_tracks("Seed", "Song")] == [("First", "One")]


def test_similar_artist_tracks_leave_the_seed_out_and_rank_by_order(tmp_path):
    lb = FakeLB(token="")
    lb.radio = {
        "seed": [{"recording_mbid": "own"}],
        "s1": [{"recording_mbid": "r1"}, {"recording_mbid": "r2"}],
        "s2": [{"recording_mbid": "r3"}],
    }
    lb.recording_meta = {
        "r1": {"recording": {"name": "One"}, "artist": {"name": "First"}},
        "r2": {"recording": {"name": "Two"}, "artist": {"name": "First"}},
        "r3": {"recording": {"name": "Three"}, "artist": {"name": "Second"}},
        "own": {"recording": {"name": "Own"}, "artist": {"name": "Seed"}},
        "r4": {"recording": {"name": "Feat"}, "artist": {"name": "Second feat. Seed", "artists": [{"artist_mbid": "s2"}, {"artist_mbid": "seed"}]}},
    }
    lb.radio["s2"].append({"recording_mbid": "r4"})
    meta, _, mb = metadata(tmp_path, lb, FakeMB(artists={"Seed": "seed"}))
    tracks = meta.similar_artist_tracks("Seed", 2, 2)
    assert [(t["artist"], t["track"]) for t in tracks] == [("First", "One"), ("First", "Two"), ("Second", "Three")]
    assert tracks[0]["match"] > tracks[2]["match"]
    meta.similar_artist_tracks("Seed", 2, 2)
    assert mb.calls == ["Seed"]
    assert meta.similar_artist_tracks("Nobody") == []
