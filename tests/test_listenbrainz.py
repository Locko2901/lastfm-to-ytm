"""The ListenBrainz client against a fake transport: paging, now playing, submit, token, rate limits, the export."""

from __future__ import annotations

import io
import json
import zipfile
from datetime import UTC, datetime

import pytest
import requests

import src.sources.listenbrainz as lb
from src.listens.scrobble import Scrobble
from src.sources.base import SourceAuthError, SourceError, SourceUnavailable, SubmitEntry, TooManyListens
from src.sources.http import JsonResponse, Pacer
from src.sources.listenbrainz import ListenBrainzClient

pytestmark = pytest.mark.usefixtures("no_network")


class Clock:
    def __init__(self):
        self.t = 0.0
        self.sleeps = []

    def now(self):
        return self.t

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.t += seconds


class FakeTransport:
    """Answers by path with canned responses (a list per path is consumed in order); records every request."""

    def __init__(self, routes):
        self.routes = {k: list(v) if isinstance(v, list) else v for k, v in routes.items()}
        self.calls = []

    def __call__(self, method, url, params, body, headers):
        path = url.split("api.listenbrainz.org", 1)[-1]
        self.calls.append({"method": method, "path": path, "params": dict(params), "body": body, "headers": dict(headers)})
        answer = self.routes[path]
        if isinstance(answer, list):
            answer = answer.pop(0)
        if callable(answer):
            answer = answer(dict(params))
        if isinstance(answer, Exception):
            raise answer
        return answer


def ok(payload, headers=None):
    return JsonResponse(200, payload, headers or {})


def listen(ts, track="T", artist="A", album=""):
    meta = {"artist_name": artist, "track_name": track}
    if album:
        meta["release_name"] = album
    return {"listened_at": ts, "track_metadata": meta}


def page(*items):
    return ok({"payload": {"count": len(items), "listens": list(items)}})


def make(routes, token="TOKEN", clock=None):
    clock = clock or Clock()
    transport = FakeTransport(routes)
    pacer = Pacer(1.0, clock=clock.now, sleep=clock.sleep)
    client = ListenBrainzClient("me", token, transport=transport, pacer=pacer, sleep=clock.sleep, max_retries=3)
    return client, transport, clock


LISTENS = "/1/user/me/listens"


def test_history_since_pages_forwards_oldest_first(monkeypatch):
    monkeypatch.setattr(lb, "PAGE_SIZE", 2)
    client, transport, _ = make({LISTENS: [page(listen(30, "c"), listen(20, "b")), page(listen(40, "d"), listen(30, "c")), page()]})
    pages = list(client.history(10))
    assert [s.ts for p in pages for s in p] == [20, 30, 40]
    assert [c["params"]["min_ts"] for c in transport.calls] == ["10", "29", "39"]
    assert all(c["params"]["count"] == "2" for c in transport.calls)


def test_history_since_stops_at_the_cap():
    client, _, _ = make({LISTENS: [page(listen(30, "c"), listen(20, "b"))]})
    assert [[s.ts for s in p] for p in client.history(10, max_listens=1)] == [[20]]


def test_listens_between_include_both_ends_and_page_backwards(monkeypatch):
    monkeypatch.setattr(lb, "PAGE_SIZE", 2)
    client, transport, _ = make(
        {LISTENS: [page(listen(300, "c"), listen(200, "b")), page(listen(200, "b"), listen(100, "a")), page(listen(100, "a"))]}
    )
    listens = client.listens_between(100, 300)
    assert [s.ts for s in listens] == [300, 200, 100]
    assert [(c["params"].get("min_ts"), c["params"].get("max_ts")) for c in transport.calls] == [("99", "301"), ("99", "201"), ("99", "101")]


def test_a_listen_says_when_listenbrainz_stored_it():
    stored = {**listen(300, "c"), "inserted_at": 3900}
    client, _, _ = make({LISTENS: [page(stored, listen(200, "b"))]})
    newest, older = client.listens_between(100, 300)
    assert (newest.ts, newest.stored_at) == (300, 3900)
    assert older.stored_at is None
    assert lb.listen_from_json({**listen(300), "inserted_at": "not a time"}).stored_at is None
    assert lb.CAPABILITIES.reports_stored_at


def test_listens_between_give_up_past_the_page_cap(monkeypatch):
    monkeypatch.setattr(lb, "PAGE_SIZE", 1)
    monkeypatch.setattr(lb, "MAX_RANGE_PAGES", 2)
    client, _, _ = make({LISTENS: [page(listen(300, "c")), page(listen(200, "b")), page(listen(100, "a"))]})
    with pytest.raises(TooManyListens):
        client.listens_between(0, 400)


def test_recent_pages_backwards_from_now(monkeypatch):
    monkeypatch.setattr(lb, "PAGE_SIZE", 2)
    client, transport, _ = make({LISTENS: [page(listen(300, "c"), listen(200, "b")), page(listen(200, "b"))]})
    assert [[s.ts for s in p] for p in client.recent()] == [[300, 200]]
    assert "max_ts" not in transport.calls[0]["params"]
    assert transport.calls[1]["params"]["max_ts"] == "201"


def test_now_playing_reads_the_listen_and_its_cover():
    item = {"track_metadata": {"artist_name": "A", "track_name": "Song", "release_name": "R", "additional_info": {"release_mbid": "rel-1"}}}
    client, _, _ = make({"/1/user/me/playing-now": [ok({"payload": {"listens": [item]}}), ok({"payload": {"listens": []}})]})
    playing = client.now_playing()
    assert (playing.artist, playing.track, playing.album) == ("A", "Song", "R")
    assert playing.image == "https://coverartarchive.org/release/rel-1/front-250"
    assert client.now_playing() is None


def test_submit_sends_the_listens_with_the_token():
    client, transport, _ = make({"/1/submit-listens": [ok({"status": "ok"}), ok({"status": "ok"})]})
    outcomes = client.submit([SubmitEntry("A", "One", 100, "Album", 200), SubmitEntry("B", "Two", 300)])
    call = transport.calls[0]
    assert call["headers"]["Authorization"] == "Token TOKEN"
    assert call["body"]["listen_type"] == "import"
    first, second = call["body"]["payload"]
    assert first["listened_at"] == 100
    assert first["track_metadata"]["release_name"] == "Album"
    assert first["track_metadata"]["additional_info"]["duration_ms"] == 200_000
    assert first["track_metadata"]["additional_info"]["music_service"] == "music.youtube.com"
    assert "release_name" not in second["track_metadata"]
    assert [(o.accepted, o.artist, o.track) for o in outcomes] == [(True, "A", "One"), (True, "B", "Two")]
    client.submit([SubmitEntry("A", "One", 100)])
    assert transport.calls[1]["body"]["listen_type"] == "single"


def test_the_client_sends_its_token_and_leaves_the_user_agent_to_the_transport():
    client, transport, _ = make({LISTENS: page(listen(1)), "/1/validate-token": ok({"valid": False})})
    client.listens_between(0, 10)
    client.validate_token("OTHER")
    assert [call["headers"] for call in transport.calls] == [{"Authorization": "Token TOKEN"}, {"Authorization": "Token OTHER"}]
    client.token = ""
    client.listens_between(0, 10)
    assert transport.calls[-1]["headers"] == {}


def test_submit_needs_the_token_and_reports_a_refused_one():
    client, _, _ = make({}, token="")
    with pytest.raises(SourceAuthError):
        client.submit([SubmitEntry("A", "T", 1)])
    client, _, _ = make({"/1/submit-listens": JsonResponse(401, {"code": 401, "error": "Invalid authorization token."})})
    with pytest.raises(SourceAuthError):
        client.submit([SubmitEntry("A", "T", 1)])


def test_a_bad_request_is_not_retried():
    client, transport, _ = make({"/1/submit-listens": [JsonResponse(400, {"error": "listened_at too old"})]})
    with pytest.raises(SourceError) as info:
        client.submit([SubmitEntry("A", "T", 1)])
    assert "too old" in str(info.value)
    assert not isinstance(info.value, SourceUnavailable)
    assert len(transport.calls) == 1


def test_errors_and_rate_limits_are_retried():
    client, transport, clock = make(
        {LISTENS: [JsonResponse(429, None, {"X-RateLimit-Reset-In": "5"}), requests.ConnectionError("down"), page(listen(1))]}
    )
    assert [s.ts for s in client.listens_between(0, 10)] == [1]
    assert len(transport.calls) == 3
    assert 5 in clock.sleeps


def test_a_used_up_window_holds_the_next_call_until_it_resets():
    used_up = JsonResponse(200, {"payload": {"listens": [listen(2)]}}, {"X-RateLimit-Remaining": "0", "X-RateLimit-Reset-In": "7"})
    client, _, clock = make({LISTENS: [used_up, page(listen(3))]})
    client.listens_between(0, 10)
    before = clock.t
    client.listens_between(0, 10)
    assert clock.t - before >= 7


def test_a_source_that_stays_down_is_unavailable():
    client, transport, _ = make({LISTENS: [JsonResponse(502, None)] * 3})
    with pytest.raises(SourceUnavailable):
        client.listens_between(0, 1)
    assert len(transport.calls) == 3


def test_the_backoff_doubles_from_two_seconds():
    client, transport, clock = make({LISTENS: [JsonResponse(503, None), requests.ConnectionError("down"), page(listen(1))]})
    client.listens_between(0, 10)
    assert len(transport.calls) == 3
    assert clock.sleeps == [2.0, 4.0]


def test_a_long_rate_limit_holds_the_next_call_past_the_capped_sleep():
    sent_at = []
    answers = [JsonResponse(429, None, {"X-RateLimit-Reset-In": "90"}), page(listen(1))]
    client, _, clock = make({LISTENS: lambda _params: (sent_at.append(clock.t), answers.pop(0))[1]})
    client.listens_between(0, 10)
    assert clock.sleeps == [60, 30]
    assert sent_at == [0.0, 90.0]


def test_validate_token_returns_the_account_or_none():
    client, transport, _ = make(
        {"/1/validate-token": [ok({"valid": True, "user_name": "me"}), ok({"valid": False}), JsonResponse(400, {"error": "no token"})]}, token=""
    )
    assert client.validate_token("T1") == "me"
    assert transport.calls[0]["headers"]["Authorization"] == "Token T1"
    assert client.validate_token("T2") is None
    assert client.validate_token("") is None


def archive(months):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        z.writestr("user.json", json.dumps({"user_name": "me"}))
        for name, items in months.items():
            z.writestr(name, "\n".join(json.dumps(i) for i in items) + "\n\nnot json\n")
    buffer.seek(0)
    return buffer


def test_the_whole_history_comes_from_a_reused_export_oldest_month_first():
    zip_file = archive(
        {
            "listens/2025/2.jsonl": [listen(2000.0, "late"), listen(1500, "early")],
            "listens/2024/12.jsonl": [listen(900, "old")],
            "listens/2025/1.jsonl": [{"listened_at": 1000, "track_metadata": {"artist_name": "", "track_name": "no artist"}}],
        }
    )
    client, transport, _ = make(
        {
            "/1/export/list": ok([{"export_id": 1, "status": "completed", "start_time": 5, "end_time": 9}, {"export_id": 2, "status": "completed"}]),
            "/1/export/2/download": JsonResponse(200, None, {}, zip_file),
        }
    )
    pages = list(client.history(None))
    assert [(s.track, s.ts) for p in pages for s in p] == [("old", 900), ("early", 1500), ("late", 2000)]
    assert [c["path"] for c in transport.calls] == ["/1/export/list", "/1/export/2/download"]


def test_a_new_export_is_waited_for_then_downloaded():
    client, transport, clock = make(
        {
            "/1/export/list": ok([]),
            "/1/export/": ok({"export_id": 7, "status": "waiting"}),
            "/1/export/7": [ok({"export_id": 7, "status": "in_progress"}), ok({"export_id": 7, "status": "completed"})],
            "/1/export/7/download": JsonResponse(200, None, {}, archive({"listens/2025/1.jsonl": [listen(5)]})),
        }
    )
    assert [[s.ts for s in p] for p in client.history(None)] == [[5]]
    assert transport.calls[1]["method"] == "POST"
    assert transport.calls[1]["body"] == {}
    assert [s for s in clock.sleeps if s >= 30][:2] == [30.0, 45.0]


def test_an_export_that_is_not_ready_ends_the_sync_and_a_failed_one_is_an_error(monkeypatch):
    monkeypatch.setattr(lb, "EXPORT_WAIT_SECONDS", 60)
    client, _, _ = make(
        {"/1/export/list": ok([{"export_id": 3, "status": "in_progress"}]), "/1/export/3": ok({"export_id": 3, "status": "in_progress"})}
    )
    with pytest.raises(SourceUnavailable):
        list(client.history(None))
    client, _, _ = make({"/1/export/list": ok([{"export_id": 4, "status": "waiting"}]), "/1/export/4": ok({"export_id": 4, "status": "failed"})})
    with pytest.raises(SourceError):
        list(client.history(None))


def test_the_whole_history_needs_the_token():
    client, transport, _ = make({}, token="")
    with pytest.raises(SourceAuthError):
        list(client.history(None))
    assert transport.calls == []


def test_artist_metadata_comes_back_keyed_by_mbid():
    client, transport, _ = make({"/1/metadata/artist/": ok([{"artist_mbid": "a1", "tag": {"artist": []}}, {"name": "no mbid"}])})
    assert client.metadata("artist", ["a1", "a2"], inc="tag") == {"a1": {"artist_mbid": "a1", "tag": {"artist": []}}}
    assert transport.calls[0]["params"] == {"artist_mbids": "a1,a2", "inc": "tag"}


def test_lookups_and_metadata_come_in_batches(monkeypatch):
    monkeypatch.setattr(lb, "METADATA_BATCH_SIZE", 2)
    client, transport, _ = make(
        {
            "/1/metadata/lookup/": ok([{"index": 1, "recording_mbid": "m2"}, {"index": 0}]),
            "/1/metadata/recording/": lambda params: ok({m: {"tag": {}} for m in params["recording_mbids"].split(",")}),
        }
    )
    assert client.lookup_recordings([("A", "One"), ("B", "Two")]) == [{"index": 0}, {"index": 1, "recording_mbid": "m2"}]
    assert transport.calls[0]["body"]["recordings"][1] == {"artist_name": "B", "recording_name": "Two"}
    assert sorted(client.metadata("recording", ["a", "b", "c"])) == ["a", "b", "c"]
    assert [c["params"]["recording_mbids"] for c in transport.calls[1:]] == ["a,b", "c"]


class ListensServer:
    """Answers the listens endpoint with ``min_ts`` like ListenBrainz: the oldest ``count`` listens after it, newest first.

    ``listens`` are ``(ts, track)``.
    """

    def __init__(self, listens):
        self.listens = list(listens)

    def __call__(self, params):
        found = sorted((item for item in self.listens if item[0] > int(params["min_ts"])), key=lambda item: item[0])
        return page(*(listen(ts, track) for ts, track in reversed(found[: int(params["count"])])))


def test_a_capped_history_goes_on_after_the_newest_listen_stored_and_never_splits_a_second(monkeypatch):
    monkeypatch.setattr(lb, "PAGE_SIZE", 3)
    listens = [(10, "a"), (20, "b"), (30, "c"), (30, "d"), (30, "e"), (40, "f"), (50, "g"), (60, "h")]
    client, _, _ = make({LISTENS: ListensServer(listens)})
    stored = [Scrobble("A", "first", "", 5)]
    for cap, stored_after in ((3, 6), (3, 9)):
        for p in client.history(max(s.ts for s in stored), max_listens=cap):
            stored.extend(p)
        assert len(stored) == stored_after
    assert [s.ts for s in stored] == sorted(s.ts for s in stored)
    assert sorted((s.ts, s.track) for s in stored) == [(5, "first"), *sorted(listens)]


def test_a_first_read_from_the_export_cut_off_midway_leaves_the_later_months_to_the_next_sync(local_history):
    listens = [(int(datetime(2024, month, day, 12, tzinfo=UTC).timestamp()), f"{month}/{day}") for month in range(1, 13) for day in (1, 15)]
    months: dict[str, list[dict]] = {}
    for ts, track in listens:
        months.setdefault(f"listens/2024/{datetime.fromtimestamp(ts, UTC).month}.jsonl", []).append(listen(ts, track))
    client, _, _ = make(
        {
            "/1/export/list": ok([{"export_id": 2, "status": "completed"}]),
            "/1/export/2/download": JsonResponse(200, None, {}, archive(months)),
            LISTENS: ListensServer(listens),
        }
    )
    local_history.sync(client, stop_after=3)
    assert 0 < len(local_history.ingested) < len(listens)
    local_history.sync(client)
    assert local_history.ingested == [ts for ts, _track in listens]
    assert local_history.totals() == (24, 24, listens[-1][0])


def test_a_sync_stopped_after_a_page_that_ends_inside_a_second_leaves_all_of_it_to_the_next(monkeypatch, local_history):
    monkeypatch.setattr(lb, "PAGE_SIZE", 3)
    listens = [(10, "a"), (20, "b"), (30, "c"), (30, "d"), (40, "e"), (50, "f"), (60, "g")]
    client, _, _ = make(
        {
            "/1/export/list": ok([{"export_id": 2, "status": "completed"}]),
            "/1/export/2/download": JsonResponse(200, None, {}, archive({"listens/1970/1.jsonl": [listen(5, "first")]})),
            LISTENS: ListensServer(listens),
        }
    )
    local_history.sync(client)
    local_history.sync(client, stop_after=1)
    assert len(local_history.ingested) < 1 + len(listens)
    local_history.sync(client)
    assert local_history.ingested == [5, *(ts for ts, _track in listens)]
    assert local_history.totals() == (8, 8, 60)
