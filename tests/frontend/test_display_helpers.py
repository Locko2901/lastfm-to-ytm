"""Display helpers the dashboard shares: track labels."""

from __future__ import annotations

import json

import pytest

expect = pytest.importorskip("playwright.sync_api").expect


def _json(payload, status=200):
    def handler(route, _request):
        route.fulfill(status=status, content_type="application/json", body=json.dumps(payload))

    return handler


def _open_seed_picker(page, mode: str) -> None:
    page.evaluate("window.showCustomPlaylistModal()")
    page.wait_for_selector("#customPlaylistModal.active")
    page.select_option("#custompl-kind", "discovery")
    page.locator("#custompl-discovery-auto").uncheck()
    page.select_option("#custompl-discovery-seed", mode)
    page.locator("#custompl-seed-search").focus()


def test_a_track_label_joins_artist_and_title_with_a_middle_dot(page):
    page.route("**/api/discovery/seed-options", _json({"artists": [], "tracks": [{"artist": "Jay-Z", "title": "99 Problems"}], "source": "history"}))
    page.evaluate("window.showBlacklistModal('Jay-Z', '99 Problems', 'playlist')")
    assert page.input_value("#blacklist-display") == "Jay-Z · 99 Problems"
    page.evaluate("window.closeModal('blacklistModal')")

    _open_seed_picker(page, "tracks")
    option = page.locator("#custompl-seed-dropdown .tag-input-option")
    expect(option).to_have_text(["Jay-Z · 99 Problems"])
    option.dispatch_event("mousedown")
    expect(page.locator("#custompl-seed-pills .tag-input-pill")).to_have_text(["Jay-Z · 99 Problems"])
