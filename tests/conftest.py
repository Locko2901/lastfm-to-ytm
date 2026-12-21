"""Shared pytest fixtures.

Web fixtures import Flask lazily *inside* the fixture body (never at module
top level) so the default dependency-light unit run - which installs only
``.[dev]`` without the ``web`` extra - is unaffected. Tests that request a web
fixture call ``pytest.importorskip("flask")`` themselves, so they skip cleanly
when the web extra is absent.
"""

from __future__ import annotations

import contextlib

import pytest


@pytest.fixture
def no_network(monkeypatch):
    """Fail the test on any HTTP request or internet socket connection.

    Local Unix sockets stay usable: multiprocessing's forkserver, the default
    start method on Linux since Python 3.14, talks to its server over one.
    """
    import socket

    import requests

    def _blocked(*_args, **_kwargs):
        raise AssertionError("network access attempted in a test")

    def _internet_blocked(connect):
        def guarded(sock, *args, **kwargs):
            if sock.family in (socket.AF_INET, socket.AF_INET6):
                _blocked()
            return connect(sock, *args, **kwargs)

        return guarded

    monkeypatch.setattr(requests.Session, "request", _blocked)
    monkeypatch.setattr(socket.socket, "connect", _internet_blocked(socket.socket.connect))
    monkeypatch.setattr(socket.socket, "connect_ex", _internet_blocked(socket.socket.connect_ex))
    monkeypatch.setattr(socket, "create_connection", _blocked)


class _Stopped(Exception):
    """A sync stopped right after storing a page, as a restart or the Stop button would."""


class LocalHistory:
    """Syncs of a real local history DB from a given listen source.

    ``ingested`` is the time of every listen stored, in the order stored,
    over every sync.
    """

    def __init__(self, path, monkeypatch):
        from src.listens import LocalScrobbleDB

        self.path = path
        self.ingested: list[int] = []
        self._pages = 0
        self._stop_at: int | None = None
        self._monkeypatch = monkeypatch
        ingest = LocalScrobbleDB.ingest_scrobbles

        def recorded(db, page):
            stored = ingest(db, page)
            self.ingested.extend(s.ts for s in page)
            self._pages += 1
            if self._pages == self._stop_at:
                raise _Stopped
            return stored

        monkeypatch.setattr(LocalScrobbleDB, "ingest_scrobbles", recorded)

    def sync(self, source, *, cap=0, stop_after=0):
        """One sync from ``source`` with ``LOCAL_HISTORY_DB_MAX_SCROBBLES=cap``; with ``stop_after`` it stops once it stored that many pages."""
        from src.config import Settings
        from src.workflows import _common

        self._monkeypatch.setattr(_common, "build_source", lambda _settings: source)
        self._stop_at = self._pages + stop_after if stop_after else None
        settings = Settings(local_history_db_file=self.path, local_history_db_max_scrobbles=cap)
        with contextlib.suppress(_Stopped):
            _common.sync_local_history(settings).close()

    def totals(self):
        """The DB's unique tracks, plays and newest listen."""
        from src.listens import LocalScrobbleDB

        db = LocalScrobbleDB(self.path)
        try:
            return db.get_track_count(), db.get_total_plays(), db.get_last_scrobble_uts()
        finally:
            db.close()


@pytest.fixture
def local_history(tmp_path, monkeypatch):
    """Syncs of a real local history DB in ``tmp_path`` (``LocalHistory``)."""
    return LocalHistory(str(tmp_path / "listen_history.db"), monkeypatch)


@pytest.fixture
def web_paths(monkeypatch, tmp_path):
    """Redirect every file the web data/notification layer touches into ``tmp_path``.

    Forces ``_get_settings()`` to return ``None`` so the data layer falls back
    to the (now patched) module-level path constants instead of reading the
    real ``.env``/``Settings``. This keeps each test hermetic: fresh empty
    caches, no shared global state, and no history DB.
    """
    pytest.importorskip("flask")

    from web.services import data, env, notifications

    paths = {
        "ENV_FILE": tmp_path / ".env",
        "BROWSER_JSON_FILE": tmp_path / "browser.json",
        "OVERRIDES_FILE": tmp_path / "search_overrides.json",
        "SEARCH_CACHE_FILE": tmp_path / ".search_cache.json",
        "PLAYLIST_CACHE_FILE": tmp_path / ".playlist_cache.json",
        "TAG_CACHE_FILE": tmp_path / ".tag_cache.json",
        "MBID_CACHE_FILE": tmp_path / ".mbid_cache.json",
        "TAG_OVERRIDES_FILE": tmp_path / "tag_overrides.json",
        "RUN_LOG_FILE": tmp_path / ".last_run_log.json",
        "FAILURE_LOG_FILE": tmp_path / ".last_failure.json",
        "CUSTOM_PLAYLISTS_FILE": tmp_path / "custom_playlists.json",
        "EXPORT_FORMATS_FILE": tmp_path / "export_formats.json",
        "DRY_RUN_PREVIEW_FILE": tmp_path / ".dry_run_preview.json",
    }
    for name, path in paths.items():
        monkeypatch.setattr(data, name, path)

    monkeypatch.setattr(env, "ENV_FILE", paths["ENV_FILE"])
    monkeypatch.setattr(notifications, "_STORE_FILE", tmp_path / ".notifications.json")

    monkeypatch.setattr(data, "_get_settings", lambda: None)
    monkeypatch.setattr(data, "_history_db", None)

    return paths


@pytest.fixture
def flask_app(web_paths, monkeypatch):
    """Return the shared Flask app with a stub secret key (never writes .env)."""
    pytest.importorskip("flask")
    monkeypatch.setenv("FLASK_SECRET_KEY", "test-secret-key")

    from web.app import app

    app.config.update(TESTING=True)
    return app


@pytest.fixture
def client(flask_app):
    """A Flask test client backed by the hermetic ``web_paths`` fixture."""
    return flask_app.test_client()


@pytest.fixture
def rendered(client):
    """An element of the dashboard as the server renders it, by id (``rendered("settingsModal")``), up to its end tag."""
    import re

    page = client.get("/").get_data(as_text=True)

    def element(element_id: str) -> str:
        start = page.rindex("<", 0, page.index(f'id="{element_id}"'))
        tag = re.match(r"<(\w+)", page[start:]).group(1)
        depth = 0
        for match in re.finditer(rf"<(/?){tag}\b", page[start:]):
            depth += -1 if match.group(1) else 1
            if depth == 0:
                return page[start : start + match.end()]
        raise AssertionError(f"no end tag for #{element_id}")

    return element
