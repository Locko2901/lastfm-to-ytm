"""The image proxy: allowed hosts, its cache and the Cover Art Archive redirects."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

pytestmark = pytest.mark.usefixtures("no_network")


class FakeSession:
    def __init__(self, answers):
        self.answers = answers
        self.calls = []

    def get(self, url, **kwargs):
        self.calls.append((url, kwargs))
        status, headers, body = self.answers[url]
        return SimpleNamespace(
            is_redirect=status in (301, 302, 307),
            headers=headers,
            content=body,
            raise_for_status=lambda: None,
        )


@pytest.fixture
def proxy(monkeypatch):
    """Answers through the IPv4-only session (``FORCE_IPV4``'s default); ``force_ipv4=False`` through the dual stack one."""
    from src.config import Settings
    from web.routes import api
    from web.services import http

    monkeypatch.setattr(api, "_image_cache", {})

    def serve(answers, *, force_ipv4=True):
        session = FakeSession(answers)
        monkeypatch.setattr(api, "load_settings", lambda: Settings(force_ipv4=force_ipv4))
        if force_ipv4:
            monkeypatch.setattr(http, "ipv4_session", lambda: session)
        else:
            monkeypatch.setattr(http, "ipv4_session", lambda: pytest.fail("the IPv4-only session with FORCE_IPV4 off"))
            monkeypatch.setattr(api.requests, "get", session.get)
        return session

    return serve


def _get(client, url):
    return client.get("/api/image-proxy", query_string={"url": url})


def test_an_image_is_fetched_once_and_then_served_from_the_cache(client, proxy):
    url = "https://lastfm.freetls.fastly.net/i/u/300x300/cover.png"
    session = proxy({url: (200, {"Content-Type": "image/png"}, b"png")})

    first = _get(client, url)
    second = _get(client, url)

    for resp, state in ((first, "MISS"), (second, "HIT")):
        assert resp.status_code == 200
        assert resp.get_data() == b"png"
        assert resp.content_type == "image/png"
        assert resp.headers["X-Cache"] == state
        assert resp.headers["Cache-Control"] == "public, max-age=86400"
        assert resp.headers["Access-Control-Allow-Origin"] == "*"
    assert len(session.calls) == 1
    assert session.calls[0][1]["allow_redirects"] is False


def test_only_the_cover_hosts_of_the_sources_are_allowed(client, proxy):
    old_lastfm = "https://lastfm-img2.akamaized.net/i/u/cover.jpg"
    proxy({old_lastfm: (200, {}, b"jpg")})

    assert _get(client, old_lastfm).status_code == 200
    assert _get(client, "https://i.scdn.co/image/abc").status_code == 403
    assert _get(client, "https://example.com/cover.jpg").status_code == 403


def test_cover_art_archive_redirects_are_followed_to_archive_org_only(client, proxy):
    start = "https://coverartarchive.org/release/r1/front-250"
    hop = "https://ia800.us.archive.org/r1/front-250.jpg"
    session = proxy(
        {
            start: (307, {"Location": hop}, b""),
            hop: (200, {"Content-Type": "image/jpeg"}, b"jpg"),
            "https://coverartarchive.org/release/r2/front-250": (307, {"Location": "https://evil.example/x.jpg"}, b"moved"),
        }
    )

    assert _get(client, start).get_data() == b"jpg"
    assert [url for url, _ in session.calls] == [start, hop]
    assert _get(client, "https://coverartarchive.org/release/r2/front-250").get_data() == b"moved"


@pytest.mark.parametrize("force_ipv4", [True, False])
def test_the_proxy_follows_force_ipv4(client, proxy, force_ipv4):
    url = "https://coverartarchive.org/release/abc/front-250"
    session = proxy({url: (200, {"Content-Type": "image/jpeg"}, b"jpg")}, force_ipv4=force_ipv4)
    assert _get(client, url).get_data() == b"jpg"
    assert [call[0] for call in session.calls] == [url]


def test_the_proxy_without_settings_follows_the_default(client, proxy, monkeypatch):
    from web.routes import api

    url = "https://coverartarchive.org/release/abc/front-250"
    session = proxy({url: (200, {"Content-Type": "image/jpeg"}, b"jpg")})
    monkeypatch.setattr(api, "load_settings", lambda: None)
    assert _get(client, url).get_data() == b"jpg"
    assert len(session.calls) == 1
