"""Waiting for the dashboard's scripts, and its texts in another language, for the frontend tests.

The active tab is in the server-rendered HTML, but app.js is a module that runs after it, so a test
that calls ``window.showSettingsModal()`` as soon as the tab shows can find it missing on a busy
machine. Tests wait for app.js itself.

The compiled catalogs (``messages.mo``) are not in the repository and CI does not build them, so the
demo server shows its pages in English there. A test of the German texts reads them from the German
``.po`` (``german()``), which also proves the catalog holds them, and gives them to the page's scripts.
"""

from __future__ import annotations

import json
from pathlib import Path

from babel.messages.pofile import read_po

GERMAN_PO = Path(__file__).resolve().parents[2] / "web" / "translations" / "de" / "LC_MESSAGES" / "messages.po"

# True once app.js has run: it puts the page's actions on ``window``.
APP_READY = "() => typeof window.showSettingsModal === 'function'"


def wait_for_app(page) -> None:
    """Wait until the dashboard's app.js has run."""
    page.wait_for_function(APP_READY)


# The page's catalog (window.__i18n__, set by base.html) with some texts added.
_TRANSLATIONS = """
let fromPage = {}
const extra = EXTRA
Object.defineProperty(window, "__i18n__", { get: () => ({ ...fromPage, ...extra }), set: v => { fromPage = v }, configurable: true })
"""


def german() -> dict[str, str]:
    """The German catalog's translations (text to German), read from its ``.po``; fuzzy and empty ones left out."""
    with GERMAN_PO.open("rb") as po:
        catalog = read_po(po)
    return {message.id: message.string for message in catalog if isinstance(message.id, str) and message.string and not message.fuzzy}


def with_translations(page, translations: dict[str, str]) -> None:
    """Reload the dashboard with these texts in its catalog, as if its language translated them so."""
    page.context.add_init_script(_TRANSLATIONS.replace("EXTRA", json.dumps(translations)))
    page.reload()
    page.wait_for_selector(".tabs .tab.active", state="visible")
    wait_for_app(page)
