"""The browser's storage through one guarded helper (utils.storageGet/storageSet): blocked storage breaks nothing."""

from __future__ import annotations

import pytest

from ._app import wait_for_app

expect = pytest.importorskip("playwright.sync_api").expect

# What a browser that blocks storage (cookies off, some private windows) does: reading it throws.
BLOCK_STORAGE = """
for (const name of ["localStorage", "sessionStorage"]) {
  Object.defineProperty(window, name, { get() { throw new DOMException("The operation is insecure.", "SecurityError") }, configurable: true })
}
"""


def test_the_dashboard_works_where_the_browser_blocks_storage(page):
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.context.add_init_script(BLOCK_STORAGE)
    page.reload()
    page.wait_for_selector(".tabs .tab.active", state="visible")
    wait_for_app(page)
    # The start went through to its end (the tag inputs are the last thing it sets up).
    page.wait_for_selector("#custompl-tags-group .tag-input-field", state="attached")
    page.evaluate("window.showSettingsModal()")
    page.wait_for_function("() => window._originalSettings")
    page.locator('.settings-nav-item[data-settings-nav="appearance"]').click()
    expect(page.locator("#theme-select")).to_have_value("dark")
    page.select_option("#theme-select", "light")
    assert page.get_attribute("html", "data-theme") == "light"
    page.locator(".settings-page.active .settings-section-title .settings-section-toggle").first.click()
    assert errors == []


def test_the_helpers_keep_values_and_remove_them(page):
    result = page.evaluate(
        """async () => {
          const { storageGet, storageSet } = await import('/static/js/modules/utils.js')
          storageSet('pkg-g-test', 42)
          storageSet('pkg-g-test', 'tab', { session: true })
          const kept = [storageGet('pkg-g-test'), storageGet('pkg-g-test', { session: true })]
          storageSet('pkg-g-test', null)
          storageSet('pkg-g-test', null, { session: true })
          return { kept, gone: [storageGet('pkg-g-test'), storageGet('pkg-g-test', { session: true })] }
        }"""
    )
    assert result == {"kept": ["42", "tab"], "gone": [None, None]}
