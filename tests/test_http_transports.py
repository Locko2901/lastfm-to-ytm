"""The one HTTP call the sources' transports share (``send_json``), and each transport's own shape on top."""

from __future__ import annotations

import io

import pytest

from src.sources import audioscrobbler, listenbrainz, metadata
from src.sources.http import HTTP_TIMEOUT_SECONDS, send_json, user_agent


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


def test_musicbrainz_transport_asks_for_json():
    session = FakeSession(FakeResponse(200, {"recordings": []}, {"Retry-After": "2"}))
    status, payload, headers = metadata.requests_mb_transport(session)("https://musicbrainz.org/ws/2/recording", {"query": "q"})
    assert (status, payload, headers) == (200, {"recordings": []}, {"Retry-After": "2"})
    assert session.calls[0][2]["headers"] == {"User-Agent": user_agent(), "Accept": "application/json"}
    assert session.calls[0][2]["timeout"] == HTTP_TIMEOUT_SECONDS
