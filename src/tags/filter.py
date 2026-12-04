from __future__ import annotations

import logging
from collections.abc import Sequence
from typing import TYPE_CHECKING, Any

from ..cache import track_id, track_id_key

if TYPE_CHECKING:
    from ..listens import Scrobble
    from ..recency import WeightedTrack

log = logging.getLogger(__name__)


def filter_tracks_by_tags(
    tracks: Sequence[Scrobble | WeightedTrack],
    tag_map: dict[tuple[str, str], list[dict[str, Any]]],
    wanted_tags: set[str],
    match: str = "any",
    blacklist: frozenset[str] = frozenset(),
    blacklist_artists: frozenset[str] = frozenset(),
) -> list[Scrobble | WeightedTrack]:
    """Filter tracks by tag criteria.

    ``tag_map`` holds each track's tags as the cache stores them, with its tag
    overrides applied. ``TAG_MIN_COUNT`` was applied when the tags were looked
    up (a share of the top tag's votes), so every tag here counts.
    """
    result: list[Scrobble | WeightedTrack] = []

    for t in tracks:
        key = track_id(t.artist, t.track)

        if key[0] in blacklist_artists:
            log.debug("Per-playlist artist blacklisted: %s - %s", t.artist, t.track)
            continue

        blacklist_key = track_id_key(t.artist, t.track)
        if blacklist_key in blacklist:
            log.debug("Per-playlist blacklisted: %s - %s", t.artist, t.track)
            continue

        tags = tag_map.get(key)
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
    blacklist: frozenset[str] = frozenset(),
    blacklist_artists: frozenset[str] = frozenset(),
) -> list[Scrobble | WeightedTrack]:
    """Filter tracks to those by one of the wanted artists (case-insensitive)."""
    result: list[Scrobble | WeightedTrack] = []

    for t in tracks:
        artist_key = t.artist.lower()
        if artist_key not in wanted_artists:
            continue

        if artist_key in blacklist_artists:
            log.debug("Per-playlist artist blacklisted: %s - %s", t.artist, t.track)
            continue

        blacklist_key = f"{artist_key}|{t.track.lower()}"
        if blacklist_key in blacklist:
            log.debug("Per-playlist blacklisted: %s - %s", t.artist, t.track)
            continue

        result.append(t)

    return result
