from __future__ import annotations

import logging
from collections.abc import Sequence
from typing import TYPE_CHECKING, Any

from ..sources.metadata import PROVIDER

if TYPE_CHECKING:
    from ..cache.tags import TagCache, TagOverrides
    from ..lastfm import Scrobble
    from ..recency import WeightedTrack
    from ..sources.metadata import Metadata

log = logging.getLogger(__name__)

BATCH_SIZE = 100


def resolve_tags_for_tracks(
    tracks: Sequence[Scrobble | WeightedTrack],
    tag_cache: TagCache,
    metadata: Metadata,
    tag_overrides: TagOverrides | None = None,
    batch_size: int = BATCH_SIZE,
) -> dict[tuple[str, str], list[dict[str, Any]]]:
    """Resolve tags for a list of tracks: the cache first, then ListenBrainz and MusicBrainz in batches.

    Cached tags from another provider (the Last.fm tags of 2.x) count as
    missing, so every track gets tags of one vocabulary. A track whose
    recording was not found is cached with no tags and ``found`` false, which
    the Track Tags tab shows as "not found".
    """
    tag_map: dict[tuple[str, str], list[dict[str, Any]]] = {}
    todo: list[tuple[tuple[str, str], str, str]] = []
    queued: set[tuple[str, str]] = set()

    for t in tracks:
        key = (t.artist.lower(), t.track.lower())
        if key in tag_map or key in queued:
            continue
        if tag_overrides is not None:
            override_result = tag_overrides.get(t.artist, t.track)
            if override_result is not None and override_result[1] == "replace":
                tag_map[key] = override_result[0]
                continue
        cached = tag_cache.get(t.artist, t.track, provider=PROVIDER)
        if cached is not None:
            tag_map[key] = tag_overrides.apply(t.artist, t.track, cached) if tag_overrides is not None else cached
            continue
        queued.add(key)
        todo.append((key, t.artist, t.track))

    fetched = 0
    for start in range(0, len(todo), max(1, batch_size)):
        batch = todo[start : start + max(1, batch_size)]
        found = metadata.tags([(artist, title) for _key, artist, title in batch])
        for key, artist, title in batch:
            tags = found.get((artist, title))
            tag_cache.set(artist, title, tags or [], provider=PROVIDER, found=tags is not None, save=False)
            resolved = tags or []
            tag_map[key] = tag_overrides.apply(artist, title, resolved) if tag_overrides is not None else resolved
        tag_cache.flush()
        fetched += len(batch)
        log.info("Tag progress: %d/%d new tracks looked up", fetched, len(todo))

    log.info("Resolved tags for %d unique tracks (%d looked up, %d cached)", len(tag_map), len(todo), len(tag_map) - len(todo))
    return tag_map
