"""The page gets each listen source's label from the server, which keeps them (src.sources), instead of a copy in the JS."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

pytest.importorskip("flask")

from src.sources import SOURCE_NAMES, source_label

SCROBBLER_JS = Path(__file__).resolve().parents[1] / "web/static/js/modules/scrobbler.js"


def test_the_page_carries_every_sources_label(client):
    page = client.get("/").get_data(as_text=True)
    match = re.search(r"window\.__sourceLabels__ = (\{[^\n]*\});", page)
    assert match, "the page does not give the source labels"
    assert json.loads(match.group(1)) == {name: source_label(name) for name in SOURCE_NAMES}
    assert json.loads(match.group(1))["librefm"] == "Libre.fm"


def test_the_js_keeps_no_label_of_its_own():
    script = SCROBBLER_JS.read_text(encoding="utf-8")
    for name in SOURCE_NAMES:
        assert f'"{source_label(name)}"' not in script
