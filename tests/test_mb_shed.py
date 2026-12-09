"""MusicBrainz shedding searches: they stop for the run, and the tracks left keep their known tags until the next run.

The fake MusicBrainz answers a shed search as MusicBrainz answered most searches on 2026-12-04: HTTP 503 with
``Retry-After: 1``, ``X-RateLimit-Zone: search`` and ``X-RateLimit-Who: search-shed``; or the same from the global zone.
"""

from __future__ import annotations

import dataclasses
import json
import logging

import pytest
import requests

import src.tags.sync as tag_sync
from src.cache.playlist import PlaylistCache
from src.cache.search import SearchCache, SearchOverrides
from src.cache.tags import TagCache, TagOverrides
from src.config import Settings
from src.context import RuntimeContext
from src.listens import Scrobble
from src.sources.base import SourceError
from src.sources.http import JsonResponse, Pacer
from src.sources.listenbrainz import ListenBrainzClient
from src.sources.metadata import PROVIDER, MbidCache, Metadata, MusicBrainzSearch, SearchesStopped, current_entry
from src.tags.resolver import resolve_tags_for_tracks

pytestmark = pytest.mark.usefixtures("no_network")

SHED = (503, None, {"Retry-After": "1", "X-RateLimit-Zone": "search", "X-RateLimit-Who": "search-shed"})
SHED_GLOBAL = (503, None, {"Retry-After": "1", "X-RateLimit-Zone": "global", "X-RateLimit-Who": "global"})
NOTHING = (200, {"artists": [], "recordings": []}, {})
BREAKCORE = {"tag": "breakcore", "count": 3, "genre_mbid": "g1"}


class FakeMusicBrainz:
    """A MusicBrainz transport: each search is answered by ``answer(query)`` (an answer, or an exception to raise)."""

    def __init__(self, answer):
        self.answer = answer
        self.queries: list[str] = []

    def __call__(self, url, params):  # noqa: ARG002
        self.queries.append(params["query"])
        answer = self.answer(params["query"])
        if isinstance(answer, Exception):
            raise answer
        return JsonResponse(*answer)


def in_order(*answers):
    """A fake MusicBrainz that gives ``answers`` one after the other."""
    queue = list(answers)
    return FakeMusicBrainz(lambda _query: queue.pop(0))


def shedding_but(found):
    """A fake MusicBrainz that sheds every search but the recording searches for the titles in ``found`` ({title: mbid})."""

    def answer(query):
        for title, mbid in found.items():
            if query.startswith(f'recording:"{title}"'):
                artist = query.split('artist:"', 1)[1].rstrip('"')
                credit = [{"name": artist, "artist": {"id": f"id-{artist}", "name": artist}}]
                return 200, {"recordings": [{"id": mbid, "title": title, "score": 100, "artist-credit": credit, "releases": [1]}]}, {}
        return SHED

    return FakeMusicBrainz(answer)


def musicbrainz(transport):
    no_wait = Pacer(0.0, clock=lambda: 0.0, sleep=lambda _s: None)
    return MusicBrainzSearch(transport=transport, pacer=no_wait, sleep=lambda _s: None)


def metadata_of(lb, transport, mbids):
    """Metadata from the fake ListenBrainz (Labs too) and the fake MusicBrainz."""
    return Metadata(lb, musicbrainz(transport), mbids, labs=lb)


def listenbrainz(token="", mapped=None, recording_tags=None, artist_tags=None):
    """ListenBrainz through a fake transport: the mapper finds ``mapped`` ({(artist, title): mbid}); tags by MBID."""
    mapped, recording_tags, artist_tags = mapped or {}, recording_tags or {}, artist_tags or {}

    def transport(method, url, params, body, headers):  # noqa: ARG001
        if url.endswith("/1/metadata/lookup/"):
            pairs = [(r["artist_name"], r["recording_name"]) for r in body["recordings"]]
            return JsonResponse(
                200,
                [
                    {"index": i, "recording_mbid": mapped[p], "recording_name": p[1], "artist_credit_name": p[0]}
                    for i, p in enumerate(pairs)
                    if p in mapped
                ],
            )
        if url.endswith("/1/metadata/recording/"):
            return JsonResponse(
                200, {m: {"tag": {"recording": recording_tags[m]}} for m in params["recording_mbids"].split(",") if m in recording_tags}
            )
        if url.endswith("/1/metadata/artist/"):
            return JsonResponse(
                200, [{"artist_mbid": m, "tag": {"artist": artist_tags[m]}} for m in params["artist_mbids"].split(",") if m in artist_tags]
            )
        raise AssertionError(f"unexpected ListenBrainz call {url}")

    no_wait = Pacer(0.0, clock=lambda: 0.0, sleep=lambda _s: None)
    return ListenBrainzClient("", token, transport=transport, pacer=no_wait, sleep=lambda _s: None)


def scrobbles(*pairs):
    return [Scrobble(artist=a, track=t, album="", ts=0) for a, t in pairs]


@pytest.mark.parametrize("shed", [SHED, SHED_GLOBAL], ids=["search zone", "global zone"])
def test_three_searches_in_a_row_that_fail_every_try_stop_the_searches_for_the_run(shed, caplog):
    transport = in_order(*[shed] * 9)
    mb = musicbrainz(transport)
    with caplog.at_level(logging.INFO, logger="src.sources.metadata"):
        for artist in ("One", "Two"):
            with pytest.raises(SourceError) as failed:
                mb.recording(artist, "Song")
            assert not isinstance(failed.value, SearchesStopped)
            assert mb.stopped == ""
        with pytest.raises(SearchesStopped):
            mb.recording("Three", "Song")
    assert mb.stopped == "MusicBrainz is shedding searches"
    assert len(transport.queries) == 9
    warnings = [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]
    assert warnings == ["MusicBrainz is shedding searches (3 in a row failed all 3 tries): no more searches this run"]
    # Every search after that fails at once, without a request: recordings and artists alike.
    for search in (lambda: mb.recording("Four", "Song"), lambda: mb.artist("Five")):
        with pytest.raises(SearchesStopped):
            search()
    assert len(transport.queries) == 9


def test_a_busy_answer_a_retry_gets_past_stops_nothing():
    transport = in_order(
        SHED, NOTHING,  # a single 503, then the answer
        SHED_GLOBAL, SHED, NOTHING,  # busy answers from both zones, as on 2026-12-04 at 16:41
        *[SHED] * 3, *[SHED] * 3,  # two searches in a row fail every try ...
        NOTHING,  # ... and an answer starts the count again
        *[SHED] * 3, *[SHED] * 3,
        (400, None, {}),  # any answer does
        *[SHED] * 3, *[SHED] * 3,
        NOTHING,
    )  # fmt: skip
    mb = musicbrainz(transport)
    outcomes = []
    for _ in range(10):
        try:
            outcomes.append(mb.artist("Name"))
        except SearchesStopped:
            outcomes.append("stopped")
        except SourceError:
            outcomes.append("failed")
    assert outcomes == [None, None, "failed", "failed", None, "failed", "failed", "failed", "failed", "failed"]
    assert mb.stopped == ""
    assert mb.artist("Name") is None


def test_three_searches_in_a_row_without_an_answer_stop_them_too_whatever_the_headers():
    mb = musicbrainz(in_order(*[(503, None, {})] * 3, *[requests.ConnectionError("refused")] * 3, *[(429, None, {})] * 3))
    for _ in range(2):
        with pytest.raises(SourceError):
            mb.artist("Name")
    with pytest.raises(SearchesStopped):
        mb.artist("Name")
    assert mb.stopped == "MusicBrainz is not answering searches"


def test_tracks_left_keep_their_known_tags_and_nothing_is_stored_as_missing(tmp_path, caplog):
    tag_cache = TagCache(str(tmp_path / "tags.json"))
    older = [{"name": "breakcore", "count": 3, "source": "track", "genre": True}]
    tag_cache.set("B", "Bee", older, provider=PROVIDER)  # MusicBrainz's tags from before LOOKUP_VERSION 2
    tag_cache.set("C", "Sea", [{"name": "jungle", "count": 60}, {"name": "seen live", "count": 5}])  # Last.fm's, of 2.x
    before = dict(tag_cache.items())
    transport = shedding_but({"Song": "m1"})
    metadata = metadata_of(listenbrainz(recording_tags={"m1": [BREAKCORE]}), transport, MbidCache(str(tmp_path / "mbid.json")))
    tracks = scrobbles(("Known", "Song"), ("B", "Bee"), ("C", "Sea"), ("D", "Dee"), ("E", "Eee"))

    with caplog.at_level(logging.INFO):
        tag_map = resolve_tags_for_tracks(tracks, tag_cache, metadata)

    assert len(transport.queries) == 1 + 3 * 3  # the track found, then three searches of three tries; none for E
    assert tag_map == {
        ("known", "song"): [{"name": "breakcore", "count": 3, "source": "track", "genre": True}],
        ("b", "bee"): older,
        ("c", "sea"): [],  # 2.x's tags are never mixed with MusicBrainz's
        ("d", "dee"): [],
        ("e", "eee"): [],
    }
    entries = dict(tag_cache.items())
    assert current_entry(entries["known|song"])
    assert {k: entries[k] for k in ("b|bee", "c|sea")} == {k: before[k] for k in ("b|bee", "c|sea")}
    assert "d|dee" not in entries and "e|eee" not in entries
    assert set(json.loads((tmp_path / "mbid.json").read_text())) == {"recording:known|song"}
    progress = [r.getMessage() for r in caplog.records if r.getMessage().startswith("Tag progress")]
    assert progress[-1] == "Tag progress: 1/5 new tracks looked up, 4 left for the next run"

    # The next run, with MusicBrainz answering again, looks the four up (and only them).
    transport = shedding_but({"Bee": "m2", "Sea": "m3", "Dee": "m4", "Eee": "m5"})
    metadata = metadata_of(listenbrainz(), transport, MbidCache(str(tmp_path / "mbid.json")))
    resolve_tags_for_tracks(tracks, tag_cache, metadata)
    assert [q.split('"')[1] for q in transport.queries] == ["Bee", "Sea", "Dee", "Eee"]
    assert all(current_entry(e) for _k, e in tag_cache.items())


def test_listenbrainz_and_what_the_cache_knows_go_on_after_the_searches_stop(tmp_path):
    mbids = MbidCache(str(tmp_path / "mbid.json"))
    mbids.store("recording", ["Gone", "Unknown"], None)  # MusicBrainz knows no such recording ...
    mbids.store("artist", ["Gone"], "a-gone")  # ... but knows its artist
    mbids.store("recording", ["Lost", "Unknown"], None)  # no recording, and its artist not looked up yet
    mbids.save()
    lb = listenbrainz(
        token="TOKEN",
        mapped={("Mapped", "Song"): "m9"},
        recording_tags={"m9": [BREAKCORE]},
        artist_tags={"a-gone": [{"tag": "jungle", "count": 4}]},
    )
    transport = shedding_but({})
    metadata = metadata_of(lb, transport, mbids)

    tags = metadata.tags([("X", "One"), ("Y", "Two"), ("Z", "Three"), ("Mapped", "Song"), ("Gone", "Unknown"), ("Lost", "Unknown"), ("W", "Four")])

    assert len(transport.queries) == 9
    assert {k: [t["name"] for t in v.tags] for k, v in tags.items()} == {("Mapped", "Song"): ["breakcore"], ("Gone", "Unknown"): ["jungle"]}


def test_the_custom_playlist_sync_goes_on_with_the_tags_already_known(tmp_path, monkeypatch):
    (tmp_path / "custom_playlists.json").write_text(json.dumps({"playlists": [{"name": "Breakcore (auto)", "kind": "tags", "tags": ["breakcore"]}]}))
    settings = dataclasses.replace(
        Settings(),
        custom_playlists_file=str(tmp_path / "custom_playlists.json"),
        tag_cache_file=str(tmp_path / "tags.json"),
        tag_overrides_file=str(tmp_path / "tag_overrides.json"),
        cache_search_file=str(tmp_path / "search.json"),
        cache_overrides_file=str(tmp_path / "search_overrides.json"),
        cache_playlist_file=str(tmp_path / "playlists.json"),
    )
    recents = scrobbles(("Known", "Song"), *[(f"Artist {i}", f"Song {i}") for i in range(20)])
    tag_cache = TagCache(settings.tag_cache_file)
    for i in range(0, 20, 2):  # half of them were tagged breakcore before
        tag_cache.set(f"Artist {i}", f"Song {i}", [{"name": "breakcore", "count": 2, "source": "track", "genre": True}], provider=PROVIDER)
    search_cache = SearchCache(settings.cache_search_file)
    for s in recents:
        search_cache.set(s.artist, s.track, f"v-{s.track.replace(' ', '')}")
    transport = shedding_but({"Song": "m1"})
    previews = []
    monkeypatch.setattr(
        tag_sync,
        "build_metadata",
        lambda _settings, **_k: metadata_of(listenbrainz(recording_tags={"m1": [BREAKCORE]}), transport, MbidCache(str(tmp_path / "mbid.json"))),
    )
    monkeypatch.setattr(tag_sync, "recent_listens", lambda *_a, **_k: list(recents))  # backfill finds nothing more
    monkeypatch.setattr(tag_sync, "get_existing_playlist_by_name", lambda *_a, **_k: None)
    monkeypatch.setattr(tag_sync, "_fetch_current_tracks_for_preview", lambda _ctx, _playlist_id: [])
    monkeypatch.setattr(tag_sync, "save_dry_run_preview", lambda p, **_k: previews.extend(p))

    class NoYouTubeMusic:
        def __getattr__(self, name):
            raise AssertionError(f"YouTube Music called: {name}")

    ctx = RuntimeContext(
        settings=settings,
        ytm=NoYouTubeMusic(),
        ytm_search=NoYouTubeMusic(),
        search_cache=search_cache,
        search_overrides=SearchOverrides(settings.cache_overrides_file),
        playlist_cache=PlaylistCache(settings.cache_playlist_file),
        tag_cache=tag_cache,
        tag_overrides=TagOverrides(settings.tag_overrides_file),
    )
    tag_sync.sync_custom_playlists(ctx, recents, {}, dry_run=True)

    assert len(transport.queries) == 1 + 3 * 3
    [preview] = previews
    added = {t["video_id"] for t in preview["added"]}
    assert added == {"v-Song"} | {f"v-Song{i}" for i in range(0, 20, 2)}
    assert sum(1 for _k, e in tag_cache.items() if e.get("found") is False) == 0
