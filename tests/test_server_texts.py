"""Texts the server sends to the page (errors, warnings) go through _(), so they reach the catalog."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
# An error, or a warning the page shows, written as a bare literal (a docstring's "..." is not one).
UNTRANSLATED = re.compile(r"""(?:["']error["']:|warnings\.append\()\s*f?["'][A-Za-z]""")


@pytest.mark.parametrize("path", [*sorted((ROOT / "web" / "routes").glob("*.py")), ROOT / "web" / "services" / "data.py"], ids=lambda p: p.name)
def test_no_error_or_warning_reaches_the_page_as_a_bare_literal(path):
    text = path.read_text(encoding="utf-8")
    lines = [text.count("\n", 0, match.start()) + 1 for match in UNTRANSLATED.finditer(text)]
    assert lines == [], f"{path.name}: wrap these texts in _() (lines {lines})"


def _bracketed(text: str) -> str:
    return f"[{text}]"


@pytest.mark.usefixtures("web_paths")
def test_a_custom_playlist_error_is_translated(monkeypatch):
    from web.services import data

    monkeypatch.setattr(data, "_", _bracketed)
    assert data.delete_custom_playlist_data(-1) == {"error": "[Invalid playlist index]"}


def test_a_validation_error_is_translated(client, monkeypatch):
    from web.routes import api

    monkeypatch.setattr(api, "_", _bracketed)
    resp = client.post("/api/playlists/track", json={"playlists": "not a list"})
    assert resp.status_code == 400
    assert resp.get_json() == {"error": "[playlists must be a list]"}
