"""The two local databases' data in Settings: one status line each and one clear flow (dataImport.dbDataManager)."""

from __future__ import annotations

import json

import pytest

expect = pytest.importorskip("playwright.sync_api").expect

HISTORY = {"enabled": True, "total_tracks": 12, "total_syncs": 3, "db_size_bytes": 1536}
LOCAL = {"enabled": True, "total_tracks": 40, "total_plays": 250, "db_size_bytes": 2048}


def _json(payload):
    def handler(route, _request):
        route.fulfill(content_type="application/json", body=json.dumps(payload))

    return handler


def _switch_on(page, switch_id: str) -> None:
    """Open Settings and turn the switch on, as a click does (its change shows the database's status)."""
    page.evaluate("window.showSettingsModal()")
    page.wait_for_function("() => window._originalSettings")
    page.evaluate("(id) => { const box = document.getElementById(id); box.checked = true; box.dispatchEvent(new Event('change')) }", switch_id)


@pytest.mark.parametrize(
    ("switch", "status_id", "endpoint", "answer", "line"),
    [
        ("HISTORY_DB_ENABLED", "historyDbStatus", "**/api/history/status", HISTORY, "12 lookups · 3 syncs · 1.5 KB"),
        ("USE_LOCAL_HISTORY_DB", "localHistoryStatus", "**/api/listen-history/status", LOCAL, "40 unique tracks · 250 plays · 2.0 KB"),
    ],
)
def test_each_database_says_what_it_holds_and_its_size(page, switch, status_id, endpoint, answer, line):
    page.route(endpoint, _json(answer))
    _switch_on(page, switch)
    expect(page.locator(f"#{status_id}")).to_have_text(line)


@pytest.mark.parametrize(
    ("switch", "status_id", "endpoint", "answer", "line"),
    [
        ("HISTORY_DB_ENABLED", "historyDbStatus", "**/api/history/status", HISTORY, "12 lookups · 3 syncs · n/a"),
        ("USE_LOCAL_HISTORY_DB", "localHistoryStatus", "**/api/listen-history/status", LOCAL, "40 unique tracks · 250 plays · n/a"),
    ],
)
def test_a_size_the_server_does_not_give_is_the_missing_value_text(page, switch, status_id, endpoint, answer, line):
    # Before, it was "? KB", a second placeholder next to n/a.
    page.route(endpoint, _json({**answer, "db_size_bytes": None}))
    _switch_on(page, switch)
    expect(page.locator(f"#{status_id}")).to_have_text(line)


def test_the_history_tab_and_settings_write_the_same_status_line(page):
    page.route("**/api/history/status", _json(HISTORY))
    page.evaluate("window.switchTab('history')")
    expect(page.locator("#historyDbStatus")).to_have_text("12 lookups · 3 syncs · 1.5 KB")


def test_an_empty_local_history_says_it_is_not_synced_yet(page):
    page.route("**/api/listen-history/status", _json({**LOCAL, "total_tracks": 0}))
    _switch_on(page, "USE_LOCAL_HISTORY_DB")
    expect(page.locator("#localHistoryStatus")).to_have_text("Not yet synced: run a sync to build the local history database.")


@pytest.mark.parametrize(
    ("switch", "action", "endpoint", "status_endpoint", "toast"),
    [
        ("HISTORY_DB_ENABLED", "clearHistory", "**/api/history/clear", "**/api/history/status", "History database cleared"),
        ("USE_LOCAL_HISTORY_DB", "clearLocalHistory", "**/api/listen-history/clear", "**/api/listen-history/status", "Local history cleared"),
    ],
)
def test_clearing_a_database_asks_first_then_clears_it(page, switch, action, endpoint, status_endpoint, toast):
    cleared = []

    def clear(route, request):
        cleared.append(request.method)
        route.fulfill(content_type="application/json", body="{}")

    page.route(endpoint, clear)
    page.route(status_endpoint, _json({"enabled": False}))
    _switch_on(page, switch)
    button = page.locator(f'[data-action="{action}"]')
    settings_page = button.evaluate("el => el.closest('.settings-page').dataset.settingsPage")
    page.locator(f'.settings-nav-item[data-settings-nav="{settings_page}"]').click()
    button.click()
    dialog = page.locator(".modal-overlay.active .modal-footer .btn-danger").last
    expect(dialog).to_be_visible()
    assert cleared == []
    dialog.click()
    page.wait_for_selector(f"#toastContainer .toast.success:has-text({json.dumps(toast)})")
    assert cleared == ["POST"]
