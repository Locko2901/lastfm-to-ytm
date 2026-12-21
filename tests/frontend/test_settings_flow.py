"""The settings flow on an install that still reads Last.fm (Playwright).

Each test runs its own demo server on a stand-in ``.env`` that it reads back
after every save, like a real install. ListenBrainz is a fake on the loopback
that answers validate-token; nothing leaves the machine. The Last.fm values
are stand-ins: no request goes to Last.fm (the browser stubs now playing).
"""

from __future__ import annotations

import json
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import TYPE_CHECKING

import pytest

from ._app import wait_for_app

expect = pytest.importorskip("playwright.sync_api").expect

if TYPE_CHECKING:
    from collections.abc import Iterator

LB_TOKEN = "demo-token"
LB_USER = "demo_user"
LASTFM_USER = "lastfm_demo"
LASTFM_ENV = (
    "SCROBBLE_SOURCE=lastfm\n"
    f"AUDIOSCROBBLER_USER={LASTFM_USER}\n"
    "AUDIOSCROBBLER_API_KEY=stand-in-api-key\n"
    "AUDIOSCROBBLER_API_SECRET=stand-in-api-secret\n"
    "AUDIOSCROBBLER_SESSION_KEY=stand-in-session-key\n"
    f"AUDIOSCROBBLER_SESSION_USER={LASTFM_USER}\n"
    "LISTENBRAINZ_USER=\n"
    "LISTENBRAINZ_API_URL={lb_url}\n"
)
# The demo stubs that keep the page off the network, without the ones these tests exercise.
LIVE_ROUTES = ("**/api/settings",)
# Every toast the page shows, kept after it fades (a slow machine can miss a toast that is already gone).
TOAST_LOG = """
window.__toasts = [];
new MutationObserver(records => {
  for (const record of records)
    for (const node of record.addedNodes)
      if (node.classList && node.classList.contains("toast")) window.__toasts.push(node.textContent);
}).observe(document, { childList: true, subtree: true });
"""


class _FakeListenBrainz(BaseHTTPRequestHandler):
    """``GET /1/validate-token``: valid for ``LB_TOKEN`` (user ``LB_USER``), invalid for anything else."""

    def do_GET(self) -> None:
        if not self.path.startswith("/1/validate-token"):
            self.send_error(404)
            return
        token = self.headers.get("Authorization", "").removeprefix("Token ").strip()
        body = {"code": 200, "valid": True, "user_name": LB_USER} if token == LB_TOKEN else {"code": 200, "valid": False}
        data = json.dumps(body).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *_args: object) -> None:
        pass


@pytest.fixture(scope="module")
def listenbrainz() -> Iterator[str]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), _FakeListenBrainz)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}"
    finally:
        server.shutdown()


@pytest.fixture
def lastfm_install(_demo, listenbrainz) -> Iterator[str]:
    """A demo server for an install that reads Last.fm with a connected session."""
    port = _demo._find_free_port()
    proc = _demo.start_server(port, LASTFM_ENV.format(lb_url=listenbrainz), live_env=True)
    threading.Thread(target=lambda: proc.stdout and proc.stdout.read(), daemon=True).start()
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except Exception:
            proc.kill()


def _fulfil_json(payload: object):
    body = json.dumps(payload)

    def handler(route, _request) -> None:
        route.fulfill(content_type="application/json", body=body)

    return handler


@pytest.fixture
def flow_page(browser, _demo, lastfm_install):
    ctx = browser.new_context(viewport=_demo.VIEWPORT, device_scale_factor=1)
    ctx.route("**/*", lambda route: route.continue_() if route.request.url.startswith(lastfm_install) else route.abort())
    for pattern, payload in _demo.ROUTE_STUBS.items():
        if pattern not in LIVE_ROUTES:
            ctx.route(pattern, _fulfil_json(payload))
    ctx.add_init_script(_demo._DATE_FREEZE_SCRIPT)
    ctx.add_init_script(TOAST_LOG)
    page = ctx.new_page()
    page.set_default_timeout(8_000)
    page.goto(lastfm_install)
    page.wait_for_selector(".tabs .tab.active", state="visible")
    wait_for_app(page)
    yield page
    ctx.close()


def open_settings(page, nav: str = "general") -> None:
    page.evaluate("window.showSettingsModal()")
    page.wait_for_selector("#settingsModal.active", state="visible")
    page.wait_for_function("() => window._originalSettings && document.getElementById('SCROBBLE_SOURCE').value")
    page.locator(f'.settings-nav-item[data-settings-nav="{nav}"]').click()


def token_status(page):
    return page.locator(".scrobbler-auth", has=page.locator("#listenbrainzTokenInput")).locator(".auth-status-text")


def session_status(page):
    return page.locator('.scrobbler-auth[data-show-if="SCROBBLE_SOURCE=librefm|lastfm"] .auth-status-text')


def toast(page, text: str) -> str:
    """The first toast that said ``text``, waiting for it."""
    handle = page.wait_for_function("t => window.__toasts.find(x => x.includes(t))", arg=text)
    return str(handle.json_value())


def saved(page) -> dict:
    return page.evaluate("async () => (await fetch('/api/settings')).json()")


def save(page) -> None:
    with page.expect_response(lambda r: r.url.endswith("/api/settings") and r.request.method == "POST") as response:
        page.locator("#settingsForm button[type=submit]").click()
    assert response.value.ok


def test_the_status_belongs_to_the_source_picked_in_settings(flow_page):
    page = flow_page
    open_settings(page)
    page.wait_for_function(f"() => document.body.textContent.includes('Connected as {LASTFM_USER}')")
    expect(session_status(page)).to_have_text(f"Connected as {LASTFM_USER}")

    page.select_option("#SCROBBLE_SOURCE", "listenbrainz")
    expect(token_status(page)).to_have_text("Not connected: paste your user token")
    assert token_status(page).is_visible()
    assert page.locator(".scrobbler-auth", has=page.locator("#listenbrainzTokenInput")).locator("[data-scrobbler-disconnect]").is_hidden()

    page.select_option("#SCROBBLE_SOURCE", "librefm")
    expect(session_status(page)).to_have_text("Not connected")

    page.select_option("#SCROBBLE_SOURCE", "lastfm")
    expect(session_status(page)).to_have_text(f"Connected as {LASTFM_USER}")
    assert saved(page)["SCROBBLE_SOURCE"] == "lastfm"


def test_connect_works_before_the_source_and_username_are_saved(flow_page):
    page = flow_page
    open_settings(page)
    page.select_option("#SCROBBLE_SOURCE", "listenbrainz")
    assert page.input_value("#LISTENBRAINZ_USER") == ""
    page.fill("#listenbrainzTokenInput", LB_TOKEN)
    page.locator('[data-action="scrobblerConnectToken"][data-token-input="listenbrainzTokenInput"]').click()

    page.wait_for_function(f"() => document.getElementById('LISTENBRAINZ_USER').value === '{LB_USER}'")
    expect(token_status(page)).to_have_text(f"Connected as {LB_USER}")
    toast(page, "Save the settings to use this listen source")
    assert saved(page)["SCROBBLE_SOURCE"] == "lastfm"

    save(page)
    values = saved(page)
    assert (values["SCROBBLE_SOURCE"], values["LISTENBRAINZ_USER"]) == ("listenbrainz", LB_USER)
    assert page.locator("#settingsModal.active").is_visible()
    expect(token_status(page)).to_have_text(f"Connected as {LB_USER}")


def test_a_token_of_another_account_than_the_username_is_refused(flow_page):
    page = flow_page
    open_settings(page)
    page.select_option("#SCROBBLE_SOURCE", "listenbrainz")
    page.fill("#LISTENBRAINZ_USER", "someone_else")
    page.fill("#listenbrainzTokenInput", LB_TOKEN)
    page.locator('[data-action="scrobblerConnectToken"][data-token-input="listenbrainzTokenInput"]').click()

    assert LB_USER in toast(page, "someone_else")
    expect(token_status(page)).to_have_text("Not connected: paste your user token")
    status = page.evaluate("async () => (await fetch('/api/scrobbler/status')).json()")
    assert status["connections"]["listenbrainz"]["connected"] is False


def test_the_lastfm_notice_follows_the_saved_source_without_a_reload(flow_page):
    page = flow_page
    notice = page.locator("#unsupportedSourceNotice")
    assert notice.is_visible()

    open_settings(page)
    page.select_option("#SCROBBLE_SOURCE", "listenbrainz")
    page.fill("#LISTENBRAINZ_USER", LB_USER)
    save(page)
    notice.wait_for(state="detached")
    assert page.evaluate("document.body.dataset.listenSource") == "listenbrainz"

    page.select_option("#SCROBBLE_SOURCE", "lastfm")
    save(page)
    notice.wait_for(state="attached")

    # Dismissed, it stays away for its 30 days, also across switches.
    page.evaluate("document.querySelector('#unsupportedSourceNotice [data-action=dismissNotice]').click()")
    assert notice.count() == 0
    page.select_option("#SCROBBLE_SOURCE", "listenbrainz")
    save(page)
    page.select_option("#SCROBBLE_SOURCE", "lastfm")
    save(page)
    page.wait_for_timeout(500)
    assert notice.count() == 0


def test_save_keeps_the_dialog_open_and_sends_only_what_changed(flow_page):
    page = flow_page
    open_settings(page, "advanced")
    scroller = page.locator(".settings-pages")
    page.fill("#API_MAX_RETRIES", "4")
    # And one on another page that asks for a reload (the date format), so its banner shows behind the dialog.
    page.evaluate("document.getElementById('DATE_FORMAT').value = 'DMY'")
    scroller.evaluate("el => { el.scrollTop = 120 }")
    before = scroller.evaluate("el => el.scrollTop")

    with page.expect_request(lambda r: r.url.endswith("/api/settings") and r.method == "POST") as request:
        page.locator("#settingsForm button[type=submit]").click()
    assert request.value.post_data_json == {"API_MAX_RETRIES": "4", "DATE_FORMAT": "DMY"}
    toast(page, "Settings saved")

    assert page.locator("#settingsModal.active").is_visible()
    assert page.locator('.settings-nav-item.active[data-settings-nav="advanced"]').count() == 1
    assert scroller.evaluate("el => el.scrollTop") == before
    assert page.locator("#reloadBanner").count() == 1
    assert page.locator("#restartBanner").count() == 0

    posts = []
    page.on("request", lambda r: posts.append(r) if r.url.endswith("/api/settings") and r.method == "POST" else None)
    page.locator("#settingsForm button[type=submit]").click()
    toast(page, "No changes to save")
    assert posts == []

    page.locator('#settingsForm [data-action="closeSettingsModal"]').click()
    assert page.locator("#settingsModal.active").count() == 0
    assert page.locator("#appConfirmModal.active").count() == 0
    assert saved(page)["API_MAX_RETRIES"] == "4"


def test_a_click_beside_the_dialog_does_not_close_it(flow_page):
    page = flow_page
    open_settings(page)
    page.mouse.click(5, 5)
    assert page.locator("#settingsModal.active").is_visible()


def test_the_restart_button_asks_first(flow_page):
    page = flow_page
    restarts = []
    page.on("request", lambda r: restarts.append(r) if r.url.endswith("/api/restart") else None)
    open_settings(page, "advanced")
    button = page.locator("#restartServerBtn")

    button.click()
    page.wait_for_selector("#appConfirmModal.active", state="visible")
    assert page.text_content("#appConfirmTitle") == "Restart the server?"
    assert "sync is running" not in page.text_content("#appConfirmMessage")
    page.locator("#appConfirmCancelBtn").click()
    assert restarts == []

    page.route("**/api/status", lambda route: route.fulfill(content_type="application/json", body='{"running": true}'))
    button.click()
    page.wait_for_selector("#appConfirmModal.active", state="visible")
    assert "A sync is running right now" in page.text_content("#appConfirmMessage")

    # The demo runs Flask without a reloader: the server says it can't restart itself, and the button comes back.
    page.locator("#appConfirmAcceptBtn").click()
    toast(page, "can't restart itself")
    assert len(restarts) == 1
    assert button.text_content() == "Restart server"
    assert button.is_enabled()


def test_a_restart_waits_for_a_new_server_process(flow_page):
    page = flow_page
    answers = iter(["old", "old", "new"])
    page.route("**/api/restart", lambda route: route.fulfill(content_type="application/json", body='{"status": "restarting", "instance": "old"}'))
    page.route(
        "**/api/healthz",
        lambda route: route.fulfill(content_type="application/json", body=json.dumps({"status": "ok", "instance": next(answers, "new")})),
    )
    open_settings(page, "advanced")
    page.locator("#restartServerBtn").click()
    page.locator("#appConfirmAcceptBtn").click()
    page.locator("[data-restart-state]").wait_for(state="visible")
    assert page.locator("#restartServerBtn").text_content() == "Restarting..."
    with page.expect_navigation(timeout=15_000):
        pass
    page.wait_for_selector(".tabs .tab.active", state="visible")
    wait_for_app(page)


def test_a_setting_every_run_reads_fresh_asks_for_no_restart(flow_page):
    page = flow_page
    open_settings(page, "ranking")
    page.fill("#RECENCY_MIN_PLAYS", "3")
    save(page)
    toast(page, "Settings saved")
    assert page.locator("#restartBanner").count() == 0


def test_the_log_level_shows_the_level_in_use_and_a_save_leaves_it_out(flow_page):
    # The stand-in .env has no LOG_LEVEL: the app logs at INFO, not at the select's first option.
    page = flow_page
    open_settings(page, "advanced")
    assert page.input_value("#LOG_LEVEL") == "INFO"
    page.fill("#API_MAX_RETRIES", "5")
    with page.expect_request(lambda r: r.url.endswith("/api/settings") and r.method == "POST") as request:
        page.locator("#settingsForm button[type=submit]").click()
    assert request.value.post_data_json == {"API_MAX_RETRIES": "5"}


def test_a_saved_schedule_applies_at_once_with_no_restart(flow_page):
    page = flow_page
    page.context.unroute("**/api/scheduler/status")  # the demo server's own scheduler answers
    open_settings(page, "automation")
    next_run = page.locator("#nextRunTime")
    expect(page.locator("#nextRunInfo")).to_be_hidden()

    page.locator("#AUTO_SYNC_ENABLED").check()
    page.select_option("#AUTO_SYNC_TYPE", "interval")
    page.fill("#AUTO_SYNC_INTERVAL_HOURS", "6")
    save(page)
    toast(page, "Settings saved")
    expect(page.locator("#nextRunInfo")).to_be_visible()
    expect(next_run).not_to_have_text("…")
    first = next_run.text_content()
    expect(page.locator("#autoSyncIndicator")).not_to_have_class(re.compile(r"\bhidden\b"))
    assert page.locator("#restartBanner").count() == 0

    page.fill("#AUTO_SYNC_INTERVAL_HOURS", "2")
    save(page)
    expect(next_run).not_to_have_text(first)
    status = page.evaluate("async () => (await fetch('/api/scheduler/status')).json()")
    assert status["enabled"] is True and status["interval_hours"] == 2
    assert page.locator("#restartBanner").count() == 0
