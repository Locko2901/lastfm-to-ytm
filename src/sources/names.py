"""The listen sources' names and ListenBrainz's address: the one place settings, clients, web and scripts take them from.

It imports nothing of the app, so ``src.config`` can import it. Each
source's label is in its ``Capabilities`` (``source_label``).
"""

from __future__ import annotations

SOURCE_LISTENBRAINZ = "listenbrainz"
SOURCE_LIBREFM = "librefm"
SOURCE_LASTFM = "lastfm"
SOURCE_NAMES = (SOURCE_LISTENBRAINZ, SOURCE_LIBREFM, SOURCE_LASTFM)
DEFAULT_SOURCE = SOURCE_LISTENBRAINZ
LISTENBRAINZ_API_URL = "https://api.listenbrainz.org"


def source_name(raw: str | None) -> str | None:
    """The source a value names, whatever its case and surrounding spaces; None when it names none."""
    name = (raw or "").strip().lower()
    return name if name in SOURCE_NAMES else None


def listenbrainz_api_url(raw: str | None) -> str:
    """The ListenBrainz API address a ``LISTENBRAINZ_API_URL`` value names: without a trailing slash, ListenBrainz's own when empty."""
    return (raw or "").strip().rstrip("/") or LISTENBRAINZ_API_URL
