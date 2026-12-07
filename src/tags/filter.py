from __future__ import annotations

import logging
from collections.abc import Sequence
from typing import TYPE_CHECKING, Any

from ..cache import track_id, track_id_key

if TYPE_CHECKING:
    from ..config import CustomPlaylistConfig
    from ..listens import Scrobble
    from ..recency import WeightedTrack

log = logging.getLogger(__name__)


def blacklisted(artist: str, track: str, config: CustomPlaylistConfig) -> bool:
    """Whether a custom playlist's blacklist leaves out a track, by its artist or the track itself (logged at debug level)."""
    if artist.lower() in config.blacklist_artists:
        log.debug("Per-playlist artist blacklisted: %s - %s", artist, track)
        return True
    if track_id_key(artist, track) in config.blacklist:
        log.debug("Per-playlist blacklisted: %s - %s", artist, track)
        return True
    return False


def filter_tracks_by_tags(
    tracks: Sequence[Scrobble | WeightedTrack],
    tag_map: dict[tuple[str, str], list[dict[str, Any]]],
    wanted_tags: set[str],
    match: str = "any",
    config: CustomPlaylistConfig | None = None,
) -> list[Scrobble | WeightedTrack]:
    """Filter tracks by tag criteria, leaving out what ``config``'s blacklists name.

    ``tag_map`` holds each track's tags as the cache stores them, with its tag
    overrides applied. ``TAG_MIN_COUNT`` was applied when the tags were looked
    up (a share of the top tag's votes), so every tag here counts.
    """
    result: list[Scrobble | WeightedTrack] = []

    for t in tracks:
        if config is not None and blacklisted(t.artist, t.track, config):
            continue

        tags = tag_map.get(track_id(t.artist, t.track))
        if not tags:
            continue

        track_tag_names = {tag["name"].lower() for tag in tags if tag.get("name")}

        if match == "all":
            if wanted_tags <= track_tag_names:
                result.append(t)
        elif wanted_tags & track_tag_names:
            result.append(t)

    return result


def filter_tracks_by_artists(
    tracks: Sequence[Scrobble | WeightedTrack],
    wanted_artists: set[str],
    config: CustomPlaylistConfig | None = None,
) -> list[Scrobble | WeightedTrack]:
    """Filter tracks to those by one of the wanted artists (case-insensitive), leaving out what ``config``'s blacklists name."""
    result: list[Scrobble | WeightedTrack] = []

    for t in tracks:
        if t.artist.lower() not in wanted_artists:
            continue

        if config is not None and blacklisted(t.artist, t.track, config):
            continue

        result.append(t)

    return result
