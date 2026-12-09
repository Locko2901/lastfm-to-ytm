"""The page's requests: one helper reads every JSON answer and says what failed (utils.fetchJson)."""

from __future__ import annotations

import json

import pytest

expect = pytest.importorskip("playwright.sync_api").expect

# What a proxy or a crashed server sends instead of the app's JSON error.
ERROR_PAGE = "<html><body><h1>502 Bad Gateway</h1></body></html>"


def _toast(page, text: str, kind: str = "error") -> None:
    page.wait_for_selector(f"#toastContainer .toast.{kind}:has-text({json.dumps(text)})")


def _answer(status: int, body, content_type: str = "application/json"):
    text = body if isinstance(body, str) else json.dumps(body)

    def handler(route, _request):
        route.fulfill(status=status, content_type=content_type, body=text)

    return handler


def test_fetch_json_says_the_servers_error_else_the_fallback_else_the_status(page):
    page.route("**/x/json-error", _answer(400, {"error": "Name taken"}))
    page.route("**/x/page-error", _answer(502, ERROR_PAGE, "text/html"))
    page.route("**/x/ok", _answer(200, {"ok": True}))
    result = page.evaluate(
        """async () => {
          const { fetchJson } = await import('/static/js/modules/utils.js')
          const fail = p => p.then(() => null, e => ({ message: e.message, status: e.status }))
          return {
            server: await fail(fetchJson('/x/json-error', {}, { fallback: 'Save failed' })),
            fallback: await fail(fetchJson('/x/page-error', {}, { fallback: 'Save failed' })),
            status: await fail(fetchJson('/x/page-error')),
            ok: await fetchJson('/x/ok', {}, { withStatus: true }),
          }
        }"""
    )
    assert result == {
        "server": {"message": "Name taken", "status": 400},
        "fallback": {"message": "Save failed", "status": 502},
        "status": {"message": "HTTP 502", "status": 502},
        "ok": {"status": 200, "data": {"ok": True}},
    }


def test_json_request_sends_its_body_as_json_and_nothing_without_one(page):
    seen = []

    def record(route, request):
        seen.append((request.method, request.headers.get("content-type"), request.post_data))
        route.fulfill(status=200, content_type="application/json", body="{}")

    page.route("**/x/send", record)
    page.evaluate(
        """async () => {
          const { jsonRequest } = await import('/static/js/modules/utils.js')
          await jsonRequest('PUT', '/x/send', { a: 1 })
          await jsonRequest('DELETE', '/x/send')
        }"""
    )
    assert seen == [("PUT", "application/json", '{"a":1}'), ("DELETE", None, None)]


def test_a_server_error_still_shows_the_servers_text(page):
    page.route("**/api/history/backfill", _answer(500, {"error": "History database is disabled"}))
    page.evaluate("import('/static/js/modules/history.js').then(m => m.historyBackfill())")
    _toast(page, "History database is disabled")


def test_an_error_page_instead_of_json_shows_what_failed(page):
    # Before, the toast showed the browser's JSON parse error ("Unexpected token '<' ...").
    page.route("**/api/history/backfill", _answer(502, ERROR_PAGE, "text/html"))
    page.evaluate("import('/static/js/modules/history.js').then(m => m.historyBackfill())")
    _toast(page, "Backfill failed")


def test_the_setup_wizard_says_what_failed_when_the_server_gives_no_reason(page):
    # Before, the toast was empty.
    page.route("**/api/setup/init", _answer(200, {}))
    page.route("**/api/setup/source", _answer(500, {}))
    page.evaluate("window.showSetupWizard()")
    page.wait_for_selector("#setupModal.active")
    page.locator("#setup-listenbrainz-user").fill("someone")
    page.locator("#setup-next-btn").click()
    _toast(page, "Failed to save the listen source")


@pytest.mark.parametrize(
    ("field", "module", "action", "endpoint", "failed"),
    [
        ("WEBHOOK_URL", "settings", "testWebhook", "**/api/webhook/test", "Webhook test failed"),
        ("appriseNewUrl", "apprise", "appriseTestNew", "**/api/apprise/test", "Apprise test failed"),
    ],
)
def test_a_test_notification_says_it_failed_however_it_fails(page, field, module, action, endpoint, failed):
    answers = iter(
        [
            _answer(400, {"error": "Bad URL"}),
            _answer(502, ERROR_PAGE, "text/html"),
            lambda route, _request: route.abort(),
            _answer(200, {"ok": True}),
        ]
    )

    def answer(route, request):
        next(answers)(route, request)

    page.route(endpoint, answer)
    page.evaluate("window.showSettingsModal()")
    page.wait_for_function("() => window._originalSettings")
    page.evaluate("([id, value]) => { document.getElementById(id).value = value }", [field, "json://localhost"])
    send = f"() => {{ import('/static/js/modules/{module}.js').then(m => m.{action}()) }}"
    # The server's error, an error page, a server that can't be reached; then a test that went out.
    for text in ["Bad URL", failed, failed]:
        page.evaluate(send)
        _toast(page, text)
        page.evaluate("document.getElementById('toastContainer').innerHTML = ''")
    page.evaluate(send)
    page.wait_for_selector("#toastContainer .toast.success")
