"""The web's settings reads: defaults when the settings can't be read, and a fresh read in a request replaces the cached one."""

from __future__ import annotations

from types import SimpleNamespace

import pytest


@pytest.mark.usefixtures("web_paths")
def test_the_getters_without_settings():
    from web.services import data

    assert data.is_history_enabled() is False
    assert data.is_scrobbler_enabled() is False
    assert data.is_local_history_enabled() is False
    assert data.get_scrobble_source() is None
    assert data._legacy_min_count() == 10


@pytest.mark.usefixtures("web_paths")
def test_the_getters_read_the_settings(monkeypatch):
    from web.services import data

    fake = SimpleNamespace(
        history_db_enabled=True, scrobbler_enabled=True, use_local_history_db=True, scrobble_source="listenbrainz", tag_min_count=25
    )
    monkeypatch.setattr(data, "_get_settings", lambda: fake)

    assert data.is_history_enabled() is True
    assert data.is_scrobbler_enabled() is True
    assert data.is_local_history_enabled() is True
    assert data.get_scrobble_source() == "listenbrainz"
    assert data._legacy_min_count() == 25


def test_a_fresh_read_in_a_request_replaces_the_settings_it_cached(monkeypatch):
    flask = pytest.importorskip("flask")
    from web.services import data

    before, after = SimpleNamespace(history_db_file="before.db"), SimpleNamespace(history_db_file="after.db")
    env = [before]
    monkeypatch.setattr("src.config.Settings.from_env", lambda: env[0])

    with flask.Flask(__name__).test_request_context():
        assert data.load_settings() is before
        env[0] = after
        assert data.load_settings() is before
        assert data.load_settings(fresh=True) is after
        assert data.load_settings() is after
