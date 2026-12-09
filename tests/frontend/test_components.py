"""Page parts drawn in several places look and act as one: the tooltips (Playwright, demo server)."""

from __future__ import annotations

import json

import pytest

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
