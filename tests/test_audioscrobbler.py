import hashlib

import pytest
import requests

from src.scrobbler.service import oldest_accepted_timestamp
from src.sources.audioscrobbler import (
    LASTFM,
    LIBREFM,
    MIN_CALL_INTERVAL_SECONDS,
    SCROBBLE_BATCH_SIZE,
    AudioscrobblerClient,
    api_signature,
    as_list,
    error_of,
    field_text,
    parse_scrobble_response,
    parse_tracks,
    session_transport,
)
from src.sources.base import (
    MAX_SCROBBLE_AGE_SECONDS,
    SourceAuthError,
    SourceError,
    SourceUnavailable,
    SubmitEntry,
    TokenPending,
    TooManyListens,
    iter_batches,
)
from src.sources.http import JsonResponse, Pacer, pacer_for

pytestmark = pytest.mark.usefixtures("no_network")


class FakeTransport:
    """Replays canned responses and records every request; never touches the network."""

    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls = []

    def __call__(self, http_method, params):
        self.calls.append((http_method, dict(params)))
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


class Clock:
    def __init__(self):
        self.t = 0.0
        self.sleeps = []

    def now(self):
        return self.t

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.t += seconds


def ok(payload):
    return JsonResponse(200, payload)


def client(transport, clock=None, preset=LASTFM, **kwargs):
    clock = clock or Clock()
    kwargs.setdefault("max_retries", 3)
    pacer = Pacer(MIN_CALL_INTERVAL_SECONDS, clock=clock.now, sleep=clock.sleep)
    return AudioscrobblerClient(preset, "user", "KEY", "SECRET", "SK", transport=transport, pacer=pacer, sleep=clock.sleep, **kwargs)


def accepted(artist, track, ts):
    return {
        "artist": {"corrected": "0", "#text": artist},
        "track": {"corrected": "0", "#text": track},
        "album": {"corrected": "0", "#text": ""},
        "timestamp": str(ts),
        "ignoredMessage": {"code": "0", "#text": ""},
    }


def test_signature_sorts_params_and_skips_format():
    params = {"token": "t", "method": "auth.getSession", "api_key": "k", "format": "json"}
    expected = hashlib.md5(b"api_keykmethodauth.getSessiontokents", usedforsecurity=False).hexdigest()
    assert api_signature(params, "s") == expected


def test_signature_encodes_utf8_and_sorts_array_params_by_ascii():
    params = {"track[1]": "B", "track[0]": "Déjà Vu", "artist[0]": "A"}
    raw = "artist[0]Atrack[0]Déjà Vutrack[1]Bsecret".encode()
    assert api_signature(params, "secret") == hashlib.md5(raw, usedforsecurity=False).hexdigest()


def test_get_token_is_signed_and_auth_url_carries_it():
    transport = FakeTransport(ok({"token": "TOKEN123"}))
    c = client(transport)
    assert c.get_token() == "TOKEN123"
    method, params = transport.calls[0]
    assert method == "GET"
    assert params["method"] == "auth.getToken"
    assert params["api_sig"] == api_signature({k: v for k, v in params.items() if k != "api_sig"}, "SECRET")
    assert c.auth_url("TOKEN123") == "https://www.last.fm/api/auth/?api_key=KEY&token=TOKEN123"


def test_get_session_returns_key_and_name():
    transport = FakeTransport(ok({"session": {"name": "someone", "key": "SESSION", "subscriber": 0}}))
    assert client(transport).get_session("TOKEN") == ("SESSION", "someone")
    assert transport.calls[0][1]["token"] == "TOKEN"


def test_unapproved_token_raises_pending_without_retrying():
    transport = FakeTransport(JsonResponse(403, {"error": 14, "message": "This token has not been authorized"}))
    with pytest.raises(TokenPending):
        client(transport).get_session("TOKEN")
    assert len(transport.calls) == 1


def test_expired_token_is_a_plain_error():
    transport = FakeTransport(JsonResponse(403, {"error": 15, "message": "This token has expired"}))
    with pytest.raises(SourceError) as info:
        client(transport).get_session("TOKEN")
    assert info.value.code == 15
    assert not isinstance(info.value, TokenPending)


def test_signed_call_without_secret_is_refused_before_any_request():
    transport = FakeTransport()
    c = AudioscrobblerClient(LASTFM, "user", "KEY", "", transport=transport)
    with pytest.raises(SourceError):
        c.get_token()
    assert transport.calls == []


def test_scrobble_batch_uses_array_notation_and_post():
    results = [accepted("A", "One", 1), accepted("B", "Two", 2)]
    transport = FakeTransport(ok({"scrobbles": {"@attr": {"accepted": 2, "ignored": 0}, "scrobble": results}}))
    entries = [SubmitEntry("A", "One", 1, "Album", 200), SubmitEntry("B", "Two", 2)]
    outcomes = client(transport).submit(entries)
    method, params = transport.calls[0]
    assert method == "POST"
    assert params["method"] == "track.scrobble"
    assert params["sk"] == "SK"
    assert (params["artist[0]"], params["track[0]"], params["timestamp[0]"], params["album[0]"], params["duration[0]"]) == (
        "A",
        "One",
        "1",
        "Album",
        "200",
    )
    assert "album[1]" not in params
    assert "duration[1]" not in params
    assert [o.accepted for o in outcomes] == [True, True]


def test_scrobble_batch_rejects_more_than_fifty():
    entries = [SubmitEntry("A", f"T{i}", i) for i in range(SCROBBLE_BATCH_SIZE + 1)]
    with pytest.raises(ValueError):
        client(FakeTransport()).submit(entries)


def test_scrobble_without_session_key_is_an_auth_error():
    c = AudioscrobblerClient(LASTFM, "user", "KEY", "SECRET", "", transport=FakeTransport())
    with pytest.raises(SourceAuthError):
        c.submit([SubmitEntry("A", "T", 1)])


def test_iter_batches_splits_into_fifties():
    assert [len(b) for b in iter_batches(list(range(120)), SCROBBLE_BATCH_SIZE)] == [50, 50, 20]
    assert iter_batches([], SCROBBLE_BATCH_SIZE) == []


def test_single_scrobble_response_is_a_dict_not_a_list():
    payload = {"scrobbles": {"@attr": {"accepted": 1, "ignored": 0}, "scrobble": accepted("A", "One", 1)}}
    (outcome,) = parse_scrobble_response(payload, 1)
    assert outcome.accepted


def test_ignored_scrobbles_report_code_and_message():
    item = accepted("A", "One", 1)
    item["ignoredMessage"] = {"code": "3", "#text": "Timestamp too old"}
    (outcome,) = parse_scrobble_response({"scrobbles": {"scrobble": [item]}}, 1)
    assert not outcome.accepted
    assert (outcome.ignored_code, outcome.ignored_message) == (3, "Timestamp too old")


def test_response_with_the_wrong_number_of_results_is_an_error():
    with pytest.raises(SourceError):
        parse_scrobble_response({"scrobbles": {"scrobble": []}}, 1)


def test_server_errors_are_retried_with_backoff():
    clock = Clock()
    transport = FakeTransport(JsonResponse(503, None), JsonResponse(502, None), ok({"token": "T"}))
    assert client(transport, clock).get_token() == "T"
    assert len(transport.calls) == 3
    backoffs = [s for s in clock.sleeps if s >= 1]
    assert backoffs == [1.0, 2.0]


def test_the_backoff_doubles_from_one_second_up_to_a_minute():
    clock = Clock()
    transport = FakeTransport(*[JsonResponse(503, None)] * 8)
    with pytest.raises(SourceUnavailable, match="failed after 8 attempts: HTTP 503"):
        client(transport, clock, max_retries=8).get_token()
    assert clock.sleeps == [1.0, 2.0, 4.0, 8.0, 16.0, 32.0, 60.0]


@pytest.mark.parametrize("code", [8, 11, 16, 29])
def test_temporary_error_codes_are_retried(code):
    transport = FakeTransport(JsonResponse(200, {"error": code, "message": "try later"}), ok({"token": "T"}))
    assert client(transport).get_token() == "T"
    assert len(transport.calls) == 2


def test_rate_limit_honours_retry_after():
    clock = Clock()
    transport = FakeTransport(JsonResponse(429, {"error": 29, "message": "Rate limit exceeded"}, {"Retry-After": "7"}), ok({"token": "T"}))
    client(transport, clock).get_token()
    assert 7 in clock.sleeps
    clock = Clock()
    transport = FakeTransport(JsonResponse(429, {"error": 29, "message": "Rate limit exceeded"}, {"Retry-After": "1.5"}), ok({"token": "T"}))
    client(transport, clock).get_token()
    assert clock.sleeps == [1.5]


def test_network_errors_are_retried_then_reported_unavailable():
    transport = FakeTransport(requests.ConnectionError("down"), requests.Timeout("slow"), requests.ConnectionError("down"))
    with pytest.raises(SourceUnavailable):
        client(transport).get_token()
    assert len(transport.calls) == 3


def test_a_body_that_is_not_an_object_is_unreadable():
    transport = FakeTransport(JsonResponse(200, ["not", "an", "object"]), ok({"token": "T"}))
    assert client(transport).get_token() == "T"
    transport = FakeTransport(JsonResponse(200, ["not", "an", "object"]))
    with pytest.raises(SourceUnavailable, match="unreadable response"):
        client(transport).submit([SubmitEntry("A", "T", 1)])
    assert len(transport.calls) == 1


def test_invalid_session_is_not_retried():
    transport = FakeTransport(JsonResponse(403, {"error": 9, "message": "Invalid session key"}))
    with pytest.raises(SourceAuthError):
        client(transport).submit([SubmitEntry("A", "T", 1)])
    assert len(transport.calls) == 1


def test_bad_request_errors_are_not_retried():
    transport = FakeTransport(JsonResponse(400, {"error": 6, "message": "Invalid parameters"}))
    with pytest.raises(SourceError) as info:
        client(transport).submit([SubmitEntry("A", "T", 1)])
    assert info.value.code == 6
    assert not isinstance(info.value, SourceUnavailable)
    assert len(transport.calls) == 1


@pytest.mark.parametrize(
    "failure",
    [requests.ReadTimeout("no answer"), requests.ConnectionError("reset"), JsonResponse(502, None), JsonResponse(200, None)],
)
def test_scrobble_is_never_resent_after_an_ambiguous_failure(failure):
    transport = FakeTransport(failure, ok({"scrobbles": {"scrobble": accepted("A", "T", 1)}}))
    with pytest.raises(SourceUnavailable):
        client(transport).submit([SubmitEntry("A", "T", 1)])
    assert len(transport.calls) == 1


@pytest.mark.parametrize(
    "failure",
    [
        requests.ConnectTimeout("no connection"),
        JsonResponse(429, {"error": 29, "message": "Rate limit exceeded"}),
        JsonResponse(503, {"error": 16, "message": "Temporarily unavailable"}),
        JsonResponse(200, {"error": 11, "message": "Service offline"}),
    ],
)
def test_scrobble_is_retried_when_the_server_did_not_process_it(failure):
    transport = FakeTransport(failure, ok({"scrobbles": {"scrobble": accepted("A", "T", 1)}}))
    (outcome,) = client(transport).submit([SubmitEntry("A", "T", 1)])
    assert outcome.accepted
    assert len(transport.calls) == 2


def test_calls_are_paced_to_stay_under_the_rate_limit():
    clock = Clock()
    transport = FakeTransport(ok({"token": "A"}), ok({"token": "B"}))
    c = client(transport, clock)
    c.get_token()
    c.get_token()
    assert clock.sleeps == [MIN_CALL_INTERVAL_SECONDS]


def test_every_client_of_one_server_shares_its_pacer():
    shared = pacer_for("libre.fm", MIN_CALL_INTERVAL_SECONDS)
    assert AudioscrobblerClient(LIBREFM, "a")._pacer is shared
    assert AudioscrobblerClient(LIBREFM, "b")._pacer is shared
    assert AudioscrobblerClient(LASTFM, "a")._pacer is pacer_for("ws.audioscrobbler.com", MIN_CALL_INTERVAL_SECONDS)
    assert AudioscrobblerClient(LASTFM, "a")._pacer is not shared


def recent_page(tracks, page, total_pages):
    return ok({"recenttracks": {"track": tracks, "@attr": {"page": str(page), "totalPages": str(total_pages)}}})


def track(artist, name, uts=None, nowplaying=False):
    t = {"artist": {"#text": artist}, "name": name, "album": {"#text": "Album"}}
    if uts is not None:
        t["date"] = {"uts": str(uts)}
    if nowplaying:
        t["@attr"] = {"nowplaying": "true"}
    return t


def test_listens_between_page_by_time_windows_and_skip_now_playing():
    transport = FakeTransport(
        recent_page([track("A", "Now", nowplaying=True), track("A", "One", 300), track("B", "Two", 200)], 1, 9),
        recent_page([track("B", "Two", 200), track("C", "Three", 150)], 1, 9),
        recent_page([track("C", "Three", 150)], 1, 9),
        recent_page([], 1, 9),
    )
    listens = client(transport).listens_between(100, 400)
    assert [(s.artist, s.track, s.ts) for s in listens] == [("A", "One", 300), ("B", "Two", 200), ("C", "Three", 150)]
    froms = [c[1].get("from") for c in transport.calls]
    tos = [c[1].get("to") for c in transport.calls]
    pages = {c[1]["page"] for c in transport.calls}
    assert froms == ["100"] * 4
    assert tos == ["400", "200", "150", "149"]
    assert pages == {"1"}


def test_listens_between_give_up_beyond_the_page_cap(monkeypatch):
    import src.sources.audioscrobbler as module

    monkeypatch.setattr(module, "MAX_RANGE_PAGES", 2)
    transport = FakeTransport(recent_page([track("A", "One", 300)], 1, 9), recent_page([track("A", "Two", 200)], 1, 9))
    with pytest.raises(TooManyListens):
        client(transport).listens_between(0, 400)


class RecentTracksServer:
    """Answers ``user.getRecentTracks`` like Libre.fm: the newest ``limit`` listens from ``from`` to ``to`` (both included).

    Only page 1, the now playing row on top when something plays, and error 7
    (invalid resource) for a range without listens. ``listens`` are ``(ts, name)``.
    """

    def __init__(self, listens, *, playing=False):
        self.listens = list(listens)
        self.playing = playing
        self.calls = []

    def __call__(self, _http_method, params):
        self.calls.append(dict(params))
        low, high = int(params.get("from", 0)), int(params.get("to", 2**40))
        found = sorted((item for item in self.listens if low <= item[0] <= high), key=lambda item: -item[0])[: int(params["limit"])]
        if not found and not self.playing:
            return ok({"error": {"#text": "Invalid resource specified", "code": "7"}})
        rows = [track("Now", "Playing", nowplaying=True)] if self.playing else []
        return recent_page(rows + [track("A", name, ts) for ts, name in found], 1, 1)


def sync(source, stored, cap):
    """One sync of the local history DB: read from the newest listen stored on, keep each page."""
    since = max((s.ts for s in stored), default=None)
    for page in source.history(since, max_listens=cap):
        stored.extend(page)


def test_a_capped_history_reads_the_oldest_new_listens_first_and_the_next_sync_goes_on():
    old = [(1_000 + i, f"old {i}") for i in range(5)]
    new = [(10_000 + 60 * i, f"new {i}") for i in range(700)]
    new.append((new[399][0], "same second as the 400th"))
    server = RecentTracksServer(old + new, playing=True)
    source = client(server, preset=LIBREFM)
    stored = parse_tracks([track("A", name, ts) for ts, name in old])
    sync(source, stored, 400)
    assert sorted((s.ts, s.track) for s in stored) == sorted(old + new)[:406]
    sync(source, stored, 400)
    assert [s.ts for s in stored] == sorted(s.ts for s in stored)
    assert sorted((s.ts, s.track) for s in stored) == sorted(old + new)


def test_two_capped_syncs_store_every_libre_fm_listen_once_and_in_order(tmp_path, monkeypatch):
    from src.config import Settings
    from src.listens import LocalScrobbleDB
    from src.workflows import _common

    listens = [(10_000 + 60 * i, f"t{i}") for i in range(500)]
    server = RecentTracksServer(listens, playing=True)
    monkeypatch.setattr(_common, "build_source", lambda _settings: client(server, preset=LIBREFM))
    ingested = []
    ingest = LocalScrobbleDB.ingest_scrobbles
    monkeypatch.setattr(LocalScrobbleDB, "ingest_scrobbles", lambda db, page: ingested.extend(s.ts for s in page) or ingest(db, page))
    path = str(tmp_path / "local.db")
    settings = Settings(scrobble_source="librefm", audioscrobbler_user="me", local_history_db_file=path, local_history_db_max_scrobbles=300)

    _common.sync_local_history(settings).close()
    assert ingested == [ts for ts, _track in listens[:300]]
    db = _common.sync_local_history(settings)
    assert ingested == [ts for ts, _track in listens]
    assert (db.get_track_count(), db.get_total_plays(), db.get_last_scrobble_uts()) == (500, 500, listens[-1][0])
    db.close()


def test_a_capped_read_of_less_than_a_page_since_the_last_sync_is_one_call():
    server = RecentTracksServer([(100, "a"), (150, "b"), (300, "c")], playing=True)
    pages = list(client(server, preset=LIBREFM).history(100, max_listens=50))
    assert [[s.ts for s in p] for p in pages] == [[150, 300]]
    assert [(call["from"], call.get("to")) for call in server.calls] == [("101", None)]


def test_without_a_cap_the_whole_history_comes_newest_first():
    listens = [(1_600_000_000 + 3_600 * i, f"t{i}") for i in range(1_000)]
    server = RecentTracksServer(listens)
    read = [s.ts for p in client(server, preset=LIBREFM).history(None) for s in p]
    assert read == sorted((ts for ts, _name in listens), reverse=True)
    assert len(server.calls) == 8


def test_with_a_cap_the_whole_history_comes_oldest_first_in_time_windows():
    listens = [(1_600_000_000 + 3_600 * i, f"t{i}") for i in range(1_000)]
    server = RecentTracksServer(listens)
    read = [s.ts for p in client(server, preset=LIBREFM).history(None, max_listens=300) for s in p]
    assert read == [ts for ts, _name in listens][:300]
    assert len(server.calls) == 25


def test_an_invalid_resource_answer_reads_as_no_listens():
    transport = FakeTransport(ok({"error": {"#text": "Invalid resource specified", "code": "7"}}))
    assert client(transport, preset=LIBREFM).listens_between(100, 200) == []
    assert len(transport.calls) == 1


def test_errors_come_as_numbers_or_as_dicts():
    assert error_of({"error": 3, "message": "Invalid Method"}) == (3, "Invalid Method")
    assert error_of({"error": {"#text": "No tags for this track", "code": "6"}}) == (6, "No tags for this track")
    assert error_of({"recenttracks": {}}) == (None, "")


def test_pro_required_names_the_reason():
    transport = FakeTransport(JsonResponse(403, {"error": 33, "message": "Pro Required"}))
    with pytest.raises(SourceError) as info:
        client(transport).listens_between(0, 1)
    assert "Pro" in str(info.value)
    assert "ListenBrainz" in str(info.value)


def test_librefm_names_are_unescaped():
    item = track("Jonny &amp; The Baptists", "Don&#8217;t", 300)
    item["album"] = {"#text": "&quot;Live&quot;"}
    transport = FakeTransport(recent_page([item], 1, 1), recent_page([], 1, 1))
    (listen,) = client(transport, preset=LIBREFM).listens_between(0, 400)
    assert (listen.artist, listen.track, listen.album) == ("Jonny & The Baptists", "Don\u2019t", '"Live"')
    assert parse_tracks([item])[0].artist == "Jonny &amp; The Baptists"


def test_librefm_works_without_a_key_or_secret_of_its_own():
    transport = FakeTransport(ok({"token": "T"}))
    c = AudioscrobblerClient(LIBREFM, "user", transport=transport)
    assert c.get_token() == "T"
    assert len(transport.calls[0][1]["api_key"]) == 32
    assert c.auth_url("T").startswith("https://libre.fm/api/auth/?api_key=")
    assert LIBREFM.capabilities.max_age_seconds is None
    assert LASTFM.capabilities.max_age_seconds == MAX_SCROBBLE_AGE_SECONDS == 14 * 24 * 3600
    assert oldest_accepted_timestamp(1_700_000_000) == oldest_accepted_timestamp(1_700_000_000, LASTFM.capabilities.max_age_seconds)
    assert (LIBREFM.capabilities.status, LASTFM.capabilities.status) == ("experimental", "unsupported")


def test_now_playing_is_read_from_the_first_track():
    transport = FakeTransport(recent_page([track("A", "Playing", nowplaying=True), track("A", "Done", 100)], 1, 1))
    playing = client(transport).now_playing()
    assert (playing.artist, playing.track, playing.album) == ("A", "Playing", "Album")


def test_no_now_playing_when_nothing_plays():
    transport = FakeTransport(recent_page(track("A", "Done", 100), 1, 1))
    assert client(transport).now_playing() is None


class FakeResponse:
    status_code = 200

    def __init__(self):
        self.headers = {}

    def json(self):
        return {"ok": True}


def test_the_session_transport_sends_through_the_requests_module(monkeypatch):
    sent = []

    def fake(method):
        def call(url, **kwargs):
            sent.append((method, url, kwargs.get("params") or kwargs.get("data"), "User-Agent" in kwargs.get("headers", {})))
            return FakeResponse()

        return call

    monkeypatch.setattr(requests, "get", fake("GET"))
    monkeypatch.setattr(requests, "post", fake("POST"))
    send = session_transport(requests, "https://libre.fm/2.0/")
    assert send("GET", {"method": "user.getRecentTracks"}).payload == {"ok": True}
    send("POST", {"method": "track.scrobble"})
    assert sent == [
        ("GET", "https://libre.fm/2.0/", {"method": "user.getRecentTracks"}, True),
        ("POST", "https://libre.fm/2.0/", {"method": "track.scrobble"}, True),
    ]


def test_shared_field_helpers_read_text_and_lists():
    assert (field_text({"#text": "Artist"}), field_text("Artist"), field_text(None), field_text({})) == ("Artist", "Artist", "", "")
    assert (as_list({"a": 1}), as_list([1, 2]), as_list(None), as_list("x")) == ([{"a": 1}], [1, 2], [], [])
    rows = [
        {"artist": {"#text": " Artist "}, "name": " Song ", "album": "Album", "date": {"uts": "5"}},
        {"artist": "A", "name": "Now", "@attr": {"nowplaying": "true"}},
        {"artist": {"#text": "B"}, "name": "No date"},
    ]
    assert [(s.artist, s.track, s.album, s.ts) for s in parse_tracks(rows)] == [("Artist", "Song", "Album", 5)]
