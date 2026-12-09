"""Page parts drawn in several places look and act as one: the tooltips, tag pills and stat cards (Playwright, demo server)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from babel.messages.pofile import read_po

expect = pytest.importorskip("playwright.sync_api").expect

# The demo's clock is frozen at 2026-05-28 (tests/screenshots/generate.py).
TREND = {
    "trend": [
        {"date": f"2026-05-{day:02d}", "total": 3, "success": 3, "error": 0}
        | {"avg_duration": 6.5, "avg_resolved": 14, "avg_missed": 3, "avg_cache_rate": 90}
        for day in range(22, 29)
    ]
}

LOOK = """el => {
  const s = getComputedStyle(el)
  return Object.fromEntries(['font-size', 'line-height', 'padding', 'box-shadow', 'border-radius', 'transition'].map(p => [p, s.getPropertyValue(p)]))
}"""


def test_the_trend_chart_tooltip_looks_like_the_other_tooltips(page):
    page.route("**/api/history/trend*", lambda route, _req: route.fulfill(status=200, content_type="application/json", body=json.dumps(TREND)))
    page.hover("#systemClock")
    simple = page.locator('.tooltip[role="tooltip"]')
    expect(simple).to_have_class("tooltip visible")
    expected = simple.evaluate(LOOK)

    page.evaluate("() => { window.switchTab('history') }")
    page.locator('[data-history-tab="trend"]').click()
    canvas = page.locator("#historyTrendChart canvas")
    expect(canvas).to_be_visible()
    box = canvas.bounding_box()
    page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    chart_tip = page.locator(".trend-canvas-wrap > div")
    expect(chart_tip).to_contain_class("visible")
    assert chart_tip.evaluate(LOOK) == expected


EIGHT_TAGS = ["indie", "dream pop", "shoegaze", "2020s", "ambient", "electronic", "female vocalist", "lo-fi"]

PILL_LOOK = """el => {
  const s = getComputedStyle(el)
  return Object.fromEntries(['font-size', 'padding', 'color', 'background-color', 'border', 'border-radius'].map(p => [p, s.getPropertyValue(p)]))
}"""


def _open_cache_dialog_tags(page) -> None:
    """The cache dialog's Tag Cache list, its first track given eight tags (the dialog reads the Tags tab's rows)."""
    page.evaluate("tags => { document.querySelector('#tagsTracks .tag-item').dataset.tags = tags.join(',') }", EIGHT_TAGS)
    page.evaluate("() => { window.showCacheAdminModal() }")
    page.wait_for_selector("#cacheAdminModal.active")
    page.locator('[data-cache-tab="tags"]').click()


def test_the_cache_dialog_draws_tag_pills_as_the_track_lists_do(page):
    list_pill = page.locator("#panel-tags .track-tags .tag-pill").first.evaluate(PILL_LOOK)
    _open_cache_dialog_tags(page)
    row = page.locator("#cacheAdminTagsList .cache-admin-row").first
    shown = int(page.evaluate("() => document.body.dataset.pillsShown"))
    assert shown == 5
    expect(row.locator(".tag-pill:not(.tag-pill-overflow):visible")).to_have_count(shown)
    expect(row.locator(".tag-pill-overflow")).to_have_text(f"+{len(EIGHT_TAGS) - shown}")
    assert row.locator(".tag-pill").first.evaluate(PILL_LOOK) == list_pill


def test_the_cache_dialog_shows_all_tags_without_selecting_the_row(page):
    _open_cache_dialog_tags(page)
    row = page.locator("#cacheAdminTagsList .cache-admin-row").first
    row.locator(".tag-pill-overflow").click()
    expect(row.locator(".tag-pill:not(.tag-pill-overflow):visible")).to_have_count(len(EIGHT_TAGS))
    expect(row.locator("input[type=checkbox]")).not_to_be_checked()


STATS = {"resolved": 21, "overrides": 5, "blacklist": 4, "not_found": 7, "cached": 30, "tag_cached": 18, "tagged": 17}
GERMAN = Path(__file__).resolve().parents[2] / "web" / "translations" / "de" / "LC_MESSAGES" / "messages.po"
# The header's labels as the German catalog has them (the server renders them so in German).
IN_GERMAN = """labels => {
  for (const el of document.querySelector('.stats-bar').querySelectorAll('.stat-label')) el.textContent = labels[el.textContent.trim()]
}"""


@pytest.mark.parametrize("language", ["en", "de"])
def test_every_header_stat_card_updates_live(page, language):
    if language == "de":
        with GERMAN.open("rb") as po:
            catalog = read_po(po)
        page.evaluate(IN_GERMAN, {message.id: message.string for message in catalog if isinstance(message.id, str) and message.string})
    stats = {**STATS, "last_sync": "2026-05-28T08:00:00Z", "custom_playlists": 3}
    page.route("**/api/stats", lambda route, _req: route.fulfill(status=200, content_type="application/json", body=json.dumps(stats)))
    page.evaluate("() => window.refreshStats()")
    values = page.locator(".stats-bar").first.locator(".stat-value")
    expect(values).to_have_text(["21", "5", "4", "7", "30", "17", "2h ago"])


def test_the_stat_cards_that_go_somewhere_show_it_on_hover(page):
    card = page.locator('.stats-bar .stat-card[data-action="switchTab"]').first
    assert card.evaluate("el => getComputedStyle(el).cursor") == "pointer"
    before = card.evaluate("el => getComputedStyle(el).borderColor")
    card.hover()
    expect(card).not_to_have_css("border-color", before)
