"""The scheduler's status: one request feeds the header's auto-sync indicator and Settings' next run."""

from __future__ import annotations

import json

import pytest

expect = pytest.importorskip("playwright.sync_api").expect

STATUS = {"available": True, "enabled": True, "next_run": "2026-05-28T18:30:00+00:00"}


def test_a_save_asks_for_the_scheduler_status_once_and_shows_it_in_both_places(page):
    asked = []

    def status(route, _request):
        asked.append(1)
        route.fulfill(content_type="application/json", body=json.dumps(STATUS))

    page.route("**/api/scheduler/status", status)
    page.evaluate("window.showSettingsModal()")
    page.wait_for_function("() => window._originalSettings")
    page.locator('.settings-nav-item[data-settings-nav="advanced"]').click()
    page.fill("#API_MAX_RETRIES", "7")
    asked.clear()
    page.locator("#settingsForm button[type=submit]").click()
    page.wait_for_selector("#toastContainer .toast.success:has-text('Settings saved')")
    expect(page.locator("#schedulerStatus")).to_contain_text("Automation Active")
    # On the Automation page, which is not the one shown.
    expect(page.locator("#nextRunInfo")).to_have_attribute("style", "display: flex;")
    expect(page.locator("#nextRunTime")).not_to_have_text("…")
    indicator = page.locator("#autoSyncIndicator")
    expect(indicator).not_to_have_class("auto-sync-indicator hidden")
    assert indicator.get_attribute("data-tooltip").startswith("Auto-sync enabled • Next: ")
    page.wait_for_timeout(300)
    # Before, the indicator and Settings each asked.
    assert len(asked) == 1


def test_the_indicator_hides_when_the_scheduler_is_off_or_its_status_fails(page):
    answers = iter([(200, STATUS), (200, {**STATUS, "enabled": False}), (200, STATUS), (500, {"error": "boom"})])

    def status(route, _request):
        code, body = next(answers)
        route.fulfill(status=code, content_type="application/json", body=json.dumps(body))

    page.route("**/api/scheduler/status", status)
    indicator = page.locator("#autoSyncIndicator")
    for hidden in [False, True, False, True]:
        page.evaluate("import('/static/js/modules/utils.js').then(m => m.updateAutoSyncIndicator())")
        expect(indicator).to_have_class("auto-sync-indicator hidden" if hidden else "auto-sync-indicator")
