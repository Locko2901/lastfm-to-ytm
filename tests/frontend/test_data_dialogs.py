"""The two local databases' data in Settings: one status line each and one clear flow (dataImport.dbDataManager)."""

from __future__ import annotations

import json
import re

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


CLEAR_CASES = [
    (
        "HISTORY_DB_ENABLED",
        "clearHistory",
        "**/api/history/clear",
        "**/api/history/status",
        "Clear History Database",
        "This will permanently delete all history data (tracks, syncs, actions). Continue?",
        "History database cleared",
    ),
    (
        "USE_LOCAL_HISTORY_DB",
        "clearLocalHistory",
        "**/api/listen-history/clear",
        "**/api/listen-history/status",
        "Clear Local History",
        "This permanently deletes all locally stored scrobbles and resets the sync watermark. The next sync will read your full listening "
        "history again. Continue?",
        "Local history cleared",
    ),
]


def _ask_to_clear(page, switch, action, endpoint, status_endpoint):
    """Open Settings on the database's switch and click its clear button; returns the requests sent and the question."""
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
    asking = page.locator(".modal-overlay.active").last
    expect(asking.locator("h2")).not_to_have_text("Settings")
    return cleared, page.locator(f"#{asking.get_attribute('id')}")


@pytest.mark.parametrize(("switch", "action", "endpoint", "status_endpoint", "title", "question", "toast"), CLEAR_CASES)
def test_clearing_a_database_asks_first_then_clears_it(page, switch, action, endpoint, status_endpoint, title, question, toast):
    cleared, asking = _ask_to_clear(page, switch, action, endpoint, status_endpoint)
    # The question as it always read: its title, its text, Cancel and the clear button.
    expect(asking.locator("h2")).to_have_text(title)
    expect(asking.locator(".modal-body")).to_have_text(question)
    expect(asking.locator(".modal-footer .btn")).to_have_text(["Cancel", title])
    assert cleared == []
    asking.locator(".modal-footer .btn-danger").click()
    page.wait_for_selector(f"#toastContainer .toast.success:has-text({json.dumps(toast)})")
    assert cleared == ["POST"]
    expect(asking).to_be_hidden()


@pytest.mark.parametrize("case", CLEAR_CASES, ids=["history", "local-history"])
def test_escape_takes_back_only_the_question_and_settings_stay_open(page, case):
    # Before, the question was a dialog of its own and Escape closed it and Settings with it.
    cleared, asking = _ask_to_clear(page, *case[:4])
    page.keyboard.press("Escape")
    expect(asking).to_be_hidden()
    expect(page.locator("#settingsModal")).to_have_class(re.compile(r"\bactive\b"))
    assert cleared == []


CONFIRM_AND_RUN = """async ({ accept, fail, ask }) => {
  const { confirmAndRun } = await import('/static/js/modules/confirm.js')
  const seen = []
  const done = confirmAndRun({
    confirm: ask ? { title: 'Wipe?', message: 'Really?', confirmLabel: 'Wipe' } : undefined,
    run: async () => { seen.push('run'); if (fail) throw new Error('Disk full'); return { n: 3 } },
    done: r => `Wiped ${r.n}`,
    after: r => { seen.push(`after ${r.n}`) },
    failed: e => `Could not wipe: ${e.message}`,
  })
  if (ask) {
    await new Promise(r => setTimeout(r, 50))
    seen.push(document.getElementById('appConfirmTitle').textContent)
    document.getElementById(accept ? 'appConfirmAcceptBtn' : 'appConfirmCancelBtn').click()
  }
  await done
  return { seen, toasts: [...document.querySelectorAll('#toastContainer .toast')].map(t => [t.className, t.textContent.trim()]) }
}"""


@pytest.mark.parametrize(
    ("accept", "fail", "ask", "seen", "toasts"),
    [
        (False, False, True, ["Wipe?"], []),
        (True, False, True, ["Wipe?", "run", "after 3"], [["toast success", "Wiped 3"]]),
        (True, True, True, ["Wipe?", "run"], [["toast error", "Could not wipe: Disk full"]]),
        (False, False, False, ["run", "after 3"], [["toast success", "Wiped 3"]]),
    ],
)
def test_confirm_and_run_asks_sends_and_says_how_it_went(page, accept, fail, ask, seen, toasts):
    page.evaluate("document.getElementById('toastContainer').innerHTML = ''")
    result = page.evaluate(CONFIRM_AND_RUN, {"accept": accept, "fail": fail, "ask": ask})
    assert result == {"seen": seen, "toasts": toasts}
