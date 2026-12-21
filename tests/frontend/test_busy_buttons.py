"""A button that waits for the server: one helper makes it busy and gives it back as it was (utils.withButtonLoading)."""

from __future__ import annotations

import json

import pytest

from ._app import german, with_translations

expect = pytest.importorskip("playwright.sync_api").expect


def _first_held(page, held: list):
    """The request the test holds, once the page sent it."""
    for _ in range(100):
        if held:
            return held[0]
        page.wait_for_timeout(50)
    raise AssertionError("the request was not sent")


def test_the_helper_restores_the_text_it_changed_also_when_the_work_fails(page):
    result = page.evaluate(
        """async () => {
          const { withButtonLoading } = await import('/static/js/modules/utils.js')
          const box = document.createElement('div')
          box.innerHTML = '<button id="a">Save</button><button id="b"><svg></svg><span>Go</span></button>'
          document.body.appendChild(box)
          const a = box.querySelector('#a')
          const b = box.querySelector('#b')
          const seen = []
          await withButtonLoading(a, 'Saving...', async () => seen.push([a.textContent, a.disabled, a.classList.contains('loading')])).catch(() => {})
          await withButtonLoading(a, 'Saving...', async () => { throw new Error('no') }).catch(() => {})
          await withButtonLoading(b, 'Going...', async () => seen.push([b.innerHTML, b.disabled]), { label: b.querySelector('span') })
          await withButtonLoading(a, null, async () => seen.push([a.textContent, a.disabled]))
          const ran = await withButtonLoading(null, 'x', async () => 'ran')
          return { seen, after: [a.textContent, a.disabled, a.className, b.innerHTML, b.disabled], ran }
        }"""
    )
    assert result["seen"] == [
        ["Saving...", True, True],
        ["<svg></svg><span>Going...</span>", True],
        ["Save", True],
    ]
    assert result["after"] == ["Save", False, "", "<svg></svg><span>Go</span>", False]
    assert result["ran"] == "ran"


def test_the_youtube_music_connect_button_gets_its_own_text_back(page):
    # Before, a failed connect put back the English "Connect" on a German page.
    catalog = german()
    with_translations(page, catalog)
    held = []
    page.route("**/api/auth/submit", lambda route, _request: held.append(route))
    page.evaluate("window.showModal('authModal')")
    button = page.locator("#authConnectBtn")
    label = button.locator(".auth-btn-text")
    # The button's label as the server renders it on a German page (the demo server speaks English in CI).
    label.evaluate("(el, text) => { el.textContent = text }", catalog["Connect"])
    expect(label).to_have_text("Verbinden")
    idle_icon = button.locator(".auth-btn-icon").inner_html()
    page.fill("#authInput", "cookie: x")
    button.click()
    expect(label).to_have_text("Verbindung wird hergestellt...")
    expect(button).to_be_disabled()
    expect(button).to_have_class("btn btn-success loading")
    page.wait_for_function("() => document.querySelector('#authConnectBtn circle') !== null")
    _first_held(page, held).fulfill(content_type="application/json", body=json.dumps({"success": False, "error": "Bad headers"}))
    expect(label).to_have_text("Verbinden")
    expect(button).to_be_enabled()
    expect(button).to_have_class("btn btn-success")
    assert button.locator(".auth-btn-icon").inner_html() == idle_icon


def test_the_setup_wizard_next_button_says_it_saves_and_comes_back(page):
    held = []
    page.route("**/api/setup/init", lambda route, _request: route.fulfill(content_type="application/json", body="{}"))
    page.route("**/api/setup/source", lambda route, _request: held.append(route))
    page.evaluate("window.showSetupWizard()")
    page.wait_for_selector("#setupModal.active")
    page.locator("#setup-listenbrainz-user").fill("someone")
    button = page.locator("#setup-next-btn")
    button.click()
    expect(button).to_have_text("Saving...")
    expect(button).to_be_disabled()
    _first_held(page, held).fulfill(status=500, content_type="application/json", body=json.dumps({"error": "Disk full"}))
    expect(button).to_have_text("Next")
    expect(button).to_be_enabled()
