"""The standing notices are rendered again after a save (notices.refreshNotices, through utils.refreshPanel)."""

from __future__ import annotations

import pytest

expect = pytest.importorskip("playwright.sync_api").expect


def _notice(name: str) -> str:
    return (
        f'<div class="auth-required-banner warning-box standing-notice" data-notice="{name}" data-dismiss-days="1">'
        f'<div class="auth-banner-content"><span>{name}</span><button class="auth-banner-close" data-action="dismissNotice">x</button></div></div>'
    )


def _refresh(page) -> None:
    page.evaluate("import('/static/js/modules/notices.js').then(m => m.refreshNotices())")


def test_the_notices_follow_the_server_and_a_dismissed_one_stays_away(page):
    answers = [(200, _notice("first") + _notice("second")), (500, "<h1>Server error</h1>")]

    def panel(route, _request):
        status, body = answers.pop(0)
        route.fulfill(status=status, content_type="text/html", body=body)

    page.route("**/api/panel/notices", panel)
    page.evaluate("localStorage.setItem('notice-dismissed:first', String(Date.now() + 86400000))")
    _refresh(page)
    notices = page.locator("#standingNotices .standing-notice")
    expect(notices).to_have_count(1)
    expect(notices).to_have_attribute("data-notice", "second")
    # A failed render leaves the notices as they were.
    _refresh(page)
    page.wait_for_timeout(300)
    expect(notices).to_have_count(1)
    assert answers == []


def test_refresh_panel_fills_the_element_it_is_given(page):
    page.route("**/api/panel/x", lambda route, _request: route.fulfill(content_type="text/html", body="<p>fresh</p>"))
    result = page.evaluate(
        """async () => {
          const { refreshPanel } = await import('/static/js/modules/utils.js')
          const box = document.createElement('div')
          box.id = 'pkgGBox'
          box.innerHTML = '<p>old</p>'
          document.body.appendChild(box)
          return { filled: await refreshPanel('x', { into: 'pkgGBox' }), html: box.innerHTML, missing: await refreshPanel('x', { into: 'nowhere' }) }
        }"""
    )
    assert result == {"filled": True, "html": "<p>fresh</p>", "missing": False}
