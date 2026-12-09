"""Internationalization helpers - Babel extractors and translation utilities."""

from web.i18n.extractor import extract_js


def N_(message: str) -> str:
    """Mark a text for the catalog where a table defines it; it goes through ``_()`` where it is shown.

    Babel extracts ``N_("...")`` by default, from Python and (with our extractor) from JS.
    """
    return message


__all__ = ["N_", "extract_js"]
