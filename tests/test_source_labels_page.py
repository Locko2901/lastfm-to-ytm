"""The page gets each listen source's label, and whether it needs the user's API secret, from the server (src.sources), not a copy in the JS."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

pytest.importorskip("flask")

from src.sources import SOURCE_NAMES, asks_for_api_secret, source_label

SCROBBLER_JS = Path(__file__).resolve().parents[1] / "web/static/js/modules/scrobbler.js"


def test_the_page_carries_every_sources_label_and_whether_it_needs_a_secret(client):
    page = client.get("/").get_data(as_text=True)
    match = re.search(r"window\.__sources__ = (\{[^\n]*\});", page)
    assert match, "the page does not give the sources"
    sources = json.loads(match.group(1))
    assert sources == {name: {"label": source_label(name), "needs_secret": asks_for_api_secret(name)} for name in SOURCE_NAMES}
    assert sources["librefm"] == {"label": "Libre.fm", "needs_secret": False}
    assert sources["lastfm"] == {"label": "Last.fm", "needs_secret": True}


def test_the_js_keeps_no_label_and_no_secret_rule_of_its_own():
    script = SCROBBLER_JS.read_text(encoding="utf-8")
    assert '"lastfm"' not in script
    for name in SOURCE_NAMES:
        assert f'"{source_label(name)}"' not in script
