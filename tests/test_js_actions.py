"""The page's actions are registered once: delegation.js's table, which imports its handlers; window has only what tests call."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JS = ROOT / "web/static/js"
DELEGATION = (JS / "modules/delegation.js").read_text(encoding="utf-8")
APP = (JS / "app.js").read_text(encoding="utf-8")


def _table() -> set[str]:
    body = DELEGATION[DELEGATION.index("const actionHandlers = {") : DELEGATION.index("\n}\n", DELEGATION.index("const actionHandlers = {"))]
    return set(re.findall(r"^  (\w+):", body, re.MULTILINE))


def test_every_action_the_page_names_has_a_handler():
    sources = [*ROOT.glob("web/templates/**/*.html"), *(p for p in JS.rglob("*.js") if "dist" not in p.parts)]
    named = {name for path in sources for name in re.findall(r'data-action=\\?"(\w+)\\?"', path.read_text(encoding="utf-8"))}
    assert named
    assert named - _table() == set()


def test_the_actions_call_their_handlers_not_window():
    assert not re.search(r"window\.(?!location)\w+\(", DELEGATION)


def test_window_has_only_what_the_tests_and_the_screenshots_call():
    exposed = re.search(r"Object\.assign\(window, \{([^}]*)\}\)", APP)
    assert exposed, "app.js puts nothing on window"
    names = {n.strip() for n in exposed.group(1).split(",") if n.strip()}
    assert not re.search(r"^window\.\w+ =", APP, re.MULTILINE)
    tests = "\n".join(path.read_text(encoding="utf-8") for path in (ROOT / "tests").rglob("*.py"))
    # Each name on window is one the tests use (some build the call, window.{action}()) ...
    assert {name for name in names if not re.search(rf"\b{name}\b", tests)} == set()
    # ... and each one they call by name is there.
    assert set(re.findall(r"window\.(\w+)\(", tests)) - {"location"} <= names
