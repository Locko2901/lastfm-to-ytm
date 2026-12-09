"""Texts a table defines and _() translates where they are shown are marked for the catalog (N_) and translated."""

from __future__ import annotations

import io
import re
from pathlib import Path

from babel.messages.pofile import read_po

from src.scrobbler.errors import POLL_ERRORS
from web.i18n.extractor import extract_js
from web.services.export import CUSTOM_EXPORT_FIELDS

ROOT = Path(__file__).resolve().parents[1]
MODULES = ROOT / "web" / "static" / "js" / "modules"
GERMAN = ROOT / "web" / "translations" / "de" / "LC_MESSAGES" / "messages.po"


def _german() -> dict[str, str]:
    with GERMAN.open("rb") as f:
        return {message.id: message.string for message in read_po(f) if message.id and not message.fuzzy}


def _marked(name: str) -> list[str]:
    source = (MODULES / name).read_bytes()
    return [message for _lineno, funcname, message, _comments in extract_js(io.BytesIO(source), None, None, {}) if funcname == "N_"]


def test_the_theme_editor_marks_every_group_title_and_colour_label():
    source = (MODULES / "customTheme.js").read_text(encoding="utf-8")
    assert re.findall(r'\b(?:title|label): "[^"]*"', source) == []
    assert len(_marked("customTheme.js")) == len(re.findall(r"\b(?:title|label): N_\(", source))


def test_the_playlist_categories_are_marked():
    assert _marked("playlists.js") == ["Main", "Weekly", "Custom", "Unknown"]


def test_every_marked_text_has_a_german_translation():
    german = _german()
    texts = [*CUSTOM_EXPORT_FIELDS.values(), *_marked("customTheme.js"), *_marked("playlists.js"), *POLL_ERRORS.values()]
    assert [text for text in texts if not german.get(text)] == []


def test_the_german_poll_errors_keep_their_values():
    german = _german()
    placeholders = re.compile(r"%\(\w+\)s")
    for text in POLL_ERRORS.values():
        assert sorted(placeholders.findall(german[text])) == sorted(placeholders.findall(text)), text
