"""The Sync Console keeps following a run when its stream breaks (Playwright, against the demo server)."""

from __future__ import annotations

import json

LINE = "Tag progress: 425/885 new tracks looked up"
SSE_RUN = f"data: {json.dumps({'line': LINE})}\n\ndata: {json.dumps({'finished': True, 'exit_code': 0})}\n\n"


def _json(payload):
    def handler(route, _request):
        route.fulfill(content_type="application/json", body=json.dumps(payload))

    return handler


def _attach(page):
    page.evaluate("import('/static/js/modules/sync.js').then(m => m.reattachRunningSync())")


def test_a_broken_stream_reattaches_to_the_running_sync(page):
    streams = []

    def sync_output(route, _request):
        streams.append(route.request.url)
        if len(streams) == 1:
            route.abort()  # a proxy cut the quiet stream
        else:
            route.fulfill(content_type="text/event-stream", body=SSE_RUN)

    page.route("**/sync_output", sync_output)
    page.route("**/api/status", _json({"running": True, "started_at": "2026-12-04T10:00:00Z", "output": []}))
    _attach(page)

    page.wait_for_function("() => document.getElementById('syncStatusText').textContent === 'Completed'")
    assert len(streams) == 2
    assert LINE in page.text_content("#syncOutput")
    assert page.locator("#reattachSyncBtn").is_hidden()


def test_connection_lost_only_when_the_server_knows_no_run_and_reconnect_tries_again(page):
    status = {"running": True, "started_at": "2026-12-04T10:00:00Z"}
    held = []

    def sync_output(route, _request):
        if not held:
            held.append(route)  # stays open until the test breaks it
        else:
            route.fulfill(content_type="text/event-stream", body=SSE_RUN)

    page.route("**/sync_output", sync_output)
    page.route("**/api/status", lambda route, _request: route.fulfill(content_type="application/json", body=json.dumps(status)))
    _attach(page)
    page.wait_for_function("() => document.getElementById('syncStatusText').textContent === 'Running...'")
    page.wait_for_timeout(300)
    # The server restarted meanwhile: it knows no run, so there is nothing to reattach to.
    status.update({"running": False, "started_at": None})
    held[0].abort()
    page.wait_for_function("() => document.getElementById('syncStatusText').textContent === 'Connection lost'")
    reconnect = page.locator("#reattachSyncBtn")
    assert reconnect.is_visible()

    status.update({"running": True, "started_at": "2026-12-04T10:00:00Z"})
    reconnect.click()
    page.wait_for_function("() => document.getElementById('syncStatusText').textContent === 'Completed'")
    assert reconnect.is_hidden()
