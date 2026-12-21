"""One HTML escaping helper (utils.escapeHtml), safe in text and in attributes, at each kind of place that used a copy."""

from __future__ import annotations

import json

import pytest

from ._app import wait_for_app

expect = pytest.importorskip("playwright.sync_api").expect

# Every character that matters in HTML text and in quoted attributes.
TRICKY = """Tom & "Jerry" <b>bold</b> 'x' & &amp;"""


def _json(payload):
    def handler(route, _request):
        route.fulfill(content_type="application/json", body=json.dumps(payload))

    return handler


def test_the_helper_is_safe_in_text_and_in_double_and_single_quoted_attributes(page):
    result = page.evaluate(
        """async (tricky) => {
          const { escapeHtml } = await import('/static/js/modules/utils.js')
          const box = document.createElement('div')
          box.innerHTML = `<span data-a="${escapeHtml(tricky)}" data-b='${escapeHtml(tricky)}'>${escapeHtml(tricky)}</span>`
          const span = box.firstElementChild
          return { text: span.textContent, a: span.dataset.a, b: span.dataset.b, children: span.children.length,
                   nothing: escapeHtml(null) + escapeHtml(undefined), zero: escapeHtml(0) }
        }""",
        TRICKY,
    )
    assert result == {"text": TRICKY, "a": TRICKY, "b": TRICKY, "children": 0, "nothing": "", "zero": "0"}


def test_a_notification_shows_its_message_as_text(page):
    # notifications.js had its own copy. The page gets its notifications twice, from GET /api/notifications
    # and from the event stream's snapshot, and shows whichever comes last. The demo server lives for the
    # whole session and keeps every toast as a notification (a test that fails a request on purpose leaves
    # one), so both answer with this one only, and the test picks its item by id.
    listing = {"notifications": [{"id": 'n-"1"', "type": "info", "message": TRICKY, "created_at": "2026-05-28T10:00:00Z"}], "last_seen_at": None}
    snapshot = f"event: snapshot\ndata: {json.dumps({'notifications': listing})}\n\n"
    page.route("**/api/notifications", _json(listing))
    page.route("**/api/events", lambda route, _request: route.fulfill(content_type="text/event-stream", body=snapshot))
    page.reload()
    wait_for_app(page)
    page.locator("#notifBell").click()
    # The id holds a quote: the item is found by it only if the attribute survived escaping.
    item = page.locator(""".notif-item[data-id='n-"1"']""")
    expect(item).to_have_count(1)
    expect(item.locator(".notif-message")).to_have_text(TRICKY)
    assert item.locator(".notif-message b").count() == 0


def test_a_history_action_keeps_its_text_and_attributes(page):
    # history.js had esc and escAttr: text, data attributes and a link.
    action = {
        "timestamp": "2026-05-28T09:00:00Z",
        "action_type": "blacklist",
        "artist": TRICKY,
        "title": TRICKY,
        "video_id": 'v"1',
        "detail": TRICKY,
        "source": "web",
    }
    page.route("**/api/history/actions*", _json({"actions": [action], "total": 1}))
    page.evaluate("window.switchTab('history')")
    page.locator('[data-history-tab="actions"]').click()
    row = page.locator("#historyActionList .track-item").first
    row.wait_for()
    assert row.get_attribute("data-original-artist") == TRICKY
    assert row.get_attribute("data-original-title") == TRICKY
    assert TRICKY in row.text_content()
    assert row.locator("b").count() == 0


def test_a_tag_suggestion_keeps_what_was_typed(page):
    # tagInput.js had two inline escape chains: the option's data-tag and its text.
    page.evaluate("window.showCustomPlaylistModal()")
    page.wait_for_selector("#customPlaylistModal.active")
    page.locator("#custompl-tags-group .tag-input-field").fill(TRICKY)
    option = page.locator(".tag-input-option-custom").first
    option.wait_for()
    # The search lowercases what was typed (as before); nothing else changes.
    assert option.get_attribute("data-tag") == TRICKY.lower()
    assert option.locator("strong").text_content() == TRICKY.lower()
    assert option.locator("b").count() == 0


def test_an_apprise_url_keeps_its_quotes_in_text_in_its_tooltip_and_in_the_edit_field(page):
    # A place that already used utils.escapeHtml: its text, data-tooltip="..." and value="...".
    url = """ntfy://host/topic?title="Done"&x='1'"""
    page.evaluate("window.showSettingsModal()")
    page.wait_for_selector("#settingsModal.active")
    # Settings load after the dialog opens and render the Apprise list again: set the URL after that.
    page.wait_for_function("() => window._originalSettings")
    page.locator('.settings-nav-item[data-settings-nav="notifications"]').click()
    page.evaluate(
        """async (url) => {
          document.getElementById('APPRISE_URLS').value = url
          const { renderAppriseList } = await import('/static/js/modules/apprise.js')
          renderAppriseList()
        }""",
        url,
    )
    label = page.locator(".apprise-url").first
    assert label.text_content() == url
    assert label.get_attribute("data-tooltip") == url
    label.dblclick()
    assert page.locator(".apprise-edit-input").first.input_value() == url


def test_the_teleporter_preview_shows_the_bundles_file_names_and_date_as_text(page):
    # The bundle is uploaded, so its file names and export date are not ours to trust.
    preview = {"files": [TRICKY, ".env"], "file_count": 2, "exported_at": TRICKY}
    page.route("**/api/teleporter/preview", _json(preview))
    page.evaluate("window.showTeleporterModal()")
    page.wait_for_selector("#teleporterModal.active")
    page.locator("#teleporter-file-input").set_input_files({"name": "backup.bin", "mimeType": "application/octet-stream", "buffer": b"BIN"})
    page.locator("#teleporter-import-password").fill("s3cret-pass")
    page.evaluate("window.teleporterPreview()")
    stats = page.locator("#teleporter-preview-stats")
    expect(stats.locator(".teleporter-file-badge")).to_have_count(2)
    assert stats.locator(".teleporter-file-badge").first.text_content() == TRICKY
    assert TRICKY in stats.locator("p.text-muted").text_content()
    assert stats.locator("b").count() == 0
