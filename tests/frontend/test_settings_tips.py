"""Settings: each setting's explanation behind a question mark beside its name (Playwright, demo server)."""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlparse

import pytest

expect = pytest.importorskip("playwright.sync_api").expect

ROOT = Path(__file__).resolve().parents[2]
DOCS_URL = "https://locko2901.github.io/scrobble-sync/"


def open_settings(page, nav: str = "general") -> None:
    page.evaluate("window.showSettingsModal()")
    page.wait_for_selector("#settingsModal.active", state="visible")
    page.locator(f'.settings-nav-item[data-settings-nav="{nav}"]').click()


def tip_button(page, control_id: str):
    """The question mark of the row whose control is ``control_id``."""
    return page.locator(f".form-group:has(#{control_id}) .tip-btn")


def tip_of(page, button):
    return page.locator(f"#{button.get_attribute('aria-controls')}")


def rect(locator) -> dict:
    return locator.evaluate("el => { const r = el.getBoundingClientRect(); return {left: r.left, top: r.top, right: r.right, bottom: r.bottom} }")


def inside(inner: dict, outer: dict) -> bool:
    return inner["left"] >= outer["left"] and inner["right"] <= outer["right"] and inner["top"] >= outer["top"] and inner["bottom"] <= outer["bottom"]


def test_every_explanation_is_a_tip_and_only_the_state_stays_in_sight(page):
    open_settings(page)
    left = page.eval_on_selector_all(
        "#settingsModal .form-hint:not(.tip-words), #settingsModal .settings-help:not(.tip-words)",
        "els => els.filter(e => !('stays' in e.dataset)).map(e => e.textContent.trim())",
    )
    assert left == []
    buttons = page.locator("#settingsModal .tip-btn")
    assert buttons.count() >= 75
    assert page.locator("#settingsModal .tip .tip-more").count() == buttons.count()
    # The source picker's notes and the warnings stay; "Configured" and the token's status too.
    assert page.locator('[data-show-if="SCROBBLE_SOURCE=lastfm"].source-unsupported').count() == 1
    assert page.locator("#settingsModal [data-scrobbler-auth-status] .tip").count() == 0


def test_the_question_mark_is_a_named_button_tied_to_its_control(page):
    open_settings(page, "ranking")
    button = tip_button(page, "RECENCY_PLAY_WEIGHT")
    assert button.evaluate("el => el.tagName") == "BUTTON"
    assert button.get_attribute("aria-label") == "About Play Weight (0.0-1.0)"
    words = page.locator(f"#{button.get_attribute('aria-describedby')}")
    assert "pure play count" in words.text_content()
    described = page.get_attribute("#RECENCY_PLAY_WEIGHT", "aria-describedby").split()
    assert words.get_attribute("id") in described
    assert tip_of(page, button).locator(".tip-more").get_attribute("href") == f"{DOCS_URL}configuration/#recency-play-weight"


def test_hover_opens_a_tip_and_leaving_closes_it(page):
    open_settings(page, "ranking")
    button = tip_button(page, "RECENCY_PLAY_WEIGHT")
    tip = tip_of(page, button)
    expect(tip).to_be_hidden()
    button.hover()
    expect(tip).to_be_visible()
    assert button.get_attribute("aria-expanded") == "true"
    page.mouse.move(5, 5)
    expect(tip).to_be_hidden()


def test_keyboard_focus_opens_a_tip(page):
    open_settings(page, "ranking")
    page.focus("#RECENCY_HALF_LIFE_HOURS")
    page.keyboard.press("Tab")
    button = tip_button(page, "RECENCY_PLAY_WEIGHT")
    expect(button).to_be_focused()
    expect(tip_of(page, button)).to_be_visible()
    page.keyboard.press("Tab")
    page.keyboard.press("Tab")
    expect(tip_of(page, button)).to_be_hidden()


def test_a_click_keeps_a_tip_open_until_esc_or_a_click_elsewhere(page):
    open_settings(page, "ranking")
    button = tip_button(page, "RECENCY_PLAY_WEIGHT")
    tip = tip_of(page, button)
    button.click()
    page.mouse.move(5, 5)
    page.wait_for_timeout(400)
    expect(tip).to_be_visible()
    page.keyboard.press("Escape")
    expect(tip).to_be_hidden()
    assert page.locator("#settingsModal.active").is_visible(), "Esc closes the tip, not Settings"

    button.click()
    expect(tip).to_be_visible()
    page.locator(".settings-nav").click(position={"x": 20, "y": 300})
    expect(tip).to_be_hidden()


def test_one_tip_at_a_time(page):
    open_settings(page, "ranking")
    first, second = tip_button(page, "RECENCY_HALF_LIFE_HOURS"), tip_button(page, "RECENCY_PLAY_WEIGHT")
    first.click()
    second.hover()
    expect(tip_of(page, second)).to_be_visible()
    expect(tip_of(page, first)).to_be_hidden()
    first.click()
    expect(page.locator("#settingsModal .tip.visible")).to_have_count(1)


def test_a_section_line_is_a_tip_beside_its_heading_and_its_click_keeps_the_section_open(page):
    open_settings(page, "automation")
    section = page.locator('[data-settings-section="scrobbler"]')
    button = section.locator(":scope > .settings-section-title .tip-btn")
    assert button.get_attribute("aria-label") == "About History Scrobbler"
    button.click()
    expect(tip_of(page, button)).to_be_visible()
    assert "collapsed" not in section.get_attribute("class").split()
    assert tip_of(page, button).locator(".tip-more").get_attribute("href") == f"{DOCS_URL}scrobbler/"
    # The heading's name still folds the section, from the keyboard too.
    toggle = section.locator(".settings-section-toggle")
    assert toggle.get_attribute("role") == "button"
    toggle.focus()
    page.keyboard.press("Enter")
    expect(section).to_have_class(re.compile(r"\bcollapsed\b"))
    page.keyboard.press("Enter")


def _open_every_tip_and_check_it_stays_inside(page) -> int:
    checked = 0
    for nav in page.eval_on_selector_all(".settings-nav-item", "els => els.map(e => e.dataset.settingsNav)"):
        page.locator(f'.settings-nav-item[data-settings-nav="{nav}"]').click()
        buttons = page.locator(f'.settings-page[data-settings-page="{nav}"] .tip-btn:visible')
        for i in range(buttons.count()):
            button = buttons.nth(i)
            button.scroll_into_view_if_needed()
            button.click()
            tip = tip_of(page, button)
            expect(tip).to_be_visible()
            box = rect(tip)
            dialog = rect(page.locator("#settingsModal .modal"))
            window = {"left": 0, "top": 0, "right": page.viewport_size["width"], "bottom": page.viewport_size["height"]}
            assert inside(box, dialog), (nav, i, box, dialog)
            assert inside(box, window), (nav, i, box, window)
            page.keyboard.press("Escape")
            checked += 1
    return checked


def test_every_tip_stays_inside_the_dialog_and_the_window_at_1440(page):
    page.set_viewport_size({"width": 1440, "height": 900})
    open_settings(page)
    assert _open_every_tip_and_check_it_stays_inside(page) >= 60


def test_every_tip_stays_inside_at_phone_width(page):
    page.set_viewport_size({"width": 390, "height": 844})
    open_settings(page)
    assert _open_every_tip_and_check_it_stays_inside(page) >= 60


@pytest.fixture(scope="module")
def built_docs(tmp_path_factory) -> Path:
    pytest.importorskip("mkdocs")
    site = tmp_path_factory.mktemp("site")
    subprocess.run([sys.executable, "-m", "mkdocs", "build", "--quiet", "-d", str(site)], cwd=ROOT, check=True, capture_output=True)
    return site


def test_every_docs_link_a_tip_makes_points_at_an_anchor_in_the_built_docs(page, built_docs):
    open_settings(page)
    links = page.eval_on_selector_all("#settingsModal .tip-more", "els => els.map(e => e.href)")
    assert len(links) >= 75
    missing = []
    for link in sorted(set(links)):
        assert link.startswith(DOCS_URL), link
        parsed = urlparse(link)
        page_dir = parsed.path.removeprefix(urlparse(DOCS_URL).path).strip("/")
        html_file = built_docs / page_dir / "index.html"
        if not html_file.exists():
            missing.append(f"{link}: no page")
            continue
        if parsed.fragment and f'id="{parsed.fragment}"' not in html_file.read_text(encoding="utf-8"):
            missing.append(f"{link}: no anchor")
    assert missing == []


# One tooltip component: the simple data-tooltip and the rich tip.

VISIBLE = re.compile(r"\bvisible\b")


def test_a_data_tooltip_still_shows_its_text_on_hover_after_its_delay(page):
    simple = page.locator('.tooltip[role="tooltip"]')
    page.locator("#systemClock").hover()
    page.wait_for_timeout(150)
    assert simple.count() == 0 or "visible" not in (simple.get_attribute("class") or "")
    expect(simple).to_have_class(VISIBLE)
    expect(simple).to_have_text("Server time")
    page.mouse.move(5, 600)
    expect(simple).not_to_have_class(VISIBLE)


def test_a_rich_tip_and_a_simple_tooltip_are_never_open_at_once(page):
    open_settings(page, "notifications")
    simple = page.locator('.tooltip[role="tooltip"]')
    test_button = page.locator('[data-action="appriseTestNew"]')
    test_button.hover()
    expect(simple).to_have_class(VISIBLE)

    rich_button = tip_button(page, "APPRISE_EVENTS")
    rich_button.click()
    expect(tip_of(page, rich_button)).to_be_visible()
    expect(simple).not_to_have_class(VISIBLE)

    # While a rich tip is open, no simple tooltip shows.
    test_button.hover()
    page.wait_for_timeout(700)
    expect(simple).not_to_have_class(VISIBLE)

    page.keyboard.press("Escape")
    expect(tip_of(page, rich_button)).to_be_hidden()
    page.mouse.move(5, 600)
    test_button.hover()
    expect(simple).to_have_class(VISIBLE)
    assert page.locator('.tooltip-rich[role="tooltip"]').count() == 0
