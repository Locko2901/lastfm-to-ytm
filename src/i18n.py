"""Marking texts for the dashboard's catalog where they are defined; they go through ``_()`` where the dashboard shows them."""

from __future__ import annotations


def N_(message: str) -> str:
    """Mark a text for the catalog where a table defines it; it goes through ``_()`` where it is shown.

    Babel extracts ``N_("...")`` by default, from Python and (with our extractor) from JS.
    """
    return message


__all__ = ["N_"]
