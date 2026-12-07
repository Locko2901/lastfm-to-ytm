"""Tags and similar tracks from ListenBrainz and MusicBrainz, against fakes."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

import pytest

from src.sources.base import SourceError
from src.sources.http import JsonResponse, Pacer
from src.sources.metadata import (
    ARTIST,
    LOOKUP_VERSION,
    TRACK,
    MbidCache,
    Metadata,
    MusicBrainzSearch,
    Recording,
    TrackTags,
    cleaned_query,
    select_tags,
    tags_of,
)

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
        return JsonResponse(*answer)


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


def test_the_search_waits_five_seconds_times_the_try_and_a_long_retry_after_holds_the_next_search():
    clock = {"t": 0.0}
    sleeps, sent_at = [], []

    def sleep(seconds):
        sleeps.append(seconds)
        clock["t"] += seconds

    answers = [(503, None, {}), (503, None, {}), (503, None, {"Retry-After": "90"}), (200, {"artists": []}, {})]

    def transport(_url, _params):
        sent_at.append(clock["t"])
        return JsonResponse(*answers.pop(0))

    mb = MusicBrainzSearch(transport=transport, pacer=Pacer(0.0, clock=lambda: clock["t"], sleep=sleep), sleep=sleep, max_retries=4)
    assert mb.artist("Name") is None
    assert sent_at == [0.0, 5.0, 15.0, 105.0]


def test_the_second_search_asks_for_the_cleaned_title_by_the_first_artist():
    found = {"id": "pd", "title": "Parallel Dimension", "score": 100, "artist-credit": credit("Robopup", "Mezha"), "releases": [1]}
    mb, transport = search((200, {"recordings": []}, {}), (200, {"recordings": [found]}, {}))
    assert mb.recording("robopup and mezha", "Parallel Dimension (feat. Mezha)") == Recording("pd", ("id-Robopup", "id-Mezha"))
    queries = [c[1]["query"] for c in transport.calls]
    assert queries == [
        'recording:"Parallel Dimension \\(feat. Mezha\\)" AND artist:"robopup and mezha"',
        'recording:"parallel dimension" AND artist:"robopup"',
    ]


def test_the_second_search_still_needs_the_same_track():
    live = {"id": "live", "title": "Song (Live)", "score": 100, "artist-credit": credit("Artist"), "releases": [1]}
    mb, transport = search((200, {"recordings": []}, {}), (200, {"recordings": [live]}, {}))
    assert mb.recording("Artist and Guest", "Song") is None
    assert len(transport.calls) == 2


def test_no_second_search_when_it_would_ask_the_same():
    mb, transport = search((200, {"recordings": []}, {}))
    assert mb.recording("Artist", "Song") is None
    assert len(transport.calls) == 1
    assert cleaned_query("Artist", "Song!") is None
    assert cleaned_query("Mykoll", "Mykoll - What Am I Doing Wrong") == ("Mykoll", "what am i doing wrong")
    assert cleaned_query("Igorrr & Ruby My Dear", "Barbecue") == ("Igorrr", "barbecue")
    assert cleaned_query("eternityz and deity", "I Don't Care") == ("eternityz", "i don't care")
    assert cleaned_query("イア / IA", "I wish to have a happy end") == ("イア", "i wish to have a happy end")
    assert cleaned_query("Igorrr", "Igorrr & Ruby My Dear - Barbecue") == ("Igorrr", "barbecue")
    assert cleaned_query("RubyChan's Nightcore", "Nightcore - BROKEN (AViVA & The Tech Thieves)") == ("RubyChan's Nightcore", "nightcore - broken")


def test_a_namesake_with_a_short_name_or_a_low_score_is_not_picked():
    namesakes = [
        {"id": "short", "name": "Rory", "score": 100},
        {"id": "longer", "name": "Rory in early 20s and Friends", "score": 95, "aliases": [{"name": "Rory"}]},
        {"id": "low", "name": "Rory in early 20s", "score": 80},
    ]
    mb, _ = search((200, {"artists": namesakes}, {}))
    assert mb.artist("Rory in early 20s") is None
    mb, _ = search((200, {"artists": [*namesakes, {"id": "right", "name": "Rory In Early 20s", "score": 90}]}, {}))
    assert mb.artist("Rory in early 20s") == "right"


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


def test_track_tags_come_first_and_the_artist_tags_join_them():
    meta = {
        "tag": {
            "recording": [],
            "release_group": [{"tag": "hyperpop", "count": 2}],
            "artist": [{"tag": "pop", "count": 9}, {"tag": "hyperpop", "count": 3}, {"tag": "breakcore", "count": 1}],
        }
    }
    assert [(t["name"], t["source"]) for t in tags_of(meta, 0.1)] == [("hyperpop", TRACK), ("pop", ARTIST), ("breakcore", ARTIST)]
    assert [(t["name"], t["source"]) for t in tags_of(meta, 0.2)] == [("hyperpop", TRACK), ("pop", ARTIST)]
    meta["tag"]["release_group"] = []
    assert [(t["name"], t["source"]) for t in tags_of(meta, 0.2)] == [("pop", ARTIST), ("hyperpop", ARTIST)]
    assert tags_of({}, 0.1) == []


def test_the_mbid_cache_remembers_matches_longer_than_misses(tmp_path):
    cache = MbidCache(str(tmp_path / "mbid.json"))
    cache.store("recording", ["A", "Song"], "m1", ["a1"])
    cache.store("recording", ["A", "Missing"], None)
    cache.save()
    again = MbidCache(str(tmp_path / "mbid.json"))
    assert again.lookup("recording", "a", "SONG") == (
        True,
        {"mbid": "m1", "artists": ["a1"], "at": again._cache["recording:a|song"]["at"], "version": LOOKUP_VERSION},
    )
    assert again.lookup("recording", "A", "Missing")[0]
    old = (datetime.now(UTC) - timedelta(days=8)).isoformat()
    data = json.loads((tmp_path / "mbid.json").read_text())
    data["recording:a|missing"]["at"] = old
    data["recording:a|song"]["at"] = old
    (tmp_path / "mbid.json").write_text(json.dumps(data))
    again = MbidCache(str(tmp_path / "mbid.json"))
    assert not again.lookup("recording", "A", "Missing")[0]
    assert again.lookup("recording", "A", "Song")[0]


def test_misses_and_artists_from_before_the_lookup_version_are_searched_again(tmp_path):
    path = tmp_path / "mbid.json"
    old = datetime.now(UTC).isoformat()
    entries = {
        "recording:a|old miss": {"mbid": "", "artists": [], "at": old},
        "recording:a|old match": {"mbid": "m1", "artists": [], "at": old},
        "artist:old artist": {"mbid": "a1", "artists": [], "at": old},
    }
    path.write_text(json.dumps(entries))
    cache = MbidCache(str(path))
    assert not cache.lookup("recording", "A", "Old miss")[0]
    assert cache.lookup("recording", "A", "Old match")[0]
    assert not cache.lookup("artist", "Old artist")[0]
    cache.store("recording", ["A", "Old miss"], None)
    assert cache.lookup("recording", "A", "Old miss") == (True, cache._cache["recording:a|old miss"])


def test_mbid_cache_keys_stay_what_is_on_disk(tmp_path):
    at = datetime.now(UTC).isoformat()
    on_disk = {
        "recording:r\u00f6yksopp|\u00e5lesund": {"mbid": "rec1", "artists": [], "at": at, "version": LOOKUP_VERSION},
        "artist:spaced name": {"mbid": "art1", "artists": [], "at": at, "version": LOOKUP_VERSION},
        "recording:a|b|c | d": {"mbid": "rec2", "artists": [], "at": at, "version": LOOKUP_VERSION},
    }
    (tmp_path / "mbid.json").write_text(json.dumps(on_disk), encoding="utf-8")
    cache = MbidCache(str(tmp_path / "mbid.json"))
    assert cache.lookup("recording", " R\u00f6yksopp ", "\u00c5lesund  ")[1]["mbid"] == "rec1"
    assert cache.lookup("artist", "  Spaced Name ")[1]["mbid"] == "art1"
    assert cache.lookup("recording", "A|B", "C | D")[1]["mbid"] == "rec2"
    cache.store("recording", ["  New  ", " Song "], None)
    assert "recording:new|song" in cache._cache


def test_tag_links_go_where_the_cache_knows_the_track_or_its_artist(tmp_path):
    cache = MbidCache(str(tmp_path / "mbid.json"))
    cache.store("recording", ["Known", "Song"], "rec1", ["art1", "art2"])
    cache.store("recording", ["Lost", "Song"], None)
    cache.store("artist", ["Lost"], "art9")
    cache.store("recording", ["Nobody Knows", "Song"], None)
    cache.store("artist", ["Nobody Knows"], None)
    assert cache.tag_links("known", "SONG") == {
        "artist": "https://musicbrainz.org/artist/art1/tags",
        "track": "https://musicbrainz.org/recording/rec1/tags",
    }
    assert cache.tag_links("Lost", "Song") == {"artist": "https://musicbrainz.org/artist/art9/tags"}
    assert cache.tag_links("Nobody Knows", "Song") == {"search": "https://musicbrainz.org/search?query=Nobody+Knows&type=artist&method=indexed"}
    assert cache.tag_links("Never Looked Up", "Song") == {"search": "https://musicbrainz.org/search?query=Never+Looked+Up&type=artist&method=indexed"}


class FakeLB:
    def __init__(self, token="TOKEN"):
        self.token = token
        self.lookups = []
        self.lookup_answer = {}
        self.recording_meta = {}
        self.artist_meta = {}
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
        known = self.recording_meta if entity == "recording" else self.artist_meta
        return {m: known[m] for m in mbids if m in known}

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


def test_the_mapper_is_asked_in_batches_of_its_lookup_size(tmp_path, monkeypatch):
    import src.sources.metadata as metadata_module

    monkeypatch.setattr(metadata_module, "LOOKUP_BATCH_SIZE", 2)
    meta, lb, _ = metadata(tmp_path)
    meta.recordings([("A", f"Song {i}") for i in range(5)])
    assert [len(batch) for batch in lb.lookups] == [2, 2, 1]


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
    assert tags[("A", "One")] == TrackTags(True, [{"name": "breakcore", "count": 2, "source": TRACK, "genre": True}])
    assert tags[("A", "Two")] == TrackTags(True, [])
    assert tags[("A", "Three")] == TrackTags(False, [])


def test_tracks_musicbrainz_does_not_know_take_their_artists_tags(tmp_path):
    lb = FakeLB(token="")
    artist_tags = [{"tag": "breakcore", "count": 30, "genre_mbid": "g"}, {"tag": "x", "count": 1}]
    lb.artist_meta = {"a1": {"artist_mbid": "a1", "tag": {"artist": artist_tags}}}
    meta, lb, mb = metadata(tmp_path, lb, FakeMB(artists={"Known": "a1"}))
    tags = meta.tags([("Known", "One"), ("Known", "Two"), ("Nobody", "Three")])
    breakcore = [{"name": "breakcore", "count": 30, "source": ARTIST, "genre": True}]
    assert tags == {
        ("Known", "One"): TrackTags(False, breakcore),
        ("Known", "Two"): TrackTags(False, breakcore),
        ("Nobody", "Three"): TrackTags(False, []),
    }
    assert [c for c in mb.calls if isinstance(c, str)] == ["Known", "Nobody"]
    assert ("artist", ["a1"], "tag") in lb.metadata_calls
    meta.tags([("Known", "Four")])
    assert [c for c in mb.calls if isinstance(c, str)] == ["Known", "Nobody"]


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
