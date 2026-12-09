"""Builder for the main dashboard page context.

Collects the independent data sources the dashboard template needs into a
single :class:`DashboardContext`, keeping the ``/`` route thin.
"""

from __future__ import annotations

from dataclasses import dataclass, field, fields
from typing import Any

from src.config import (
    SCROBBLER_IDLE_MINUTES_DEFAULT,
    SCROBBLER_POLL_MINUTES_DEFAULT,
    SCROBBLER_POLL_MINUTES_MAX,
    SCROBBLER_POLL_MINUTES_MIN,
)

from .data import (
    get_artist_blacklist_data,
    get_cache_stats,
    get_cached_tracks,
    get_last_sync_time,
    get_not_found_tracks,
    get_overrides_data,
    get_playlist_links,
    get_playlist_mappings,
    get_scrobble_source,
    get_setup_status,
    get_tag_cache_tracks,
    get_tag_overrides_data,
    get_tag_stats,
    get_track_tag_overrides_map,
    get_track_tags_map,
    is_history_enabled,
    is_scrobbler_enabled,
    load_custom_playlists_config,
)
from .env import DASHBOARD_SWITCH_DEFAULTS, parse_env_file
from .notices import dashboard_notices
from .state import sync_state

DOCS_URL = "https://locko2901.github.io/scrobble-sync/"


def docs_href(where: str = "") -> str:
    """The docs address of ``"<page>#<anchor>"`` (the anchor is optional; "" is the docs' start page).

    The templates call it, and tips.js fills in its address for ``"{page}#{anchor}"`` (data-docs-href).
    """
    page, _, anchor = where.partition("#")
    href = f"{DOCS_URL}{page}/" if page else DOCS_URL
    return f"{href}#{anchor}" if anchor else href


_FALSY_VALUES = frozenset({"false", "0", "no", "off", "f", "n"})

SCROBBLER_INTERVALS = {
    "min": SCROBBLER_POLL_MINUTES_MIN,
    "max": SCROBBLER_POLL_MINUTES_MAX,
    "fastest": SCROBBLER_POLL_MINUTES_DEFAULT,
    "idle": SCROBBLER_IDLE_MINUTES_DEFAULT,
}


def _display_tips_enabled() -> bool:
    """Read the ``DISPLAY_TIPS`` env flag, or its default when it is missing."""
    raw = parse_env_file().get("DISPLAY_TIPS")
    if raw is None:
        return DASHBOARD_SWITCH_DEFAULTS["DISPLAY_TIPS"]
    return raw.strip().lower() not in _FALSY_VALUES


@dataclass(frozen=True, slots=True)
class DashboardContext:
    """All data required to render the main dashboard template."""

    mappings: Any
    limit: Any
    timestamp: Any
    total: Any
    resolved: int
    overrides: Any
    blacklist: Any
    blacklist_artists: Any
    cache_stats: Any
    cached_tracks: Any
    not_found_tracks: Any
    sync_running: bool
    last_sync: Any
    playlist_links: Any
    needs_setup: bool
    needs_auth: bool
    tag_cache_tracks: Any
    tag_stats: Any
    tag_overrides: Any
    custom_playlists: Any
    track_tags_map: Any
    tag_overrides_map: Any
    history_enabled: bool
    display_tips: bool
    scrobbler_enabled: bool = False
    notices: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def build(cls) -> DashboardContext:
        """Gather every data source the dashboard needs."""
        playlist_mappings, run_log = get_playlist_mappings()
        override_list, blacklist = get_overrides_data()
        setup = get_setup_status()

        return cls(
            mappings=playlist_mappings,
            limit=run_log["limit"],
            timestamp=run_log["timestamp"],
            total=run_log["total"],
            resolved=len(playlist_mappings),
            overrides=override_list,
            blacklist=blacklist,
            blacklist_artists=get_artist_blacklist_data(),
            cache_stats=get_cache_stats(),
            cached_tracks=get_cached_tracks(),
            not_found_tracks=get_not_found_tracks(),
            sync_running=sync_state["running"],
            last_sync=get_last_sync_time(),
            playlist_links=get_playlist_links(),
            needs_setup=setup["needs_setup"],
            needs_auth=setup["needs_auth"],
            tag_cache_tracks=get_tag_cache_tracks(),
            tag_stats=get_tag_stats(),
            tag_overrides=get_tag_overrides_data(),
            custom_playlists=load_custom_playlists_config(),
            track_tags_map=get_track_tags_map(),
            tag_overrides_map=get_track_tag_overrides_map(),
            history_enabled=is_history_enabled(),
            display_tips=_display_tips_enabled(),
            scrobbler_enabled=is_scrobbler_enabled(),
            notices=dashboard_notices(get_scrobble_source()),
        )

    def to_template_context(self) -> dict[str, Any]:
        """Return the keyword arguments for ``render_template``: every field, and the scrobbler's interval limits."""
        return {**{f.name: getattr(self, f.name) for f in fields(self)}, "scrobbler_intervals": SCROBBLER_INTERVALS}
