"""The dashboard's failure banner names the sync that failed."""

from __future__ import annotations

import pytest

from ._app import wait_for_app

expect = pytest.importorskip("playwright.sync_api").expect


@pytest.mark.parametrize(("sync_type", "label"), [("tags", "Custom playlist sync failed"), ("main", "Sync failed")])
def test_the_failure_banner_names_the_sync_that_failed(context, base_url, sync_type, label):
    """``/api/failure_log`` as it answers for a log ``cli`` kept (``tests/test_startup.py``)."""
    log = {
        "has_failure": True,
        "timestamp": "2026-12-08T10:00:00+00:00",
        "error": "RuntimeError: MusicBrainz is down",
        "traceback": "Traceback (most recent call last): ...",
        "hint": None,
        "sync_type": sync_type,
    }
    page = context.new_page()
    page.route("**/api/failure_log", lambda route: route.fulfill(json=log))
    page.goto(base_url)
    wait_for_app(page)
    expect(page.locator("#syncFailureBanner strong")).to_have_text(label)
    page.close()
