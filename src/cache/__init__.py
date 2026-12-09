"""Cache layer (search, playlist, tags)."""

from __future__ import annotations

import fcntl
import json
import logging
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import IO, Any, Generic, TypeVar

log = logging.getLogger(__name__)

T = TypeVar("T")


def key_of(*parts: str) -> str:
    """The lowercased ``parts`` joined with "|": how the caches write a key as text (``track_id_key`` for a track)."""
    return "|".join(part.lower() for part in parts)


def track_id(artist: str, title: str) -> tuple[str, str]:
    """The lowercased ``(artist, title)`` pair that stands for a track in sets, maps and caches.

    Not ``track_key`` (``src.scrobbler.matching``), which normalises much
    more to tell whether two plays are the same track.
    """
    return artist.lower(), title.lower()


def track_id_key(artist: str, title: str) -> str:
    """``track_id`` as the "artist|title" text the caches and config files store as keys (never change it: it is on disk)."""
    return key_of(artist, title)


def split_track_id_key(key: str) -> tuple[str, str] | None:
    """A "artist|title" key split back into ``(artist, title)`` at its first bar, or None when it has none."""
    artist, bar, title = key.partition("|")
    return (artist, title) if bar else None


def older_than(stamp: object, days: float) -> bool:
    """Whether the ISO time ``stamp`` is more than ``days`` old: the one TTL rule of the caches.

    A missing or unparseable stamp counts as expired, and a stamp without a
    time zone is read as UTC. ``days`` of 0 or less sets no age limit (only a
    missing or unparseable stamp is expired then).
    """
    if not isinstance(stamp, str):
        return True
    try:
        at = datetime.fromisoformat(stamp)
    except ValueError:
        return True
    if days <= 0:
        return False
    if at.tzinfo is None:
        at = at.replace(tzinfo=UTC)
    return at < datetime.now(UTC) - timedelta(days=days)


class CacheMetrics:
    """Track cache performance metrics."""

    def __init__(self) -> None:
        self.hits = 0
        self.misses = 0
        self.writes = 0

    def record_hit(self) -> None:
        """Record a cache hit."""
        self.hits += 1

    def record_miss(self) -> None:
        """Record a cache miss."""
        self.misses += 1

    def record_write(self) -> None:
        """Record a cache write."""
        self.writes += 1

    def get_stats(self) -> dict[str, Any]:
        """Get cache statistics."""
        total_reads = self.hits + self.misses
        hit_rate = (self.hits / total_reads * 100) if total_reads > 0 else 0.0

        return {
            "hits": self.hits,
            "misses": self.misses,
            "writes": self.writes,
            "total_reads": total_reads,
            "hit_rate_percent": hit_rate,
        }

    def log_stats(self, cache_name: str) -> None:
        """Log cache statistics."""
        stats = self.get_stats()
        if stats["total_reads"] > 0:
            log.info(
                "%s cache stats - Hits: %d, Misses: %d, Hit rate: %.1f%%, Writes: %d",
                cache_name,
                stats["hits"],
                stats["misses"],
                stats["hit_rate_percent"],
                stats["writes"],
            )

    def reset(self) -> None:
        """Reset counters."""
        self.hits = 0
        self.misses = 0
        self.writes = 0


class JSONCache(Generic[T]):
    """Base class for JSON-based persistent caches with atomic writes and file locking."""

    def __init__(self, cache_file: str, enable_locking: bool = True):
        self.cache_file = Path(cache_file)
        self.enable_locking = enable_locking
        self._cache: dict[str, Any] = {}
        self._metrics = CacheMetrics()

    @contextmanager
    def _file_lock(self, mode: str = "r") -> Iterator[IO[Any] | None]:
        if not self.enable_locking:
            if (mode == "r" and self.cache_file.exists()) or mode == "w":
                with self.cache_file.open(mode) as f:
                    yield f
            else:
                yield None
            return

        self.cache_file.parent.mkdir(parents=True, exist_ok=True)

        if not self.cache_file.exists() and mode == "r":
            yield None
            return

        lock_mode = fcntl.LOCK_SH if mode == "r" else fcntl.LOCK_EX

        try:
            with self.cache_file.open(mode if mode == "w" else "r+") as f:
                fcntl.flock(f.fileno(), lock_mode)
                try:
                    yield f
                finally:
                    fcntl.flock(f.fileno(), fcntl.LOCK_UN)
        except OSError as e:
            log.warning("Failed to acquire lock on %s: %s", self.cache_file.name, e)
            yield None

    def _load(self) -> None:
        """Load cache from disk."""
        with self._file_lock("r") as f:
            if f is None:
                log.debug(
                    "No existing cache found at %s, starting fresh",
                    self.cache_file.name,
                )
                self._cache = {}
                return

            try:
                self._cache = json.load(f)
                log.debug(
                    "Loaded cache from %s with %d entries",
                    self.cache_file.name,
                    len(self._cache),
                )
            except json.JSONDecodeError as e:
                log.warning("Corrupted cache file %s, resetting: %s", self.cache_file.name, e)
                self._cache = {}
            except (PermissionError, OSError) as e:
                log.error("Cannot read cache file %s: %s", self.cache_file.name, e)
                self._cache = {}

    def _save(self) -> None:
        try:
            self.cache_file.parent.mkdir(parents=True, exist_ok=True)
            temp_file = self.cache_file.with_suffix(".tmp")

            with temp_file.open("w") as f:
                if self.enable_locking:
                    fcntl.flock(f.fileno(), fcntl.LOCK_EX)
                try:
                    json.dump(self._cache, f, indent=2)
                finally:
                    if self.enable_locking:
                        fcntl.flock(f.fileno(), fcntl.LOCK_UN)

            temp_file.replace(self.cache_file)
            log.debug(
                "Saved cache to %s with %d entries",
                self.cache_file.name,
                len(self._cache),
            )
            self._metrics.record_write()
        except (PermissionError, OSError) as e:
            log.error("Cannot write cache file %s: %s", self.cache_file.name, e)
            raise
        except Exception as e:
            log.error("Unexpected error saving cache to %s: %s", self.cache_file.name, e)

    @staticmethod
    def _make_key(artist: str, title: str) -> str:
        """The key of a track's entry: ``track_id_key``."""
        return track_id_key(artist, title)

    def items(self) -> list[tuple[str, Any]]:
        """All entries as ``(key, entry)`` pairs."""
        return list(self._cache.items())

    def delete_keys(self, keys: Iterable[str]) -> int:
        """Delete entries by their raw key (saving when any went); returns how many went."""
        deleted = 0
        for key in keys:
            if key in self._cache:
                del self._cache[key]
                deleted += 1
        if deleted:
            self._save()
        return deleted

    def delete_by_track(self, artist: str, title: str) -> bool:
        """Delete a track's entry; True when there was one."""
        return self.delete_keys([self._make_key(artist, title)]) > 0

    def _drop_where(self, pred: Callable[[Any], bool]) -> int:
        """Delete every entry ``pred`` is true for (saving when any went); returns how many went."""
        return self.delete_keys([key for key, entry in self._cache.items() if pred(entry)])

    def clear(self) -> None:
        """Clear all cache entries."""
        log.info("Clearing cache %s", self.cache_file.name)
        self._cache = {}
        self._save()

    def size(self) -> int:
        """Return number of entries in cache."""
        return len(self._cache)

    def get_metrics(self) -> CacheMetrics:
        """Return cache metrics tracker."""
        return self._metrics

    def get_stats(self) -> dict[str, Any]:
        """Return cache performance statistics (hits, misses, hit rate, writes)."""
        return self._metrics.get_stats()

    def log_metrics(self, cache_name: str) -> None:
        """Log cache performance metrics."""
        self._metrics.log_stats(cache_name)


class JSONOverrides(JSONCache[Any]):
    """Base of the manual overrides files: entries in named sections (``_SECTIONS``), each keyed like the caches."""

    _SECTIONS: tuple[str, ...] = ("_overrides",)

    def __init__(self, overrides_file: str):
        super().__init__(overrides_file)
        self._load()
        for name in self._SECTIONS:
            self._cache.setdefault(name, {})

    def _section(self, name: str) -> dict[str, Any]:
        """The entries of a section (empty when it is missing)."""
        entries: dict[str, Any] = self._cache.get(name, {})
        return entries

    def _put(self, name: str, key: str, entry: dict[str, Any]) -> None:
        """Add or replace an entry of a section, and save."""
        self._cache.setdefault(name, {})[key] = entry
        self._save()

    def _pop(self, name: str, key: str) -> bool:
        """Remove an entry of a section and save; True when it was there."""
        entries = self._section(name)
        if key not in entries:
            return False
        del entries[key]
        self._save()
        return True
