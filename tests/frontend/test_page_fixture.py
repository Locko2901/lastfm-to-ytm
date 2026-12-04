"""What the frontend tests' fixtures promise: the page's scripts have run, and no test inherits notifications."""

from __future__ import annotations

import pytest

from ._app import wait_for_app

pytest.importorskip("playwright.sync_api")


def test_the_active_tab_shows_before_app_js_runs_but_the_page_waits_for_it(context, base_url):
    def slow_app(route, _request):
        # The module waits 1.5 s before it runs, as on a busy machine.
        response = route.fetch()
        route.fulfill(response=response, body="await new Promise(r => setTimeout(r, 1500));\n" + response.text())

    context.route("**/static/js/app.js", slow_app)
    page = context.new_page()
    page.goto(base_url)
    page.wait_for_selector(".tabs .tab.active", state="visible")
    assert page.evaluate("typeof window.showSettingsModal") == "undefined"
    wait_for_app(page)
    assert page.evaluate("typeof window.showSettingsModal") == "function"
    page.close()


def _stored(page) -> list:
    return page.evaluate("async () => (await (await fetch('/api/notifications')).json()).notifications")


def test_a_toast_is_kept_as_a_notification(page):
    page.evaluate("import('/static/js/modules/utils.js').then(m => m.showToast('Left behind on purpose', 'error'))")
    for _ in range(50):
        if _stored(page):
            break
        page.wait_for_timeout(100)
    assert [n["message"] for n in _stored(page)] == ["Left behind on purpose"]


def test_the_next_test_starts_with_no_notifications(page):
    # Runs after the test above (file order): the store was emptied in between.
    assert _stored(page) == []
