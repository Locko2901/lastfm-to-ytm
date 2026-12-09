"""The Sync Console keeps following a run when its stream breaks (Playwright, against the demo server)."""

from __future__ import annotations

import json

import pytest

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


def test_reattaching_after_a_broken_stream_leaves_the_drawer_as_it_was(page):
    held = []

    def sync_output(route, _request):
        if not held:
            held.append(route)
        else:
            route.fulfill(content_type="text/event-stream", body=SSE_RUN)

    page.route("**/sync_output", sync_output)
    page.route("**/api/status", _json({"running": True, "started_at": "2026-12-04T10:00:00Z"}))
    _attach(page)
    page.wait_for_function("() => document.getElementById('syncStatusText').textContent === 'Running...'")
    page.evaluate("document.getElementById('syncDrawer').classList.add('collapsed')")
    page.wait_for_timeout(300)
    held[0].abort()
    page.wait_for_function("() => document.getElementById('syncStatusText').textContent === 'Completed'")
    assert "collapsed" in page.get_attribute("#syncDrawer", "class")
    assert "success" in page.get_attribute("#syncIndicator", "class")


def _end_state(page):
    return page.evaluate(
        """() => ({
          indicator: document.getElementById('syncIndicator').className,
          label: document.getElementById('syncStatusText').textContent,
          run: getComputedStyle(document.getElementById('runSyncBtn')).display !== 'none',
          stop: getComputedStyle(document.getElementById('stopSyncBtn')).display !== 'none',
        })"""
    )


@pytest.mark.parametrize(
    ("dry_run", "exit_code", "indicator", "label"),
    [
        (False, 0, "sync-indicator success", "Completed"),
        (False, 1, "sync-indicator error", "Failed"),
        (True, 0, "sync-indicator success", "Preview ready"),
        (True, 2, "sync-indicator error", "Preview failed"),
    ],
)
def test_a_run_that_ended_says_how_and_offers_run_again(page, dry_run, exit_code, indicator, label):
    end = f"data: {json.dumps({'finished': True, 'exit_code': exit_code})}\n\n"
    page.route("**/run_sync", _json({"status": "started"}))
    page.route("**/sync_output", lambda route, _request: route.fulfill(content_type="text/event-stream", body=end))
    page.route("**/preview_result", _json({"available": False}))
    page.evaluate(f"() => {{ import('/static/js/modules/sync.js').then(m => m.runSync('run.py', null, {{ dryRun: {str(dry_run).lower()} }})) }}")
    page.wait_for_function(f"() => document.getElementById('syncStatusText').textContent === {json.dumps(label)}")
    assert _end_state(page) == {"indicator": indicator, "label": label, "run": True, "stop": False}


def test_a_stopped_run_shows_neither_success_nor_error(page):
    page.route("**/run_sync", _json({"status": "started"}))
    page.route("**/sync_output", lambda _route, _request: None)  # stays open
    page.route("**/stop_sync", _json({"status": "stopped"}))
    page.evaluate("() => { import('/static/js/modules/sync.js').then(m => m.runSync()) }")
    page.wait_for_function("() => document.getElementById('syncStatusText').textContent === 'Running...'")
    assert _end_state(page)["stop"] is True
    page.evaluate("import('/static/js/modules/sync.js').then(m => m.stopSync())")
    page.wait_for_function("() => document.getElementById('syncStatusText').textContent === 'Stopped'")
    assert _end_state(page) == {"indicator": "sync-indicator", "label": "Stopped", "run": True, "stop": False}
    assert page.locator("#reattachSyncBtn").is_hidden()
