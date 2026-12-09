"""The JS extractor finds every _() call, also one the formatter wrapped over several lines, and N_() marks."""

from __future__ import annotations

import io

from web.i18n.extractor import extract_js


def _found(source: str) -> list[tuple[int, str, str]]:
    found = extract_js(io.BytesIO(source.encode("utf-8")), None, None, {"encoding": "utf-8"})
    return [(lineno, funcname, message) for lineno, funcname, message, _comments in found]


def _extract(source: str) -> list[tuple[int, str]]:
    return [(lineno, message) for lineno, _funcname, message in _found(source)]


def test_a_call_on_one_line_is_found_with_its_line():
    source = "const a = 1\nshow(_(\"Saved\"))\nshow(_('Single quotes'))\n"
    assert _extract(source) == [(2, "Saved"), (3, "Single quotes")]


def test_a_call_wrapped_onto_the_next_line_is_found_at_the_line_of_its_call():
    source = 'const a = 1\nel.textContent = _(\n  "This template does not produce valid .%(ext)s.",\n  { ext },\n)\nshow(_("After"))\n'
    assert _extract(source) == [(2, "This template does not produce valid .%(ext)s."), (6, "After")]


def test_escaped_quotes_and_newlines_are_unescaped():
    source = 'show(_("Click \\"Run\\"\\nnow"))\n'
    assert _extract(source) == [(1, 'Click "Run"\nnow')]


def test_a_name_ending_in_an_underscore_or_a_call_without_a_literal_is_not_a_message():
    source = 'my_("not this")\nshow(_(label))\nshow(_(""))\n'
    assert _extract(source) == []


def test_a_text_marked_where_a_table_defines_it_is_found():
    source = 'const LABELS = {\n  main: N_("Main"),\n  custom: N_(\n    "Custom",\n  ),\n}\nshow(_(LABELS.main))\nxN_("not this")\n'
    assert _found(source) == [(2, "N_", "Main"), (3, "N_", "Custom")]
