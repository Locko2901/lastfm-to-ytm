"""The stylesheets: every CSS variable they use is defined, and no rule fights another stylesheet's."""

from __future__ import annotations

import re
from collections import defaultdict
from pathlib import Path

STATIC = Path(__file__).resolve().parent.parent / "web" / "static"
CSS = sorted((STATIC / "css").glob("*.css"))


def _css_text() -> str:
    return "\n".join(path.read_text(encoding="utf-8") for path in CSS)


def _selectors(selector_list: str) -> list[str]:
    """The selectors of a list, split at the commas outside brackets."""
    parts, depth, current = [], 0, ""
    for char in selector_list:
        depth += (char in "([") - (char in ")]")
        if char == "," and depth == 0:
            parts.append(current)
            current = ""
        else:
            current += char
    return [" ".join(part.split()) for part in [*parts, current]]


def _top_level_rules(text: str):
    """(selector list, declarations) of each rule outside at-rules such as @media."""
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.DOTALL)
    stack: list[str] = []
    buffer = ""
    for char in text:
        if char == "{":
            stack.append(buffer.strip())
            buffer = ""
        elif char == "}":
            if stack:
                selector = stack.pop()
                if not selector.startswith("@") and not stack:
                    yield selector, buffer
            buffer = ""
        elif char == ";" and not stack:
            buffer = ""  # a statement such as @import
        else:
            buffer += char


def test_every_css_variable_used_is_defined():
    css = _css_text()
    defined = set(re.findall(r"(--[\w-]+)\s*:", css))
    # Scripts set a few on elements (the tooltip's arrow, the sync console's height).
    for script in (STATIC / "js").rglob("*.js"):
        defined |= set(re.findall(r"setProperty\(\s*[\"'](--[\w-]+)", script.read_text(encoding="utf-8")))
    used = set(re.findall(r"var\(\s*(--[\w-]+)", css))
    assert sorted(used - defined) == []


def test_no_selector_sets_a_property_in_two_stylesheets():
    """One component's look lives in one stylesheet: a second one setting the same property for the
    same selector overrides it by load order (phone and touch layouts in @media are not counted)."""
    where: dict[tuple[str, str], set[str]] = defaultdict(set)
    for path in CSS:
        for selector_list, body in _top_level_rules(path.read_text(encoding="utf-8")):
            properties = {d.split(":", 1)[0].strip() for d in body.split(";") if ":" in d}
            for selector in _selectors(selector_list):
                for prop in properties:
                    where[(selector, prop)].add(path.name)
    clashes = sorted(f"{sel} {{ {prop} }} in {', '.join(sorted(files))}" for (sel, prop), files in where.items() if len(files) > 1)
    assert clashes == []
