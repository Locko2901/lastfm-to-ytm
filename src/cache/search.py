from __future__ import annotations

import builtins
import logging
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

from . import JSONCache, JSONOverrides, older_than

log = logging.getLogger(__name__)

# Sentinel value to distinguish "not found" from "not in cache"
NOT_FOUND = "__NOT_FOUND__"


class SearchCache(JSONCache[Any]):
    """Persistent cache for artist/title -> video ID mappings."""

    def __init__(self, cache_file: str, ttl_days: int = 30, notfound_ttl_days: int = 7):
        super().__init__(cache_file)
        self.ttl_days = ttl_days
        self.notfound_ttl_days = notfound_ttl_days
        self._load()
        self._clean_expired()

    def _expired(self, entry: Mapping[str, Any]) -> bool:
        """Whether an entry is past its TTL: ``ttl_days`` for a found video, ``notfound_ttl_days`` for a miss.

        A TTL below 0 (or 0 for found videos) keeps entries for good; misses
        with a TTL of 0 are not kept at all.
        """
        if not entry.get("video_id") and self.notfound_ttl_days == 0:
            return True
        return older_than(entry.get("timestamp"), self.ttl_days if entry.get("video_id") else self.notfound_ttl_days)

    def _clean_expired(self) -> None:
        dropped = self._drop_where(self._expired)
        if dropped:
            log.info("Cleaned %d expired/invalid cache entries", dropped)

    def get(self, artist: str, title: str) -> str | None:
        """Get cached video ID, or NOT_FOUND sentinel if previously not found."""
        key = self._make_key(artist, title)
        entry = self._cache.get(key)

        if not entry or self._expired(entry):
            self._metrics.record_miss()
            return None

        video_id = entry.get("video_id")
        if video_id:
            self._metrics.record_hit()
            return str(video_id)
        if self.notfound_ttl_days > 0:
            self._metrics.record_hit()
            return NOT_FOUND
        self._metrics.record_miss()
        return None

    def get_entry(self, artist: str, title: str) -> dict[str, Any] | None:
        """Get full cache entry including yt_title."""
        key = self._make_key(artist, title)
        entry = self._cache.get(key)
        if not entry:
            return None
        return entry  # type: ignore[no-any-return]

    def set(self, artist: str, title: str, video_id: str | None, yt_title: str | None = None) -> None:
        """Cache video ID and optional YouTube title."""
        if video_id is None and self.notfound_ttl_days == 0:
            return

        key = self._make_key(artist, title)
        entry = {
            "artist": artist,
            "title": title,
            "video_id": video_id,
            "timestamp": datetime.now(UTC).isoformat(),
        }
        if yt_title:
            entry["yt_title"] = yt_title
        self._cache[key] = entry
        self._save()

    def values(self) -> list[dict[str, Any]]:
        """Return all cache entry values."""
        return list(self._cache.values())

    def clear_notfound(self) -> int:
        """Delete all entries with no video_id. Returns count deleted."""
        return self._drop_where(lambda e: not e.get("video_id"))

    def stats(self) -> dict[str, int]:
        """Get cache statistics."""
        total = len(self._cache)
        found = sum(1 for entry in self._cache.values() if entry.get("video_id"))
        notfound = total - found
        return {"total": total, "found": found, "notfound": notfound}


class SearchOverrides(JSONOverrides):
    """Manual overrides and blacklist for search results."""

    _SECTIONS = ("_overrides", "_blacklist", "_blacklist_artists")

    def _make_artist_key(self, artist: str) -> str:
        return artist.lower()

    def get(self, artist: str, title: str) -> str | None:
        """Get override video ID."""
        entry = self._section("_overrides").get(self._make_key(artist, title))

        if not entry:
            return None

        video_id = entry.get("video_id")
        if video_id:
            log.debug("Search override hit: %s - %s -> %s", artist, title, video_id)
            self._metrics.record_hit()
            return str(video_id)

        return None

    def is_blacklisted(self, artist: str, title: str) -> bool:
        """Check if track is blacklisted."""
        return self._make_key(artist, title) in self._section("_blacklist")

    def get_blacklist_reason(self, artist: str, title: str) -> str | None:
        """Get blacklist reason, or None if not blacklisted."""
        entry = self._section("_blacklist").get(self._make_key(artist, title))
        if entry:
            return str(entry.get("reason", "no reason given"))
        return None

    def is_artist_blacklisted(self, artist: str) -> bool:
        """Check if an entire artist is blacklisted."""
        return self._make_artist_key(artist) in self._section("_blacklist_artists")

    def get_artist_blacklist_reason(self, artist: str) -> str | None:
        """Get artist blacklist reason, or None if not blacklisted."""
        entry = self._section("_blacklist_artists").get(self._make_artist_key(artist))
        if entry:
            return str(entry.get("reason", "no reason given"))
        return None

    def set(self, artist: str, title: str, video_id: str, reason: str = "") -> None:
        """Add a manual override for artist/title."""
        entry = {
            "artist": artist,
            "title": title,
            "video_id": video_id,
            "reason": reason,
            "timestamp": datetime.now(UTC).isoformat(),
        }
        log.info("Added search override: %s - %s -> %s", artist, title, video_id)
        self._put("_overrides", self._make_key(artist, title), entry)

    def blacklist(self, artist: str, title: str, reason: str = "") -> None:
        """Add a track to the blacklist."""
        entry = {
            "artist": artist,
            "title": title,
            "reason": reason,
            "timestamp": datetime.now(UTC).isoformat(),
        }
        log.info("Added to blacklist: %s - %s (reason: %s)", artist, title, reason or "none")
        self._put("_blacklist", self._make_key(artist, title), entry)

    def remove_blacklist(self, artist: str, title: str) -> bool:
        """Remove a track from the blacklist. Returns True if removed."""
        if not self._pop("_blacklist", self._make_key(artist, title)):
            return False
        log.info("Removed from blacklist: %s - %s", artist, title)
        return True

    def blacklist_artist(self, artist: str, reason: str = "") -> None:
        """Add an entire artist to the blacklist."""
        entry = {
            "artist": artist,
            "reason": reason,
            "timestamp": datetime.now(UTC).isoformat(),
        }
        log.info("Added artist to blacklist: %s (reason: %s)", artist, reason or "none")
        self._put("_blacklist_artists", self._make_artist_key(artist), entry)

    def remove_artist_blacklist(self, artist: str) -> bool:
        """Remove an artist from the blacklist. Returns True if removed."""
        if not self._pop("_blacklist_artists", self._make_artist_key(artist)):
            return False
        log.info("Removed artist from blacklist: %s", artist)
        return True

    def remove(self, artist: str, title: str) -> bool:
        """Remove a manual override. Returns True if removed."""
        if not self._pop("_overrides", self._make_key(artist, title)):
            return False
        log.info("Removed search override: %s - %s", artist, title)
        return True

    def override_keys(self) -> builtins.set[str]:
        """Return the set of override keys (lowercase 'artist|title')."""
        return set(self._section("_overrides").keys())

    def blacklist_keys(self) -> builtins.set[str]:
        """Return the set of blacklist keys (lowercase 'artist|title')."""
        return set(self._section("_blacklist").keys())

    def artist_blacklist_keys(self) -> builtins.set[str]:
        """Return the set of artist blacklist keys (lowercase artist)."""
        return set(self._section("_blacklist_artists").keys())

    def override_items(self) -> list[tuple[str, dict[str, Any]]]:
        """Return all override entries as (key, data) pairs."""
        return list(self._section("_overrides").items())

    def blacklist_items(self) -> list[tuple[str, dict[str, Any]]]:
        """Return all blacklist entries as (key, data) pairs."""
        return list(self._section("_blacklist").items())

    def artist_blacklist_items(self) -> list[tuple[str, dict[str, Any]]]:
        """Return all artist blacklist entries as (key, data) pairs."""
        return list(self._section("_blacklist_artists").items())

    def stats(self) -> dict[str, int]:
        """Get override statistics."""
        return {
            "total_overrides": len(self._section("_overrides")),
            "total_blacklisted": len(self._section("_blacklist")),
            "total_blacklisted_artists": len(self._section("_blacklist_artists")),
        }
