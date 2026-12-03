"""Shared workflow primitives: context construction and scrobble fetching."""

import logging

from ytmusicapi import YTMusic

from ..cache.playlist import PlaylistCache
from ..cache.search import SearchCache, SearchOverrides
from ..cache.tags import TagCache, TagOverrides
from ..config import Settings
from ..context import RuntimeContext
from ..lastfm import LocalScrobbleDB, Scrobble
from ..sources import build_source, recent_listens, source_label
from ..sources.http import enable_ipv4_only
from ..ytm import build_oauth_client

log = logging.getLogger(__name__)


def build_context(settings: Settings) -> RuntimeContext:
    """Build the shared RuntimeContext (auth, caches, overrides)."""
    if settings.lastfm_force_ipv4:
        enable_ipv4_only()

    log.info("Authenticating with YTMusic...")
    ytm = build_oauth_client(settings.ytm_auth_path)
    ytm_search = ytm if not settings.use_anon_search else YTMusic()

    return RuntimeContext(
        settings=settings,
        ytm=ytm,
        ytm_search=ytm_search,
        search_cache=SearchCache(
            settings.cache_search_file,
            settings.cache_search_ttl_days,
            settings.cache_notfound_ttl_days,
        ),
        search_overrides=SearchOverrides(settings.cache_overrides_file),
        playlist_cache=PlaylistCache(settings.cache_playlist_file),
        tag_cache=TagCache(settings.tag_cache_file, settings.tag_cache_ttl_days),
        tag_overrides=TagOverrides(settings.tag_overrides_file),
    )


def fetch_scrobbles(settings: Settings) -> list[Scrobble]:
    """Fetch recent scrobbles."""
    log.info("Fetching listens of '%s' from %s...", settings.source_user, source_label(settings.scrobble_source))
    return recent_listens(settings, settings.limit, settings.max_raw_scrobbles)


def sync_local_history(settings: Settings) -> LocalScrobbleDB:
    """Ingest the source's listens into the local history DB and return it.

    On the first run (empty DB) this reads the user's *entire* history, which
    can take a while (from ListenBrainz: an export it prepares first).
    Subsequent runs only read listens newer than the stored watermark.
    """
    db = LocalScrobbleDB(settings.lastfm_local_db_file)
    last_uts = db.get_last_scrobble_uts()
    full = last_uts is None

    if last_uts is None:
        log.warning(
            "Local history DB is empty: reading the FULL history of '%s' from %s. "
            "This may take a while on first run, and playlist ordering will switch to "
            "lifetime plays + recency (results may differ from recent-tracks mode).",
            settings.source_user,
            source_label(settings.scrobble_source),
        )
    else:
        log.info("Updating the local history DB for '%s' (incremental from last sync)...", settings.source_user)

    total = 0
    source = build_source(settings)
    for pages, page in enumerate(source.history(last_uts, max_listens=settings.lastfm_local_db_max_scrobbles), start=1):
        total += db.ingest_scrobbles(page)
        if full and pages % 25 == 0:
            log.info("  ...ingested %d scrobbles so far (%d pages)", total, pages)

    db.mark_synced(full=full)
    log.info(
        "Local Last.fm DB %s: +%d scrobbles ingested (%d unique tracks total)",
        "full crawl complete" if full else "updated",
        total,
        db.get_track_count(),
    )
    return db


def scrobbles_from_local_history(settings: Settings) -> list[Scrobble]:
    """Sync the local Last.fm DB and return its tracks as ``Scrobble`` objects.

    Rows are ordered most-played first (so play-count ranking is preserved when
    downstream code derives seeds via a ``Counter``) and each track's timestamp
    is its most recent play (used by discovery's rediscover window).
    """
    db = sync_local_history(settings)
    rows = db.get_scoring_rows(min_plays=1)
    db.close()
    return [Scrobble(artist=artist, track=track, album=album, ts=last_uts) for artist, track, album, _plays, _first, last_uts in rows]
