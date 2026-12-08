"""Data loading and manipulation functions."""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from pathlib import Path
from typing import Any, TypeVar, cast

from flask import g, has_request_context

from src.cache import split_track_id_key, track_id, track_id_key
from src.cache.playlist import PlaylistCache
from src.cache.search import SearchCache, SearchOverrides
from src.cache.tags import TagCache, TagOverrides, usable_tags
from src.config import CACHE_DIR, CONFIG_DIR, DEFAULT_PLAYLIST_NAME, Settings, load_custom_playlists
from src.history import HistoryDB
from src.listens import LocalScrobbleDB
from src.playlist.weekly import _derive_weekly_prefix
from src.sources.metadata import MbidCache

from .env import BROWSER_JSON_FILE, ENV_FILE

logger = logging.getLogger(__name__)

_T = TypeVar("_T")

RUN_LOG_FILE = CACHE_DIR / ".last_run_log.json"
OVERRIDES_FILE = CONFIG_DIR / "search_overrides.json"
SEARCH_CACHE_FILE = CACHE_DIR / ".search_cache.json"
PLAYLIST_CACHE_FILE = CACHE_DIR / ".playlist_cache.json"
TAG_CACHE_FILE = CACHE_DIR / ".tag_cache.json"
MBID_CACHE_FILE = CACHE_DIR / ".mbid_cache.json"
TAG_OVERRIDES_FILE = CONFIG_DIR / "tag_overrides.json"
CUSTOM_PLAYLISTS_FILE = CONFIG_DIR / "custom_playlists.json"
EXPORT_FORMATS_FILE = CONFIG_DIR / "export_formats.json"
DRY_RUN_PREVIEW_FILE = CACHE_DIR / ".dry_run_preview.json"


def _parse_artist_title_from_key(key: str) -> tuple[str, str]:
    """Extract artist/title from key (a key without a bar is all artist)."""
    return split_track_id_key(key) or (key, "")


def load_settings(*, fresh: bool = False) -> Settings | None:
    """The settings from ``.env``, or None when it is missing or unparseable.

    Inside a request they are read once and cached on Flask ``g``; outside one
    (the scheduler), or with ``fresh`` right after ``.env`` changed, they are
    read again, and a fresh read replaces the request's cached ones.
    """
    if has_request_context() and not fresh:
        return _get_settings()
    try:
        settings = Settings.from_env()
    except Exception:
        settings = None
    if has_request_context():
        g._settings = settings
    return settings


def _get_settings() -> Settings | None:
    """Return Settings cached on the current request (Flask `g`).

    Returns None when the .env file is missing or unparseable.
    """
    if "_settings" not in g:
        try:
            g._settings = Settings.from_env()
        except Exception:
            g._settings = None
    return cast("Settings | None", g._settings)


def _from_settings(read: Callable[[Settings], _T], default: _T) -> _T:
    """``read`` of the request's settings, or ``default`` when there are none."""
    settings = _get_settings()
    return read(settings) if settings else default


def load_run_log() -> dict[str, Any]:
    """Load the last run log and enrich with data from cache/overrides.

    The run log only stores minimal data (artist, title, source).
    We pull video_id and yt_title from the search cache/overrides.
    """
    if not RUN_LOG_FILE.exists():
        return {"mappings": [], "limit": 100, "timestamp": None, "total": 0, "resolved": 0, "in_playlist": 0}
    try:
        with RUN_LOG_FILE.open() as f:
            data = json.load(f)

        settings = _get_settings()
        limit = settings.limit if settings else 100

        raw_mappings = data.get("mappings", [])
        cache = load_search_cache()
        overrides = load_overrides()
        enriched_mappings = []
        resolved = 0
        in_playlist = 0

        for m in raw_mappings:
            artist = m.get("artist", "")
            title = m.get("title", "")
            source = m.get("source", "")

            video_id = None
            yt_title = None
            pending_retry = False

            if source == "override":
                video_id = overrides.get(artist, title)
            elif source in ("cache", "search"):
                entry = cache.get_entry(artist, title)
                if entry:
                    video_id = entry.get("video_id")
                    yt_title = entry.get("yt_title")
                else:
                    pending_retry = True

            if video_id:
                resolved += 1
                in_playlist += 1
            elif pending_retry:
                in_playlist += 1

            enriched_mappings.append(
                {
                    "artist": artist,
                    "title": title,
                    "video_id": video_id,
                    "yt_title": yt_title,
                    "source": source,
                    "pending_retry": pending_retry,
                    "score": m.get("score"),
                    "plays": m.get("plays"),
                    "ts": m.get("ts"),
                }
            )

        return {
            "mappings": enriched_mappings,
            "limit": limit,
            "timestamp": data.get("timestamp"),
            "total": data.get("total", 0),
            "resolved": resolved,
            "in_playlist": in_playlist,
        }
    except Exception:
        return {"mappings": [], "limit": 100, "timestamp": None, "total": 0, "resolved": 0, "in_playlist": 0}


def load_dry_run_preview() -> dict[str, Any]:
    """Load the most recent dry-run sync preview, if any."""
    if not DRY_RUN_PREVIEW_FILE.exists():
        return {"available": False}
    try:
        with DRY_RUN_PREVIEW_FILE.open() as f:
            data: dict[str, Any] = json.load(f)
        data["available"] = True
        return data
    except Exception:
        return {"available": False}


def load_overrides() -> SearchOverrides:
    """Load search overrides."""
    if "_overrides" not in g:
        g._overrides = SearchOverrides(str(OVERRIDES_FILE))
    return cast("SearchOverrides", g._overrides)


def load_search_cache() -> SearchCache:
    """Load search cache."""
    if "_search_cache" not in g:
        settings = _get_settings()
        if settings:
            g._search_cache = SearchCache(
                settings.cache_search_file,
                ttl_days=settings.cache_search_ttl_days,
                notfound_ttl_days=settings.cache_notfound_ttl_days,
            )
        else:
            g._search_cache = SearchCache(str(SEARCH_CACHE_FILE))
    return cast("SearchCache", g._search_cache)


def get_cache_stats() -> dict[str, Any]:
    """Get cache statistics."""
    stats = load_search_cache().stats()
    return {"total": stats["total"], "found": stats["found"], "not_found": stats["notfound"]}


def get_not_found_tracks() -> list[dict[str, Any]]:
    """Get tracks with null video_id."""
    cache = load_search_cache()
    not_found = []
    for key, entry in cache.items():
        if not entry.get("video_id"):
            fb_artist, fb_title = _parse_artist_title_from_key(key)
            not_found.append(
                {
                    "key": key,
                    "artist": entry.get("artist", fb_artist),
                    "title": entry.get("title", fb_title),
                    "timestamp": entry.get("timestamp"),
                }
            )
    not_found.sort(key=lambda x: x.get("timestamp") or "", reverse=True)
    return not_found


def get_cached_tracks() -> list[dict[str, Any]]:
    """Get found tracks from the search cache."""
    cache = load_search_cache()
    overrides = load_overrides()
    override_keys = overrides.override_keys()
    blacklist_keys = overrides.blacklist_keys()
    cached = []
    for key, entry in cache.items():
        video_id = entry.get("video_id")
        if video_id:
            fb_artist, fb_title = _parse_artist_title_from_key(key)
            override_key = track_id_key(entry.get("artist", ""), entry.get("title", ""))
            cached.append(
                {
                    "key": key,
                    "artist": entry.get("artist", fb_artist),
                    "title": entry.get("title", fb_title),
                    "video_id": video_id,
                    "yt_title": entry.get("yt_title"),
                    "timestamp": entry.get("timestamp"),
                    "has_override": override_key in override_keys,
                    "is_blacklisted": override_key in blacklist_keys,
                }
            )
    cached.sort(key=lambda x: x.get("timestamp") or "", reverse=True)
    return cached


def _get_playlist_context() -> dict[str, Any]:
    """Resolve playlist cache file, name, and weekly settings from config.

    Returns dict[str, Any] with keys: cache_file, name, weekly_enabled, weekly_prefix.
    """
    settings = _get_settings()
    if settings:
        name = settings.playlist_name
        return {
            "cache_file": Path(settings.cache_playlist_file),
            "name": name,
            "weekly_enabled": settings.weekly_enabled,
            "weekly_prefix": getattr(settings, "weekly_playlist_prefix", None) or _derive_weekly_prefix(name),
        }
    name = DEFAULT_PLAYLIST_NAME
    return {
        "cache_file": PLAYLIST_CACHE_FILE,
        "name": name,
        "weekly_enabled": True,
        "weekly_prefix": _derive_weekly_prefix(name),
    }


def load_playlist_cache() -> PlaylistCache:
    """Load playlist cache (lazy, per-request)."""
    if "_playlist_cache" not in g:
        ctx = _get_playlist_context()
        g._playlist_cache = PlaylistCache(str(ctx["cache_file"]))
    return cast("PlaylistCache", g._playlist_cache)


def get_playlist_cache_summary() -> list[dict[str, Any]]:
    """List cached playlists with id, video_count, last_updated."""
    return load_playlist_cache().summary()


def get_main_playlist_name() -> str:
    """Return the configured main playlist name (falls back to the default)."""
    return str(_get_playlist_context()["name"])


def get_playlist_cache_tracks(playlist_name: str) -> list[dict[str, Any]]:
    """Resolve a playlist cache template's video IDs to artist/title via search cache."""
    pc = load_playlist_cache()
    video_ids = pc.get_video_ids(playlist_name)
    if not video_ids:
        return []

    sc = load_search_cache()
    overrides = load_overrides()

    vid_to_info: dict[str, dict[str, Any]] = {}
    for sc_entry in sc.values():
        vid = sc_entry.get("video_id")
        if vid and vid not in vid_to_info:
            vid_to_info[vid] = {
                "artist": sc_entry.get("artist", ""),
                "title": sc_entry.get("title", ""),
                "yt_title": sc_entry.get("yt_title"),
                "source": "cache",
            }
    for _key, ov_entry in overrides.override_items():
        vid = ov_entry.get("video_id")
        if vid and vid not in vid_to_info:
            vid_to_info[vid] = {
                "artist": ov_entry.get("artist", ""),
                "title": ov_entry.get("title", ""),
                "yt_title": None,
                "source": "override",
            }

    return [
        {
            "video_id": vid,
            **vid_to_info.get(vid, {"artist": "", "title": "", "yt_title": None, "source": "unknown"}),
        }
        for vid in video_ids
    ]


def remove_playlist_from_cache(playlist_name: str) -> bool:
    """Remove a single playlist entry from the playlist cache (cache-only)."""
    pc = load_playlist_cache()
    if playlist_name in pc._cache:
        pc.remove(playlist_name)
        return True
    return False


def remove_track_from_playlist_cache(playlist_name: str, video_id: str) -> bool:
    """Remove a video ID from a playlist's cached template."""
    return load_playlist_cache().remove_video_id(playlist_name, video_id)


def clear_playlist_cache_all() -> int:
    """Clear all playlist cache entries. Returns count removed."""
    pc = load_playlist_cache()
    n = len(pc._cache)
    pc.clear()
    return n


def discover_ytm_playlists() -> dict[str, Any]:
    """Scan the YTM library and classify autogenerated playlists.

    Returns {"candidates": [...]} or {"error": "..."} on failure.
    """
    from src.playlist.discover import discover_playlists

    settings = _get_settings()
    if settings is None:
        return {"error": "Settings not configured", "candidates": []}

    custom_names = {c["name"] for c in load_custom_playlists_config()}
    pc = load_playlist_cache()
    tracked_ids = {str(e["id"]) for e in pc._cache.values() if isinstance(e, dict) and e.get("id")}
    tracked_names = {name for name, e in pc._cache.items() if isinstance(e, dict) and e.get("id")}

    try:
        from ytmusicapi import YTMusic

        yt = YTMusic(str(BROWSER_JSON_FILE))
        library = yt.get_library_playlists(limit=1000) or []
    except Exception:
        logger.warning("Failed to discover YTM playlists", exc_info=True)
        return {"error": "Failed to reach YouTube Music", "candidates": []}

    for pl in library:
        title = str(pl.get("title") or "")
        pid = pl.get("playlistId")
        if not title or not isinstance(pid, str) or not pid:
            continue
        entry = pc._cache.get(title)
        if isinstance(entry, dict) and entry.get("id") and str(entry["id"]) != pid:
            old_id = str(entry["id"])
            pc.track_id(title, pid)
            history_record_action(
                "playlist_heal",
                title=title,
                video_id=pid,
                detail=f"reconciled ID {old_id} → {pid}",
            )

    return {"candidates": discover_playlists(library, settings, custom_names, tracked_ids, tracked_names)}


def list_tracked_playlists() -> dict[str, Any]:
    """Classify cached playlists offline (no YTM call) for the Playlists tab.

    Returns {"candidates": [...]} where every entry is tracked.
    """
    from src.playlist.discover import classify_playlist

    pc = load_playlist_cache()
    settings = _get_settings()
    custom_names = {c["name"] for c in load_custom_playlists_config()} if settings else set()
    out: list[dict[str, Any]] = []
    for name, entry in pc._cache.items():
        if not isinstance(entry, dict) or not entry.get("id"):
            continue
        category = "unknown"
        if settings is not None:
            category, _autogen, _conf = classify_playlist(name, "", settings, custom_names)
        out.append({"title": name, "id": str(entry["id"]), "category": category, "tracked": True})
    out.sort(key=lambda x: (x["category"], x["title"].lower()))
    return {"candidates": out}


def track_playlists_in_cache(items: list[dict[str, Any]]) -> int:
    """Write selected playlist IDs into the cache (IDs only). Returns count."""
    pc = load_playlist_cache()
    n = 0
    for it in items:
        name = str(it.get("title") or it.get("name") or "").strip()
        pid = str(it.get("id") or "").strip()
        if name and pid:
            pc.track_id(name, pid)
            n += 1
    return n


def delete_ytm_playlist(playlist_id: str, name: str | None = None) -> dict[str, Any]:
    """Delete a playlist from YouTube Music and drop its cache entry."""
    pc = load_playlist_cache()
    if not name:
        for pl_name, entry in pc._cache.items():
            if isinstance(entry, dict) and entry.get("id") == playlist_id:
                name = pl_name
                break
    try:
        from ytmusicapi import YTMusic

        yt = YTMusic(str(BROWSER_JSON_FILE))
        yt.delete_playlist(playlist_id)
    except Exception:
        logger.warning("Failed to delete YTM playlist", exc_info=True)
        return {"deleted": False, "error": "Failed to delete playlist on YouTube Music"}
    if name:
        pc.remove(name)
    return {"deleted": True, "name": name}


def prune_old_weeklies_ytm() -> dict[str, Any]:
    """Delete old weekly playlists on YTM, keeping the configured count."""
    from src.playlist.weekly import _prune_old_weeklies

    settings = _get_settings()
    if settings is None:
        return {"error": "Settings not configured", "deleted": []}
    base_prefix = getattr(settings, "weekly_playlist_prefix", None) or _derive_weekly_prefix(settings.playlist_name)
    keep_weeks = int(getattr(settings, "weekly_keep_weeks", 2))
    pc = load_playlist_cache()
    try:
        from ytmusicapi import YTMusic

        yt = YTMusic(str(BROWSER_JSON_FILE))
        to_prune = _prune_old_weeklies(yt, base_prefix, keep_weeks)
    except Exception:
        logger.warning("Failed to prune old weekly playlists", exc_info=True)
        return {"error": "Failed to reach YouTube Music", "deleted": []}
    deleted: list[str] = []
    for title, pid in to_prune:
        try:
            yt.delete_playlist(pid)
            pc.remove(title)
            deleted.append(title)
        except Exception:
            continue
    return {"deleted": deleted}


def clear_search_cache_all() -> int:
    """Clear all search cache entries. Returns count removed."""
    sc = load_search_cache()
    n = len(sc._cache)
    sc.clear()
    return n


def clear_search_cache_notfound() -> int:
    """Clear all not-found entries from search cache. Returns count removed."""
    return load_search_cache().clear_notfound()


def clear_tag_cache_all() -> int:
    """Clear all tag cache entries. Returns count removed."""
    tc = load_tag_cache()
    n = len(tc._cache)
    tc.clear()
    return n


def bulk_delete_search_cache(keys: list[str]) -> int:
    """Delete multiple search cache entries by raw key. Returns count deleted."""
    return load_search_cache().delete_keys(keys)


def bulk_delete_tag_cache(keys: list[str]) -> int:
    """Delete multiple tag cache entries by raw key. Returns count deleted."""
    return load_tag_cache().delete_keys(keys)


def get_last_sync_time() -> str | None:
    """Get last sync time from playlist cache."""
    ctx = _get_playlist_context()

    if not ctx["cache_file"].exists():
        return None
    try:
        with ctx["cache_file"].open() as f:
            data = json.load(f)

        playlist_entry = data.get(ctx["name"], {})
        return cast("str | None", playlist_entry.get("last_updated"))
    except Exception:
        return None


def get_overrides_data() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Get all overrides and blacklist entries."""
    overrides = load_overrides()

    override_list = []
    for key, data in overrides.override_items():
        fb_artist, fb_title = _parse_artist_title_from_key(key)
        override_list.append(
            {
                "key": key,
                "artist": data.get("artist", fb_artist),
                "title": data.get("title", fb_title),
                "video_id": data.get("video_id"),
                "reason": data.get("reason", ""),
                "timestamp": data.get("timestamp"),
            }
        )

    blacklist = []
    for key, data in overrides.blacklist_items():
        fb_artist, fb_title = _parse_artist_title_from_key(key)
        blacklist.append(
            {
                "key": key,
                "artist": data.get("artist", fb_artist),
                "title": data.get("title", fb_title),
                "reason": data.get("reason", ""),
                "timestamp": data.get("timestamp"),
            }
        )

    return override_list, blacklist


def get_artist_blacklist_data() -> list[dict[str, Any]]:
    """Get all artist blacklist entries."""
    overrides = load_overrides()
    artists = []
    for key, data in overrides.artist_blacklist_items():
        artists.append(
            {
                "key": key,
                "artist": data.get("artist", key),
                "reason": data.get("reason", ""),
                "timestamp": data.get("timestamp"),
            }
        )
    return artists


FAILURE_LOG_FILE = CACHE_DIR / ".last_failure.json"


def load_failure_log() -> dict[str, Any] | None:
    """Load the last failure log if it exists.

    Returns None if no failure log exists (sync was successful).
    """
    if not FAILURE_LOG_FILE.exists():
        return None
    try:
        with FAILURE_LOG_FILE.open() as f:
            return cast("dict[str, Any] | None", json.load(f))
    except Exception:
        return None


def clear_failure_log() -> bool:
    """Clear the failure log.

    Returns True if the file was deleted, False otherwise.
    """
    if FAILURE_LOG_FILE.exists():
        try:
            FAILURE_LOG_FILE.unlink()
            return True
        except Exception:
            return False
    return False


def get_playlist_links() -> dict[str, Any]:
    """Get URLs to the main playlist and latest weekly playlist (if exists).

    Returns dict[str, Any] with:
        - main_url: URL to main playlist (or None)
        - main_name: Name of main playlist
        - weekly_url: URL to latest weekly playlist (or None)
        - weekly_name: Name of latest weekly playlist
        - weekly_enabled: Whether weekly playlists are enabled
    """
    ctx = _get_playlist_context()
    playlist_cache_file = ctx["cache_file"]
    playlist_name = ctx["name"]
    weekly_enabled = ctx["weekly_enabled"]
    weekly_prefix_base = ctx["weekly_prefix"]

    result = {
        "main_url": None,
        "main_name": playlist_name,
        "weekly_url": None,
        "weekly_name": None,
        "weekly_enabled": weekly_enabled,
    }

    if not playlist_cache_file.exists():
        return result

    try:
        with playlist_cache_file.open() as f:
            data = json.load(f)

        main_entry = data.get(playlist_name, {})
        main_id = main_entry.get("id")
        if main_id:
            result["main_url"] = f"https://music.youtube.com/playlist?list={main_id}"

        if weekly_enabled:
            weekly_prefix = f"{weekly_prefix_base} week of "
            weekly_entries = [(name, entry) for name, entry in data.items() if name.startswith(weekly_prefix) and entry.get("id")]
            if weekly_entries:
                weekly_entries.sort(key=lambda x: x[0], reverse=True)
                latest_name, latest_entry = weekly_entries[0]
                result["weekly_url"] = f"https://music.youtube.com/playlist?list={latest_entry['id']}"
                result["weekly_name"] = latest_name

        return result
    except Exception:
        return result


def get_playlist_mappings() -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Build the playlist mappings list with override/blacklist annotations.

    Returns:
        Tuple of (playlist_mappings list, run_log dict[str, Any]).
    """
    run_log = load_run_log()
    overrides = load_overrides()
    override_keys = overrides.override_keys()
    blacklist_keys = overrides.blacklist_keys()

    playlist_mappings: list[dict[str, Any]] = []
    for m in run_log["mappings"]:
        if (m.get("video_id") or m.get("pending_retry")) and len(playlist_mappings) < run_log["limit"]:
            key = track_id_key(m["artist"], m["title"])
            m["is_blacklisted"] = key in blacklist_keys
            m["is_overridden"] = key in override_keys
            m["ytm_url"] = f"https://music.youtube.com/watch?v={m['video_id']}" if m.get("video_id") else None
            playlist_mappings.append(m)

    return playlist_mappings, run_log


def _env_has_user_config(path: Path) -> bool:
    """Return True if .env contains user-supplied config (not just auto-generated keys)."""
    auto_keys = {"FLASK_SECRET_KEY"}
    try:
        for line in path.read_text().splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            key = stripped.split("=", 1)[0].strip()
            if key not in auto_keys:
                return True
    except OSError:
        return False
    return False


def get_setup_status() -> dict[str, Any]:
    """Check if first-time setup is needed.

    Returns:
        Dict with keys: needs_setup, has_env, has_browser_json, needs_auth.
    """
    env_exists = ENV_FILE.exists()
    env_empty = not _env_has_user_config(ENV_FILE)
    needs_setup = not env_exists or env_empty

    browser_exists = BROWSER_JSON_FILE.exists()
    browser_valid = browser_exists and BROWSER_JSON_FILE.stat().st_size > 3  # {} is 2-3 bytes

    return {
        "needs_setup": needs_setup,
        "has_env": env_exists and not env_empty,
        "has_browser_json": browser_valid,
        "needs_auth": env_exists and not env_empty and not browser_valid,
    }


def load_tag_cache() -> TagCache:
    """Load tag cache."""
    if "_tag_cache" not in g:
        settings = _get_settings()
        if settings:
            g._tag_cache = TagCache(settings.tag_cache_file, ttl_days=settings.tag_cache_ttl_days)
        else:
            g._tag_cache = TagCache(str(TAG_CACHE_FILE))
    return cast("TagCache", g._tag_cache)


def load_tag_overrides() -> TagOverrides:
    """Load tag overrides."""
    if "_tag_overrides" not in g:
        settings = _get_settings()
        if settings:
            g._tag_overrides = TagOverrides(settings.tag_overrides_file)
        else:
            g._tag_overrides = TagOverrides(str(TAG_OVERRIDES_FILE))
    return cast("TagOverrides", g._tag_overrides)


def _legacy_min_count() -> int:
    """2.x's tag rule for cache entries 2.x left behind (Last.fm weights, 0 to 100)."""
    return _from_settings(lambda s: s.tag_min_count, 10)


def get_tag_stats() -> dict[str, Any]:
    """Get tag cache statistics."""
    return load_tag_cache().stats()


def get_tag_cache_tracks() -> list[dict[str, Any]]:
    """Get tag cache tracks with override annotations, and where to tag the ones without tags on MusicBrainz."""
    cache = load_tag_cache()
    overrides = load_tag_overrides()
    mbids = MbidCache(_from_settings(lambda s: s.mbid_cache_file, str(MBID_CACHE_FILE)))
    tracks = []
    seen_keys: set[str] = set()

    for key, entry in cache.items():
        seen_keys.add(key)
        fb_artist, fb_title = _parse_artist_title_from_key(key)
        artist = entry.get("artist", fb_artist)
        title = entry.get("title", fb_title)
        raw_tags = entry.get("tags", [])
        final_tags = overrides.apply(artist, title, raw_tags)
        override_result = overrides.get(artist, title)
        has_override = override_result is not None
        override_mode = override_result[1] if override_result else None
        override_tags = [t["name"] for t in override_result[0]] if override_result else []
        source_tags = [t["name"] for t in raw_tags if isinstance(t, dict)]
        tracks.append(
            {
                "key": key,
                "artist": artist,
                "title": title,
                "tags": final_tags,
                "source_tags": source_tags,
                "found": bool(entry.get("found", True)),
                "mb_links": {} if final_tags else mbids.tag_links(artist, title),
                "legacy": not entry.get("provider"),
                "has_override": has_override,
                "override_mode": override_mode,
                "override_tags": override_tags,
                "timestamp": entry.get("timestamp"),
            }
        )

    for key, data in overrides.items():
        if key in seen_keys:
            continue
        fb_artist, fb_title = _parse_artist_title_from_key(key)
        artist = data.get("artist", fb_artist)
        title = data.get("title", fb_title)
        override_result = overrides.get(artist, title)
        if not override_result:
            continue
        override_tag_objs, mode = override_result
        override_tags = [t["name"] for t in override_tag_objs]
        tracks.append(
            {
                "key": key,
                "artist": artist,
                "title": title,
                "tags": override_tag_objs,
                "source_tags": [],
                "found": True,
                "legacy": False,
                "has_override": True,
                "override_mode": mode,
                "override_tags": override_tags,
                "timestamp": data.get("timestamp"),
            }
        )

    tracks.sort(key=lambda x: x.get("timestamp") or "", reverse=True)
    return tracks


def get_tag_overrides_data() -> list[dict[str, Any]]:
    """Get all tag override entries."""
    overrides = load_tag_overrides()
    result = []
    for key, data in overrides.items():
        fb_artist, fb_title = _parse_artist_title_from_key(key)
        result.append(
            {
                "key": key,
                "artist": data.get("artist", fb_artist),
                "title": data.get("title", fb_title),
                "tags": data.get("tags", []),
                "mode": data.get("mode", "add"),
                "reason": data.get("reason", ""),
            }
        )
    return result


def get_track_tags_map() -> dict[str, list[str]]:
    """Build artist|title → tag names map (the tags the cache stores, see ``usable_tags``, with overrides)."""
    cache = load_tag_cache()
    overrides = load_tag_overrides()
    legacy_min_count = _legacy_min_count()
    tag_map: dict[str, list[str]] = {}
    for key, entry in cache.items():
        fb_artist, fb_title = _parse_artist_title_from_key(key)
        artist = entry.get("artist", fb_artist)
        title = entry.get("title", fb_title)
        final_tags = overrides.apply(artist, title, usable_tags(entry, legacy_min_count))
        tag_names = [t["name"] for t in final_tags if isinstance(t, dict)]
        if tag_names:
            tag_map[key] = tag_names
    for key, data in overrides.items():
        if key in tag_map:
            continue
        fb_artist, fb_title = _parse_artist_title_from_key(key)
        result = overrides.get(data.get("artist", fb_artist), data.get("title", fb_title))
        if result:
            tag_names = [t["name"] for t in result[0]]
            if tag_names:
                tag_map[key] = tag_names
    return tag_map


def get_track_tag_overrides_map() -> dict[str, dict[str, Any]]:
    """Build artist|title → tag overrides map."""
    overrides = load_tag_overrides()
    result: dict[str, dict[str, Any]] = {}
    for key, data in overrides.items():
        fb_artist, fb_title = _parse_artist_title_from_key(key)
        artist = data.get("artist", fb_artist)
        title = data.get("title", fb_title)
        override_result = overrides.get(artist, title)
        if override_result:
            tag_names = [t["name"] for t in override_result[0]]
            result[key] = {"tags": ", ".join(tag_names)}
    return result


def get_tag_suggestions() -> list[str]:
    """Get sorted unique tag names."""
    cache = load_tag_cache()
    overrides = load_tag_overrides()
    legacy_min_count = _legacy_min_count()
    counts: dict[str, int] = {}
    for _key, entry in cache.items():
        fb_artist, fb_title = _parse_artist_title_from_key(_key)
        artist = entry.get("artist", fb_artist)
        title = entry.get("title", fb_title)
        final_tags = overrides.apply(artist, title, usable_tags(entry, legacy_min_count))
        for t in final_tags:
            if isinstance(t, dict):
                name = t["name"].lower()
                counts[name] = counts.get(name, 0) + 1
    for _key, data in overrides.items():
        for tag_name in data.get("tags", []):
            name = tag_name.lower() if isinstance(tag_name, str) else ""
            if name and name not in counts:
                counts[name] = 1
    return sorted(counts, key=lambda n: counts[n], reverse=True)


def get_artist_suggestions() -> list[str]:
    """Get sorted unique artist names from found search-cache tracks."""
    cache = load_search_cache()
    seen: dict[str, str] = {}
    for key, entry in cache.items():
        if not entry.get("video_id"):
            continue
        fb_artist, _fb_title = _parse_artist_title_from_key(key)
        artist = (entry.get("artist") or fb_artist or "").strip()
        if artist:
            seen.setdefault(artist.lower(), artist)
    return [seen[k] for k in sorted(seen)]


def load_custom_playlists_config() -> list[dict[str, Any]]:
    """Load custom playlist configs for the web UI."""
    settings = _get_settings()
    path = settings.custom_playlists_file if settings else str(CUSTOM_PLAYLISTS_FILE)
    configs = load_custom_playlists(path)

    cache_file = Path(settings.cache_playlist_file) if settings else PLAYLIST_CACHE_FILE
    cache_data: dict[str, Any] = {}
    if cache_file.exists():
        try:
            with cache_file.open() as f:
                cache_data = json.load(f)
        except Exception:
            pass

    return [
        {
            "name": c.name,
            "description": c.description,
            "kind": c.kind,
            "tags": list(c.tags),
            "artists": list(c.artists),
            "match": c.match,
            "limit": c.limit,
            "blacklist": sorted(c.blacklist),
            "blacklist_artists": sorted(c.blacklist_artists),
            "backfill": c.backfill,
            "auto_sync": c.auto_sync,
            "privacy": c.privacy,
            "discovery_seed": c.discovery_seed,
            "discovery_seed_auto": c.discovery_seed_auto,
            "discovery_seed_artists": list(c.discovery_seed_artists),
            "discovery_seed_tracks": [{"artist": a, "track": t} for a, t in c.discovery_seed_tracks],
            "discovery_exclude_scrobbled": c.discovery_exclude_scrobbled,
            "filter_template": c.filter_template,
            "filters": {
                "min_plays": c.filters.min_plays,
                "max_plays": c.filters.max_plays,
                "played_within_days": c.filters.played_within_days,
                "not_played_within_days": c.filters.not_played_within_days,
                "first_played_within_days": c.filters.first_played_within_days,
                "first_played_before_days": c.filters.first_played_before_days,
                "months": list(c.filters.months),
                "per_artist_limit": c.filters.per_artist_limit,
                "sort": c.filters.sort,
            },
            "track_count": len(cache_data.get(c.name, {}).get("video_ids", [])),
            "playlist_id": cache_data.get(c.name, {}).get("id"),
        }
        for c in configs
    ]


def save_custom_playlists_config(playlists: list[dict[str, Any]]) -> None:
    """Save custom playlist configs atomically."""
    settings = _get_settings()
    path = Path(settings.custom_playlists_file if settings else str(CUSTOM_PLAYLISTS_FILE))
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_file = path.with_suffix(".tmp")
    with temp_file.open("w") as f:
        json.dump({"playlists": playlists}, f, indent=2)
    temp_file.replace(path)


def _write_export_formats(formats: list[dict[str, Any]], seed_version: int) -> None:
    """Atomically write the export-formats file with its seed version."""
    EXPORT_FORMATS_FILE.parent.mkdir(parents=True, exist_ok=True)
    temp_file = EXPORT_FORMATS_FILE.with_suffix(".tmp")
    with temp_file.open("w") as f:
        json.dump({"_seed_version": seed_version, "formats": formats}, f, indent=2)
    temp_file.replace(EXPORT_FORMATS_FILE)


def load_export_formats_config() -> list[dict[str, str]]:
    """Load saved custom export formats, adding any newly-shipped built-ins once."""
    from .export import DEFAULT_EXPORT_FORMATS, EXPORT_FORMATS_SEED_VERSION, sanitize_export_formats

    if not EXPORT_FORMATS_FILE.exists():
        return [dict(f) for f in DEFAULT_EXPORT_FORMATS]
    try:
        with EXPORT_FORMATS_FILE.open() as f:
            raw = json.load(f)
    except Exception:
        return [dict(f) for f in DEFAULT_EXPORT_FORMATS]

    formats = sanitize_export_formats(raw.get("formats") if isinstance(raw, dict) else raw)
    seed_version = raw.get("_seed_version", 0) if isinstance(raw, dict) else 0
    if seed_version < EXPORT_FORMATS_SEED_VERSION:
        have = {f["name"].lower() for f in formats}
        formats.extend(dict(d) for d in DEFAULT_EXPORT_FORMATS if d["name"].lower() not in have)
        _write_export_formats(formats, EXPORT_FORMATS_SEED_VERSION)
    return formats


def save_export_formats_config(formats: list[dict[str, Any]]) -> list[dict[str, str]]:
    """Persist saved export formats atomically; returns the sanitised list."""
    from .export import EXPORT_FORMATS_SEED_VERSION, sanitize_export_formats

    clean = sanitize_export_formats(formats)
    _write_export_formats(clean, EXPORT_FORMATS_SEED_VERSION)
    return clean


def restore_default_export_formats() -> list[dict[str, str]]:
    """Re-add any missing built-in starter formats, keeping the user's own; returns the merged list."""
    from .export import DEFAULT_EXPORT_FORMATS

    current = load_export_formats_config()
    have = {f["name"].lower() for f in current}
    current.extend(dict(d) for d in DEFAULT_EXPORT_FORMATS if d["name"].lower() not in have)
    return save_export_formats_config(current)


def delete_custom_playlist_data(index: int, delete_from_ytm: bool = False) -> dict[str, Any]:
    """Delete a custom playlist: config, cache entry, and optionally from YTM.

    Returns a result dict[str, Any] with status info and any warnings.
    """
    import logging

    log = logging.getLogger(__name__)
    playlists = load_custom_playlists_config()
    if index < 0 or index >= len(playlists):
        return {"error": "Invalid playlist index"}

    pl = playlists[index]
    name = pl["name"]
    warnings: list[str] = []

    settings = _get_settings()
    cache_file = Path(settings.cache_playlist_file) if settings else PLAYLIST_CACHE_FILE
    ytm_playlist_id = None
    if cache_file.exists():
        try:
            with cache_file.open() as f:
                cache_data = json.load(f)
            ytm_playlist_id = cache_data.get(name, {}).get("id")
            if name in cache_data:
                del cache_data[name]
                temp_file = cache_file.with_suffix(".tmp")
                with temp_file.open("w") as f:
                    json.dump(cache_data, f, indent=2)
                temp_file.replace(cache_file)
        except Exception as e:
            log.warning("Failed to remove '%s' from playlist cache: %s", name, e)
            warnings.append("Failed to remove from playlist cache")

    if delete_from_ytm and ytm_playlist_id:
        try:
            from ytmusicapi import YTMusic

            yt = YTMusic(str(BROWSER_JSON_FILE))
            yt.delete_playlist(ytm_playlist_id)
        except Exception as e:
            log.warning("Failed to delete playlist '%s' from YTM: %s", name, e)
            warnings.append("Failed to delete from YouTube Music")

    updated = [p for i, p in enumerate(playlists) if i != index]
    save_custom_playlists_config(updated)

    return {"status": "deleted", "name": name, "warnings": warnings}


def get_custom_playlist_tracks(index: int) -> list[dict[str, Any]]:
    """Return tracks that are actually in a custom playlist (from playlist cache).

    Mirrors the main playlist approach: reads the synced video IDs from the
    playlist cache, then reverse-resolves to artist/title via the search cache.
    """
    playlists = load_custom_playlists_config()
    if index < 0 or index >= len(playlists):
        return []
    pl = playlists[index]
    playlist_name = pl["name"]
    blacklist_set = {b.lower() for b in pl.get("blacklist", [])}
    blacklist_artists_set = {b.lower() for b in pl.get("blacklist_artists", [])}

    settings = _get_settings()
    cache_file = Path(settings.cache_playlist_file) if settings else PLAYLIST_CACHE_FILE
    if not cache_file.exists():
        return []

    try:
        with cache_file.open() as f:
            cache_data = json.load(f)
    except Exception:
        return []

    entry = cache_data.get(playlist_name, {})
    video_ids = entry.get("video_ids", [])
    if not video_ids:
        return []

    search_cache = load_search_cache()
    overrides = load_overrides()
    override_keys = overrides.override_keys()
    blacklist_keys = overrides.blacklist_keys()

    vid_to_info: dict[str, dict[str, Any]] = {}
    for _key, sc_entry in search_cache.items():
        vid = sc_entry.get("video_id")
        if vid and vid not in vid_to_info:
            fb_artist, fb_title = _parse_artist_title_from_key(_key)
            vid_to_info[vid] = {
                "artist": sc_entry.get("artist", fb_artist),
                "title": sc_entry.get("title", fb_title),
                "yt_title": sc_entry.get("yt_title"),
                "source": "cache",
            }
    for _key, ov_entry in overrides.override_items():
        vid = ov_entry.get("video_id")
        if vid and vid not in vid_to_info:
            fb_artist, fb_title = _parse_artist_title_from_key(_key)
            vid_to_info[vid] = {
                "artist": ov_entry.get("artist", fb_artist),
                "title": ov_entry.get("title", fb_title),
                "yt_title": None,
                "source": "override",
            }

    tag_cache = load_tag_cache()
    tag_overrides = load_tag_overrides()
    legacy_min_count = _legacy_min_count()

    results = []
    for vid in video_ids:
        info = vid_to_info.get(vid)
        if not info:
            continue

        artist = info["artist"]
        title = info["title"]

        entry = tag_cache.get_entry(artist, title)
        final_tags = tag_overrides.apply(artist, title, usable_tags(entry, legacy_min_count) if entry else [])
        display_tags = [t["name"] for t in final_tags if isinstance(t, dict)]

        key = track_id_key(artist, title)
        is_overridden = key in override_keys
        is_blacklisted = key in blacklist_keys
        is_pl_blacklisted = key in blacklist_set
        is_pl_artist_blacklisted = artist.lower() in blacklist_artists_set

        results.append(
            {
                "artist": artist,
                "title": title,
                "tags": display_tags,
                "video_id": vid,
                "yt_title": info.get("yt_title"),
                "ytm_url": f"https://music.youtube.com/watch?v={vid}",
                "source": info.get("source", "cache"),
                "is_overridden": is_overridden,
                "is_blacklisted": is_blacklisted,
                "is_playlist_blacklisted": is_pl_blacklisted,
                "is_playlist_artist_blacklisted": is_pl_artist_blacklisted,
            }
        )

    return results


_history_db: HistoryDB | None = None
_local_scrobble_db: LocalScrobbleDB | None = None


def get_history_db() -> HistoryDB | None:
    """Return the shared HistoryDB instance, or None if disabled.

    Works both inside Flask request context and from background threads
    (e.g. scheduler).
    """
    global _history_db
    if _history_db is not None:
        return _history_db

    settings = load_settings()

    if not settings or not settings.history_db_enabled:
        return None

    _history_db = HistoryDB(settings.history_db_file)
    return _history_db


def reset_history_db() -> None:
    """Reset the cached HistoryDB instance (e.g. after settings change)."""
    global _history_db
    if _history_db is not None:
        _history_db.close()
    _history_db = None


def is_history_enabled() -> bool:
    """Check if history DB is enabled in settings."""
    return _from_settings(lambda s: s.history_db_enabled, False)


def get_scrobble_source() -> str | None:
    """The configured listen source (``SCROBBLE_SOURCE``, resolved), or None without settings."""
    return _from_settings(lambda s: s.scrobble_source, None)


def is_scrobbler_enabled() -> bool:
    """Check if the history scrobbler is enabled in settings."""
    return _from_settings(lambda s: s.scrobbler_enabled, False)


def get_local_scrobble_db() -> LocalScrobbleDB | None:
    """Return the shared LocalScrobbleDB instance, or None if disabled.

    Works both inside a Flask request context and from background threads.
    """
    global _local_scrobble_db
    if _local_scrobble_db is not None:
        return _local_scrobble_db

    settings = load_settings()

    if not settings or not settings.use_local_history_db:
        return None

    _local_scrobble_db = LocalScrobbleDB(settings.local_history_db_file)
    return _local_scrobble_db


def reset_local_scrobble_db() -> None:
    """Reset the cached LocalScrobbleDB instance (e.g. after settings change)."""
    global _local_scrobble_db
    if _local_scrobble_db is not None:
        _local_scrobble_db.close()
    _local_scrobble_db = None


def is_local_history_enabled() -> bool:
    """Check if the local history DB is enabled in settings."""
    return _from_settings(lambda s: s.use_local_history_db, False)


def get_discovery_seed_options(limit: int = 300) -> dict[str, Any]:
    """Return candidate seed artists/tracks for the discovery manual seed picker.

    Sourced from the local history DB when enabled (ranked by play count),
    otherwise from resolved search-cache entries (alphabetical). Output is capped
    at ``limit`` entries per list.
    """
    db = get_local_scrobble_db()
    if db is not None:
        rows = db.get_scoring_rows(min_plays=1)  # (artist, track, album, plays, first, last), plays DESC
        tracks = [{"artist": artist, "title": track} for artist, track, _album, _plays, _first, _last in rows[:limit]]
        artist_plays: dict[str, int] = {}
        artist_display: dict[str, str] = {}
        for artist, _track, _album, plays, _first, _last in rows:
            key = artist.lower()
            artist_plays[key] = artist_plays.get(key, 0) + int(plays)
            artist_display.setdefault(key, artist)
        top_artists = sorted(artist_plays.items(), key=lambda kv: kv[1], reverse=True)[:limit]
        artists = [artist_display[key] for key, _ in top_artists]
        return {"artists": artists, "tracks": tracks, "source": "local_db"}

    sc = load_search_cache()
    tracks_out: list[dict[str, str]] = []
    seen_tracks: set[tuple[str, str]] = set()
    artist_display_cache: dict[str, str] = {}
    for entry in sc.values():
        artist = (entry.get("artist") or "").strip()
        title = (entry.get("title") or "").strip()
        if not artist or not title:
            continue
        artist_display_cache.setdefault(artist.lower(), artist)
        track_key = track_id(artist, title)
        if track_key not in seen_tracks:
            seen_tracks.add(track_key)
            tracks_out.append({"artist": artist, "title": title})
    tracks_out.sort(key=lambda t: track_id(t["artist"], t["title"]))
    artists = sorted(artist_display_cache.values(), key=lambda a: a.lower())
    return {"artists": artists[:limit], "tracks": tracks_out[:limit], "source": "search_cache"}


def history_record_action(
    action_type: str,
    artist: str | None = None,
    title: str | None = None,
    video_id: str | None = None,
    detail: str | None = None,
    source: str = "web",
) -> None:
    """Record an action in the history DB if enabled."""
    db = get_history_db()
    if db:
        db.record_action(action_type, artist, title, video_id, detail, source)
