"""Hidden means hidden: an element with the hidden attribute or class is never displayed, whatever display its component gives it."""

from __future__ import annotations

import pytest

from ._app import wait_for_app

expect = pytest.importorskip("playwright.sync_api").expect

SHOWN_THOUGH_HIDDEN = """() => [...document.querySelectorAll('[hidden], .hidden')]
  .filter(el => getComputedStyle(el).display !== 'none')
  .map(el => el.id || el.className || el.tagName)"""


def test_no_element_marked_hidden_is_displayed(page):
    wait_for_app(page)
    views = ("() => {}", "() => { window.showSettingsModal() }", "() => { window.showSetupWizard() }", "() => { window.showTeleporterModal() }")
    for open_view in views:
        page.evaluate(open_view)
        assert page.evaluate(SHOWN_THOUGH_HIDDEN) == []


def test_the_custom_extension_error_goes_once_the_extension_is_valid(page):
    page.evaluate("() => { window.showCustomExportModal(null) }")
    page.wait_for_selector("#customExportModal.active")
    page.select_option("#customExportExtSelect", "__custom__")
    error = page.locator("#customExportExtError")
    page.fill("#customExportExtCustom", "no good")
    expect(error).to_be_visible()
    page.fill("#customExportExtCustom", "opml")
    expect(error).to_be_hidden()
