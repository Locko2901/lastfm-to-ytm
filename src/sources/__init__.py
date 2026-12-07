"""Listen sources: where the history comes from and where the scrobbler sends to.

``build_source`` picks the client for ``SCROBBLE_SOURCE``: ListenBrainz (the
default), or the Audioscrobbler client with the Libre.fm preset
(experimental) or the Last.fm preset (unsupported: reading needs an API key
with Pro). Tags and similar tracks come from ``build_metadata`` for every
source.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import requests

from ..listens.scrobble import Scrobble
from .audioscrobbler import LASTFM, LIBREFM, PRESETS, AudioscrobblerClient
from .audioscrobbler import session_transport as audioscrobbler_transport
from .base import (
    CONNECT_TOKEN,
    CONNECT_WEB,
    EXPERIMENTAL,
    SUPPORTED,
    UNSUPPORTED,
    Capabilities,
    ListenSource,
    NowPlaying,
    SourceAuthError,
    SourceError,
    SourceUnavailable,
    SubmitEntry,
    SubmitOutcome,
    TokenPending,
    TooManyListens,
    iter_batches,
    recent_with_diversity,
)
from .listenbrainz import CAPABILITIES as LISTENBRAINZ
from .listenbrainz import ListenBrainzClient
from .listenbrainz import session_transport as listenbrainz_transport
from .names import DEFAULT_SOURCE, LISTENBRAINZ_API_URL, SOURCE_LASTFM, SOURCE_LIBREFM, SOURCE_LISTENBRAINZ, SOURCE_NAMES

if TYPE_CHECKING:
    from ..config import Settings
    from .metadata import Metadata

SOURCES: dict[str, Capabilities] = {
    LISTENBRAINZ.name: LISTENBRAINZ,
    LIBREFM.capabilities.name: LIBREFM.capabilities,
    LASTFM.capabilities.name: LASTFM.capabilities,
}


def source_label(name: str) -> str:
    """The display name of a source (its key when unknown)."""
    caps = SOURCES.get(name)
    return caps.label if caps else name


def build_listenbrainz(settings: Settings, session: requests.Session | None = None, token: str | None = None) -> ListenBrainzClient:
    """A ListenBrainz client for the configured user, token and address."""
    return ListenBrainzClient(
        settings.listenbrainz_user,
        settings.listenbrainz_token if token is None else token,
        api_url=settings.listenbrainz_api_url,
        max_retries=settings.source_max_retries,
        transport=listenbrainz_transport(session or requests.Session()),
    )


def build_audioscrobbler(settings: Settings, session: requests.Session | None = None) -> AudioscrobblerClient:
    """The Audioscrobbler client for the configured preset, key, secret and session."""
    preset = PRESETS.get(settings.scrobble_source, LIBREFM)
    sender = session if session is not None else requests
    return AudioscrobblerClient(
        preset,
        settings.audioscrobbler_user,
        settings.audioscrobbler_api_key,
        settings.audioscrobbler_api_secret,
        settings.audioscrobbler_session_key,
        max_retries=settings.source_max_retries,
        transport=audioscrobbler_transport(sender, preset.api_url),
    )


def build_source(settings: Settings, session: requests.Session | None = None) -> ListenSource:
    """The listen source ``SCROBBLE_SOURCE`` names (an IPv4-only ``session`` when the dashboard has one)."""
    if settings.scrobble_source == LISTENBRAINZ.name:
        return build_listenbrainz(settings, session)
    return build_audioscrobbler(settings, session)


def recent_listens(settings: Settings, target_unique: int, max_raw: int, session: requests.Session | None = None) -> list[Scrobble]:
    """Recent listens of the configured source until ``target_unique`` distinct tracks or ``max_raw`` listens."""
    return recent_with_diversity(
        build_source(settings, session),
        target_unique=target_unique,
        max_raw_limit=max_raw,
        max_consecutive_empty=settings.source_max_consecutive_empty,
    )


def build_metadata(settings: Settings, session: requests.Session | None = None) -> Metadata:
    """Tags and similar tracks from ListenBrainz and MusicBrainz (ListenBrainz's mapper when a token is set)."""
    from .metadata import MbidCache, Metadata, MusicBrainzSearch, requests_mb_transport

    lb = ListenBrainzClient(
        settings.listenbrainz_user,
        settings.listenbrainz_token,
        max_retries=settings.source_max_retries,
        transport=listenbrainz_transport(session or requests.Session()),
    )
    return Metadata(
        lb,
        MusicBrainzSearch(transport=requests_mb_transport(session)),
        MbidCache(settings.mbid_cache_file),
        min_share=max(0, settings.tag_min_count) / 100,
    )


__all__ = [
    "CONNECT_TOKEN",
    "CONNECT_WEB",
    "DEFAULT_SOURCE",
    "EXPERIMENTAL",
    "LASTFM",
    "LIBREFM",
    "LISTENBRAINZ",
    "LISTENBRAINZ_API_URL",
    "SOURCES",
    "SOURCE_LASTFM",
    "SOURCE_LIBREFM",
    "SOURCE_LISTENBRAINZ",
    "SOURCE_NAMES",
    "SUPPORTED",
    "UNSUPPORTED",
    "AudioscrobblerClient",
    "Capabilities",
    "ListenBrainzClient",
    "ListenSource",
    "NowPlaying",
    "SourceAuthError",
    "SourceError",
    "SourceUnavailable",
    "SubmitEntry",
    "SubmitOutcome",
    "TokenPending",
    "TooManyListens",
    "build_audioscrobbler",
    "build_listenbrainz",
    "build_metadata",
    "build_source",
    "iter_batches",
    "recent_listens",
    "recent_with_diversity",
    "source_label",
]
