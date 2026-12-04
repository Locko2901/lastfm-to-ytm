from __future__ import annotations

import logging
import time
from collections.abc import Callable, Sequence
from typing import TYPE_CHECKING, Any

from ..cache import track_id
from ..sources.metadata import LOOKUP_VERSION, PROVIDER, current_entry

if TYPE_CHECKING:
    from ..cache.tags import TagCache, TagOverrides
    from ..listens import Scrobble
    from ..recency import WeightedTrack
    from ..sources.metadata import Metadata

log = logging.getLogger(__name__)

BATCH_SIZE = 100
# A progress line at least this often, so a slow lookup (MusicBrainz at one request a second, and its
# waits when busy) reads as moving in the sync console.
PROGRESS_EVERY_TRACKS = 25
PROGRESS_EVERY_SECONDS = 10.0


class _Progress:
    """Logs "Tag progress" every ``PROGRESS_EVERY_TRACKS`` tracks or ``PROGRESS_EVERY_SECONDS``, whichever comes first."""

    def __init__(self, total: int, clock: Callable[[], float]):
        self.total = total
        self.clock = clock
        self.logged = 0
        self.logged_at = clock()

    def update(self, done: int, *, force: bool = False) -> None:
        due = done - self.logged >= PROGRESS_EVERY_TRACKS or self.clock() - self.logged_at >= PROGRESS_EVERY_SECONDS
        if done > self.logged and (force or due):
            log.info("Tag progress: %d/%d new tracks looked up", done, self.total)
            self.logged, self.logged_at = done, self.clock()

    def finish(self, done: int, left: int) -> None:
        """The last line; with tracks left, it ends with how many (the count never reaches the total then)."""
        if left:
            log.info("Tag progress: %d/%d new tracks looked up, %d left for the next run", done, self.total, left)
        else:
            self.update(done, force=True)


def resolve_tags_for_tracks(
    tracks: Sequence[Scrobble | WeightedTrack],
    tag_cache: TagCache,
    metadata: Metadata,
    tag_overrides: TagOverrides | None = None,
    batch_size: int = BATCH_SIZE,
    clock: Callable[[], float] = time.monotonic,
) -> dict[tuple[str, str], list[dict[str, Any]]]:
    """Resolve tags for a list of tracks: the cache first, then ListenBrainz and MusicBrainz in batches.

    Cached tags from another provider (the tags of 2.x) or an older
    ``LOOKUP_VERSION`` count as missing, so every track gets tags of one
    vocabulary and rule. A track whose recording was not found is cached with
    ``found`` false and its artist's tags (the Track Tags tab says "not found"
    when it has none), and looked up again after ``MISSING_TTL_DAYS``.

    A track the lookup left (its MusicBrainz search failed, or MusicBrainz
    shed the searches and they stopped for the run) is not cached, so the next
    run looks it up again; this run uses the MusicBrainz tags its cache entry
    already has (of an older version; 2.x's tags are never mixed in).
    """
    tag_map: dict[tuple[str, str], list[dict[str, Any]]] = {}
    todo: list[tuple[tuple[str, str], str, str]] = []
    queued: set[tuple[str, str]] = set()

    for t in tracks:
        key = track_id(t.artist, t.track)
        if key in tag_map or key in queued:
            continue
        if tag_overrides is not None:
            override_result = tag_overrides.get(t.artist, t.track)
            if override_result is not None and override_result[1] == "replace":
                tag_map[key] = override_result[0]
                continue
        cached = tag_cache.get(t.artist, t.track, current=current_entry)
        if cached is not None:
            tag_map[key] = tag_overrides.apply(t.artist, t.track, cached) if tag_overrides is not None else cached
            continue
        queued.add(key)
        todo.append((key, t.artist, t.track))

    fetched = left = 0
    progress = _Progress(len(todo), clock)
    for start in range(0, len(todo), max(1, batch_size)):
        batch = todo[start : start + max(1, batch_size)]
        looked_up = 0

        def step(base: int = fetched) -> None:
            nonlocal looked_up
            looked_up += 1
            progress.update(base + looked_up)

        found = metadata.tags([(artist, title) for _key, artist, title in batch], progress=step)
        for key, artist, title in batch:
            result = found.get((artist, title))
            if result is None:
                left += 1
                entry = tag_cache.get_entry(artist, title) or {}
                tags = list(entry.get("tags") or []) if entry.get("provider") == PROVIDER else []
            else:
                fetched += 1
                tag_cache.set(artist, title, result.tags, provider=PROVIDER, found=result.found, version=LOOKUP_VERSION, save=False)
                tags = result.tags
            tag_map[key] = tag_overrides.apply(artist, title, tags) if tag_overrides is not None else tags
        tag_cache.flush()
        progress.update(fetched)
    if todo:
        progress.finish(fetched, left)

    log.info("Resolved tags for %d unique tracks (%d looked up, %d left, %d cached)", len(tag_map), fetched, left, len(tag_map) - len(todo))
    return tag_map
