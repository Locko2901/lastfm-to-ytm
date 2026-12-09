"""The stylesheets: every CSS variable they use is defined."""

from __future__ import annotations

import re
from pathlib import Path

STATIC = Path(__file__).resolve().parent.parent / "web" / "static"
CSS = sorted((STATIC / "css").glob("*.css"))


def _css_text() -> str:
    return "\n".join(path.read_text(encoding="utf-8") for path in CSS)


def test_every_css_variable_used_is_defined():
    css = _css_text()
    defined = set(re.findall(r"(--[\w-]+)\s*:", css))
    # Scripts set a few on elements (the tooltip's arrow, the sync console's height).
    for script in (STATIC / "js").rglob("*.js"):
        defined |= set(re.findall(r"setProperty\(\s*[\"'](--[\w-]+)", script.read_text(encoding="utf-8")))
    used = set(re.findall(r"var\(\s*(--[\w-]+)", css))
    assert sorted(used - defined) == []
