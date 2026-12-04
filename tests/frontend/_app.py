"""Waiting for the dashboard's scripts, for the frontend tests.

The active tab is in the server-rendered HTML, but app.js is a module that runs after it, so a test
that calls ``window.showSettingsModal()`` as soon as the tab shows can find it missing on a busy
machine. Tests wait for app.js itself.
"""

from __future__ import annotations

# True once app.js has run: it puts the page's actions on ``window``.
APP_READY = "() => typeof window.showSettingsModal === 'function'"


def wait_for_app(page) -> None:
    """Wait until the dashboard's app.js has run."""
    page.wait_for_function(APP_READY)
