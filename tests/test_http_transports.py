"""The one HTTP call the sources' transports share (``send_json``), each transport's own shape on top, and the one retry loop."""

from __future__ import annotations

import io

import pytest
import requests

from src.sources import audioscrobbler, listenbrainz, metadata
from src.sources.base import SourceError, SourceUnavailable
from src.sources.http import HTTP_TIMEOUT_SECONDS, MAX_BACKOFF_SECONDS, Retry, doubling, retry_call, send_json, user_agent


class FakeResponse:
    def __init__(self, status=200, body=None, headers=None, raw=b""):
        self.status_code = status
        self._body = body
        self.headers = headers or {}
        self.raw = io.BytesIO(raw)

    def json(self):
        if self._body is None:
            raise ValueError("not JSON")
        return self._body


class FakeSession:
    """Records every call; ``get``/``post`` like a ``requests.Session``, ``request`` for streamed downloads."""

    def __init__(self, response):
        self.response = response
        self.calls = []

    def get(self, url, **kwargs):
        self.calls.append(("GET", url, kwargs))
        return self.response

    def post(self, url, **kwargs):
        self.calls.append(("POST", url, kwargs))
        return self.response

    def request(self, method, url, **kwargs):
        self.calls.append((method, url, kwargs))
        return self.response


def test_send_json_adds_the_user_agent_and_reads_the_json():
    session = FakeSession(FakeResponse(200, {"ok": True}, {"X-Thing": "1"}))
    resp = send_json(session, "get", "https://example.test/api", params={"a": "1"}, headers={"Accept": "application/json"})
    assert (resp.status, resp.payload, resp.headers) == (200, {"ok": True}, {"X-Thing": "1"})
    method, url, kwargs = session.calls[0]
    assert (method, url, kwargs["params"], kwargs["data"], kwargs["json"]) == ("GET", "https://example.test/api", {"a": "1"}, None, None)
    assert kwargs["timeout"] == HTTP_TIMEOUT_SECONDS
    assert kwargs["headers"] == {"User-Agent": user_agent(), "Accept": "application/json"}


def test_send_json_posts_and_tells_a_body_that_is_not_json():
    session = FakeSession(FakeResponse(502, None))
    resp = send_json(session, "POST", "https://example.test/api", data={"k": "v"}, timeout=5)
    assert (resp.status, resp.payload) == (502, None)
    assert session.calls[0][0] == "POST" and session.calls[0][2]["data"] == {"k": "v"} and session.calls[0][2]["timeout"] == 5


def test_send_json_sends_only_get_and_post():
    with pytest.raises(ValueError):
        send_json(FakeSession(FakeResponse()), "DELETE", "https://example.test/api")


def test_listenbrainz_transport_keeps_its_response_and_streams_an_export_download():
    session = FakeSession(FakeResponse(200, {"payload": 1}, {"X-RateLimit-Remaining": "5"}))
    send = listenbrainz.session_transport(session)
    resp = send("POST", "https://api.example/1/submit-listens", {}, {"listen_type": "single"}, {"Authorization": "Token t"})
    assert (resp.status, resp.payload, resp.headers, resp.file) == (200, {"payload": 1}, {"X-RateLimit-Remaining": "5"}, None)
    assert session.calls[0][2]["json"] == {"listen_type": "single"} and session.calls[0][2]["params"] is None
    assert session.calls[0][2]["headers"]["Authorization"] == "Token t"

    session = FakeSession(FakeResponse(200, None, {}, raw=b"zip bytes"))
    resp = listenbrainz.session_transport(session)("GET", "https://api.example/1/export/7/download", {}, None, {})
    assert resp.file is not None and resp.file.read() == b"zip bytes"
    resp.file.close()
    assert session.calls[0][0] == "GET" and session.calls[0][2]["stream"] is True
    assert session.calls[0][2]["timeout"] == listenbrainz.EXPORT_TIMEOUT_SECONDS

    session = FakeSession(FakeResponse(404, {"error": "no export"}))
    resp = listenbrainz.session_transport(session)("GET", "https://api.example/1/export/7/download", {}, None, {})
    assert (resp.status, resp.payload, resp.file) == (404, {"error": "no export"}, None)


def test_audioscrobbler_transport_keeps_retry_after_and_only_dict_bodies():
    session = FakeSession(FakeResponse(429, ["not", "a", "dict"], {"Retry-After": "7"}))
    resp = audioscrobbler.session_transport(session, "https://libre.fm/2.0/")("GET", {"method": "x"})
    assert (resp.status, resp.payload, resp.retry_after) == (429, None, 7)
    assert session.calls[0][2]["params"] == {"method": "x"} and session.calls[0][2]["data"] is None
    session = FakeSession(FakeResponse(429, None, {"Retry-After": "1.5"}))
    assert audioscrobbler.session_transport(session, "https://libre.fm/2.0/")("GET", {}).retry_after == 1.5
    session = FakeSession(FakeResponse(429, None, {"Retry-After": "soon"}))
    assert audioscrobbler.session_transport(session, "https://libre.fm/2.0/")("GET", {}).retry_after is None


def test_musicbrainz_transport_asks_for_json():
    session = FakeSession(FakeResponse(200, {"recordings": []}, {"Retry-After": "2"}))
    status, payload, headers = metadata.requests_mb_transport(session)("https://musicbrainz.org/ws/2/recording", {"query": "q"})
    assert (status, payload, headers) == (200, {"recordings": []}, {"Retry-After": "2"})
    assert session.calls[0][2]["headers"] == {"User-Agent": user_agent(), "Accept": "application/json"}
    assert session.calls[0][2]["timeout"] == HTTP_TIMEOUT_SECONDS


def answers(*items):
    """A ``send`` that gives ``items`` one after the other (an exception is raised)."""
    queue = list(items)

    def send():
        item = queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    return send


def judge_status(status, backoff):
    if status == 200:
        return "ok"
    if status == 400:
        raise SourceError("bad request", 400)
    return Retry(f"HTTP {status}", 500.0 if status == 429 else backoff)


def network(error, backoff):
    return Retry(f"network error: {error}", backoff)


def test_retry_call_tries_until_the_judge_accepts_and_caps_each_wait():
    paced, sleeps = [], []
    result = retry_call(
        answers(429, requests.ConnectionError("down"), 502, 200),
        judge_status,
        network_error=network,
        backoff=doubling(3.0),
        pace=lambda: paced.append(len(sleeps)),
        sleep=sleeps.append,
        max_retries=4,
        label="Test GET /x",
    )
    assert result == "ok"
    assert sleeps == [MAX_BACKOFF_SECONDS, 6.0, 12.0]
    assert paced == [0, 1, 2, 3]


def test_retry_call_gives_up_with_the_last_problem_and_warns_before_each_wait(caplog):
    with (
        caplog.at_level("WARNING", logger="src.sources.http"),
        pytest.raises(SourceUnavailable, match=r"^Test GET /x failed after 2 attempts: HTTP 503$"),
    ):
        retry_call(
            answers(requests.ConnectionError("down"), 503),
            judge_status,
            network_error=network,
            backoff=doubling(1.0),
            pace=lambda: None,
            sleep=lambda _s: None,
            max_retries=2,
            label="Test GET /x",
        )
    assert [r.getMessage() for r in caplog.records] == ["Test GET /x failed (network error: down), retrying in 1s (1/2)"]


def test_retry_call_raises_a_final_error_at_once_and_lets_say_replace_the_warning(caplog):
    said, sent = [], answers(503, 400, 200)
    with caplog.at_level("WARNING"), pytest.raises(SourceError, match="bad request") as info:
        retry_call(
            sent,
            judge_status,
            network_error=network,
            backoff=lambda attempt: 5.0 * attempt,
            pace=lambda: None,
            sleep=lambda _s: None,
            max_retries=5,
            label="Test GET /x",
            say=lambda problem, wait: said.append((problem, wait)),
        )
    assert not isinstance(info.value, SourceUnavailable)
    assert said == [("HTTP 503", 5.0)]
    assert not caplog.records
    assert sent() == 200


@pytest.mark.parametrize("force_ipv4", [True, False])
def test_the_dashboard_sends_through_the_ipv4_session_only_when_force_ipv4_is_on(force_ipv4):
    from src.config import Settings
    from web.services import http

    session = http.source_session(Settings(force_ipv4=force_ipv4))
    assert session is (http.ipv4_session() if force_ipv4 else None)
