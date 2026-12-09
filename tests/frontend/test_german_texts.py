"""Texts the page builds in its scripts reach the catalog and show in German on a German page.

The page's scripts get the German catalog as the server gives it to them (``with_translations``), read
from the ``.po``: the compiled catalogs are not in the repository, so the demo server itself speaks
English in CI.
"""

from __future__ import annotations

import json

import pytest

from ._app import german, with_translations

expect = pytest.importorskip("playwright.sync_api").expect

FAILURE = {
    "has_failure": True,
    "timestamp": "2026-12-08T10:00:00+00:00",
    "error": "",
    "traceback": "Traceback (most recent call last): ...",
    "hint": "Check the token",
    "sync_type": "main",
}


@pytest.fixture
def in_german(page):
    """The dashboard with its scripts' texts in German, and a failed sync to show."""
    page.route("**/api/failure_log", lambda route, _request: route.fulfill(content_type="application/json", body=json.dumps(FAILURE)))
    with_translations(page, german())
    return page


def test_the_failure_details_and_the_banner_speak_german(in_german):
    page = in_german
    banner = page.locator("#syncFailureBanner")
    expect(banner).to_contain_text("Unbekannter Fehler")
    # tooltips.js turns the title into the page's own tooltip.
    assert banner.locator(".failure-banner-close").get_attribute("data-tooltip") == "Ausblenden"
    banner.locator('[data-action="showFailureLogModal"]').click()
    dialog = page.locator("#failureLogModal")
    expect(dialog).to_have_class("modal-overlay active")
    expect(dialog.locator(".failure-traceback-section h4")).to_have_text("Stacktrace")
    expect(dialog.locator(".failure-time strong")).to_have_text("Zeit:")
    expect(dialog.locator(".failure-error")).to_have_text("Fehler: Unbekannter Fehler")
    expect(dialog.locator(".failure-hint")).to_have_text("Hinweis: Check the token")
    expect(dialog.locator(".modal-footer .btn")).to_have_text(["Schließen", "Ausblenden und schließen"])


def test_the_teleporter_and_the_cache_admin_count_what_is_picked_in_german(in_german):
    page = in_german
    page.evaluate("window.showTeleporterModal()")
    page.locator("#teleporter-cache-toggle").click()
    items = page.locator("#teleporter-cache-menu .teleporter-cache-item")
    items.nth(0).click()
    items.nth(1).click()
    expect(page.locator("#teleporter-cache-count")).to_have_text("2 ausgewählt")
    page.evaluate("window.closeModal('teleporterModal')")
    page.evaluate("window.showCacheAdminModal()")
    page.locator("#cacheAdminSearchList .cache-admin-row").first.click()
    expect(page.locator("#cacheAdminSearchSelectedCount")).to_have_text("1 ausgewählt")


def test_the_console_says_why_a_run_did_not_start_in_german(in_german):
    page = in_german
    page.route("**/run_sync", lambda route, _request: route.fulfill(status=409, content_type="application/json", body=json.dumps({"error": "busy"})))
    page.evaluate("() => { import('/static/js/modules/sync.js').then(m => m.runSync()) }")
    expect(page.locator("#syncStatusText")).to_have_text("Fehler: busy")


def test_a_new_override_saves_with_the_german_defaults(in_german):
    page = in_german
    held = []
    page.route("**/override", lambda route, _request: held.append(route))
    page.evaluate("window.showModal('addOverrideModal')")
    page.fill("#add-override-artist", "Artist")
    page.fill("#add-override-title", "Title")
    page.fill("#add-override-video-id", "dQw4w9WgXcQ")
    button = page.locator('#addOverrideForm button[type="submit"]')
    button.click()
    expect(button).to_have_text("Speichert...")
    for _ in range(100):
        if held:
            break
        page.wait_for_timeout(50)
    assert "Override über Web-Dashboard".encode() in held[0].request.post_data_buffer
    held[0].fulfill(status=302, headers={"Location": "/?tab=overrides"})
