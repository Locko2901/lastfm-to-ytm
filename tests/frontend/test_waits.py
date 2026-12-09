"""Waiting on the server: one polling helper (utils.pollUntil) and one event stream helper (events.openStream)."""

from __future__ import annotations

import json

import pytest

expect = pytest.importorskip("playwright.sync_api").expect

POLL = """async ({ answers, options, abortAfterMs }) => {
  const { pollUntil } = await import('/static/js/modules/utils.js')
  const calls = []
  const start = performance.now()
  const controller = new AbortController()
  if (abortAfterMs != null) setTimeout(() => controller.abort(), abortAfterMs)
  let error = null
  let result = null
  try {
    result = await pollUntil(
      async () => {
        calls.push(performance.now() - start)
        const answer = answers[calls.length - 1]
        if (answer === 'throw') throw new Error('broken')
        return answer ?? null
      },
      { ...options, signal: controller.signal },
    )
  } catch (e) {
    error = e.message
  }
  return { result, error, calls: calls.length, first: calls[0] ?? null }
}"""


def _poll(page, answers, abort_after_ms=None, **options):
    return page.evaluate(POLL, {"answers": answers, "options": options, "abortAfterMs": abort_after_ms})


def test_poll_until_returns_the_first_answer_and_asks_no_more(page):
    result = _poll(page, [None, False, {"done": 1}, {"late": 1}], intervalMs=10, tries=10)
    assert result == {"result": {"done": 1}, "error": None, "calls": 3, "first": result["first"]}
    assert result["first"] < 10


def test_poll_until_gives_up_after_its_tries_or_its_deadline(page):
    assert _poll(page, [], intervalMs=10, tries=4)["calls"] == 4
    by_deadline = _poll(page, [], intervalMs=50, deadlineMs=120)
    assert by_deadline["result"] is None
    assert 2 <= by_deadline["calls"] <= 4


def test_poll_until_can_wait_before_asking_stops_when_aborted_and_passes_errors_on(page):
    assert _poll(page, [True], intervalMs=60, tries=3, delayFirst=True)["first"] >= 55
    aborted = _poll(page, [], abort_after_ms=30, intervalMs=1000, tries=5)
    assert aborted == {"result": None, "error": None, "calls": 1, "first": aborted["first"]}
    assert _poll(page, [None, "throw", True], intervalMs=10, tries=5)["error"] == "broken"


def test_open_stream_hands_on_each_event_skips_what_isnt_json_and_closes_on_error(page):
    body = (
        f"event: snapshot\ndata: {json.dumps({'a': 1})}\n\n"
        f"data: {json.dumps({'line': 'one'})}\n\n"
        "data: not json\n\n"
        f"data: {json.dumps({'line': 'two'})}\n\n"
    )
    page.route("**/x/stream", lambda route, _request: route.fulfill(content_type="text/event-stream", body=body))
    result = page.evaluate(
        """async () => {
          const { openStream } = await import('/static/js/modules/events.js')
          const seen = []
          let source
          await new Promise(resolve => {
            source = openStream('/x/stream', {
              snapshot: data => seen.push(['snapshot', data]),
              message: data => seen.push(['message', data]),
              error: () => resolve(),
            })
          })
          return { seen, closed: source.readyState === EventSource.CLOSED }
        }"""
    )
    assert result == {
        "seen": [["snapshot", {"a": 1}], ["message", {"line": "one"}], ["message", {"line": "two"}]],
        "closed": True,
    }


def test_connecting_a_source_waits_for_the_approval(page):
    asked = []

    def finish(route, _request):
        asked.append(1)
        if len(asked) == 1:
            route.fulfill(status=202, content_type="application/json", body=json.dumps({"pending": True}))
        else:
            route.fulfill(content_type="application/json", body=json.dumps({"source_label": "Libre.fm", "user": "someone"}))

    start = {"source_label": "Libre.fm", "auth_url": "https://libre.fm/api/auth/?token=t", "token": "t"}
    page.route("**/api/scrobbler/auth/start", lambda route, _request: route.fulfill(content_type="application/json", body=json.dumps(start)))
    page.route("**/api/scrobbler/auth/finish", finish)
    page.evaluate(
        """() => {
          const box = document.createElement('div')
          box.id = 'testAuth'
          box.className = 'scrobbler-auth'
          box.innerHTML = '<div data-scrobbler-auth-steps hidden></div><button type="button">Connect</button>'
          document.body.appendChild(box)
          import('/static/js/modules/scrobbler.js').then(m => m.scrobblerConnect(box.querySelector('button')))
        }"""
    )
    page.wait_for_selector("#testAuth [data-scrobbler-auth-steps]:not([hidden])")
    page.wait_for_selector("#toastContainer .toast.success:has-text('Connected to Libre.fm as someone')", timeout=15_000)
    assert len(asked) == 2
    assert page.locator("#testAuth [data-scrobbler-auth-steps]").is_hidden()
