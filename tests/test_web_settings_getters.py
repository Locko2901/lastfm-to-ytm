"""The web's small settings getters fall back to a default when the settings can't be read."""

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
