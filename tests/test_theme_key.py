"""base.html's script reads the theme picked before the page shows, as customTheme.js does after: the same key and themes."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = (ROOT / "web/templates/base.html").read_text(encoding="utf-8")
THEME_JS = (ROOT / "web/static/js/modules/customTheme.js").read_text(encoding="utf-8")


def _js_const(name: str) -> str:
    match = re.search(rf'export const {name} = "([^"]+)"', THEME_JS)
    assert match, f"customTheme.js exports no {name}"
    return match.group(1)


def test_the_page_reads_the_theme_under_the_key_the_module_keeps_it_under():
    keys = re.findall(r'localStorage\.getItem\("([^"]+)"\)', BASE)
    assert keys == [_js_const("THEME_KEY")]


def test_the_page_and_the_module_know_the_same_themes_and_default():
    known = re.search(r'if \(theme !== "(\w+)" && theme !== "(\w+)"\) theme = "(\w+)"', BASE)
    assert known, "base.html no longer checks the theme it read"
    parents = re.search(r"const VALID_PARENTS = \[([^\]]*)\]", THEME_JS)
    assert parents
    assert sorted(known.groups()[:2]) == sorted(re.findall(r'"(\w+)"', parents.group(1)))
    assert known.group(3) == _js_const("DEFAULT_THEME")
