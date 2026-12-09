"""Settings from environment variables."""

import json
import logging
import os
import shutil
from collections.abc import Callable
from dataclasses import dataclass, field, fields
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

from .envfile import comment_only, missing_keys, set_value, split_line, write_env
from .notify import parse_apprise_urls

PROJECT_ROOT = Path(__file__).parent.parent

load_dotenv(PROJECT_ROOT / ".env")

_LEGACY_CACHE_DIR = PROJECT_ROOT / "cache"


def _resolve_runtime_dir() -> Path:
    """Resolve the runtime state directory, migrating legacy cache/ if needed.

    Resolution order:
    1. RUNTIME_DIR env var (new, explicit) - used as-is.
    2. CACHE_DIR env var (legacy, explicit) - used as-is for backwards compat.
    3. Default runtime/ - if it is missing but a legacy cache/ directory exists,
       the contents are moved over automatically so existing installs keep their
       history databases and caches.
    """
    explicit = os.getenv("RUNTIME_DIR") or os.getenv("CACHE_DIR")
    if explicit:
        return Path(explicit)

    target = PROJECT_ROOT / "runtime"
    if not target.exists() and _LEGACY_CACHE_DIR.is_dir():
        try:
            shutil.move(str(_LEGACY_CACHE_DIR), str(target))
            logging.getLogger(__name__).info("Migrated legacy cache/ directory to runtime/")
        except Exception as exc:  # pragma: no cover - defensive, keep data reachable
            logging.getLogger(__name__).warning("Could not migrate cache/ to runtime/: %s", exc)
            return _LEGACY_CACHE_DIR
    return target


RUNTIME_DIR = _resolve_runtime_dir()

CACHE_DIR = RUNTIME_DIR

CONFIG_DIR = Path(os.getenv("CONFIG_DIR", str(PROJECT_ROOT / "config")))

# The names of the files the app keeps in RUNTIME_DIR and CONFIG_DIR. Where a setting can move a
# file, its ``Settings`` field holds the path (the name in its folder by default).
PLAYLIST_CACHE_NAME = ".playlist_cache.json"
SEARCH_CACHE_NAME = ".search_cache.json"
TAG_CACHE_NAME = ".tag_cache.json"
MBID_CACHE_NAME = ".mbid_cache.json"
HISTORY_DB_NAME = "history.db"
LISTEN_HISTORY_DB_NAME = "listen_history.db"
SCROBBLER_DB_NAME = "scrobbler.db"
RUN_LOG_NAME = ".last_run_log.json"
FAILURE_LOG_NAME = ".last_failure.json"
DRY_RUN_PREVIEW_NAME = ".dry_run_preview.json"
THEME_OVERRIDES_NAME = ".theme_overrides.json"
SEARCH_OVERRIDES_NAME = "search_overrides.json"
TAG_OVERRIDES_NAME = "tag_overrides.json"
CUSTOM_PLAYLISTS_NAME = "custom_playlists.json"
EXPORT_FORMATS_NAME = "export_formats.json"


def _remap_legacy_path(value: str) -> str:
    """Rewrite a path pointing inside the old cache/ directory to RUNTIME_DIR.

    Keeps `.env` files copied from older releases (which reference cache/...)
    working after the runtime/ migration. Paths that are pinned to the legacy
    location on purpose (RUNTIME_DIR == cache/) or that live elsewhere are
    returned unchanged.
    """
    if RUNTIME_DIR == _LEGACY_CACHE_DIR:
        return value
    p = Path(value)
    try:
        if p.is_absolute():
            rel = p.relative_to(_LEGACY_CACHE_DIR)
        elif p.parts and p.parts[0] == "cache":
            rel = Path(*p.parts[1:])
        else:
            return value
    except ValueError:
        return value
    return str(RUNTIME_DIR / rel)


def _runtime_file(env_name: str, default: str) -> str:
    """Resolve a runtime file path from an env var, remapping legacy cache/ paths."""
    return _remap_legacy_path(_getenv(env_name) or default)


def _env_text(name: str, default: str) -> str:
    """A text setting from the environment (under its 2.x name too), without its inline comment; ``default`` when empty."""
    return _strip_inline_comment(_getenv(name)) or default


SOURCE_LISTENBRAINZ = "listenbrainz"
SOURCE_LIBREFM = "librefm"
SOURCE_LASTFM = "lastfm"
SOURCE_NAMES = (SOURCE_LISTENBRAINZ, SOURCE_LIBREFM, SOURCE_LASTFM)
DEFAULT_SOURCE = SOURCE_LISTENBRAINZ
LISTENBRAINZ_DEFAULT_API_URL = "https://api.listenbrainz.org"


def resolve_source(raw: str | None, *, audioscrobbler_user: str, audioscrobbler_api_key: str, listenbrainz_user: str) -> str:
    """The listen source to use: ``SCROBBLE_SOURCE`` when it names one, else what the credentials point to.

    Without the setting, an install that has Last.fm credentials and no
    ListenBrainz user keeps reading Last.fm; everything else uses ListenBrainz.
    """
    value = (_strip_inline_comment(raw) or "").strip().lower()
    if value in SOURCE_NAMES:
        return value
    if audioscrobbler_user and audioscrobbler_api_key and not listenbrainz_user:
        return SOURCE_LASTFM
    return DEFAULT_SOURCE


def missing_source_settings(source: str, *, audioscrobbler_user: str, audioscrobbler_api_key: str, listenbrainz_user: str) -> list[str]:
    """The settings the source needs that are empty."""
    if source == SOURCE_LISTENBRAINZ:
        return [] if listenbrainz_user else ["LISTENBRAINZ_USER"]
    missing = [] if audioscrobbler_user else ["AUDIOSCROBBLER_USER"]
    if source == SOURCE_LASTFM and not audioscrobbler_api_key:
        missing.append("AUDIOSCROBBLER_API_KEY")
    return missing


DEFAULT_PLAYLIST_NAME = "Recents (auto)"
# The log level when LOG_LEVEL is not set (Settings shows it as the level in use).
LOG_LEVEL_DEFAULT = "INFO"

# 2.x setting names and their v3 names. ``src.migration`` rewrites them in
# .env on start; ``_getenv`` still reads the old name from the environment
# (a compose file's ``environment:``) when the new one is not set.
ENV_RENAMES = {
    "LASTFM_USER": "AUDIOSCROBBLER_USER",
    "LASTFM_API_KEY": "AUDIOSCROBBLER_API_KEY",
    "LASTFM_API_SECRET": "AUDIOSCROBBLER_API_SECRET",
    "LASTFM_SESSION_KEY": "AUDIOSCROBBLER_SESSION_KEY",
    "LASTFM_SESSION_USER": "AUDIOSCROBBLER_SESSION_USER",
    "LASTFM_MAX_RETRIES": "SOURCE_MAX_RETRIES",
    "LASTFM_MAX_CONSECUTIVE_EMPTY": "SOURCE_MAX_CONSECUTIVE_EMPTY",
    "LASTFM_FORCE_IPV4": "FORCE_IPV4",
    "USE_LOCAL_LASTFM_DB": "USE_LOCAL_HISTORY_DB",
    "LASTFM_LOCAL_DB_FILE": "LOCAL_HISTORY_DB_FILE",
    "LASTFM_LOCAL_DB_MAX_SCROBBLES": "LOCAL_HISTORY_DB_MAX_SCROBBLES",
}
_OLD_ENV_NAMES = {new: old for old, new in ENV_RENAMES.items()}


def _getenv(name: str) -> str | None:
    """``os.getenv(name)``, or the value under the setting's 2.x name when only that is set."""
    value = os.getenv(name)
    if value is None and name in _OLD_ENV_NAMES:
        return os.getenv(_OLD_ENV_NAMES[name])
    return value


_RUNTIME_PATH_ENV_KEYS = (
    "CACHE_PLAYLIST_FILE",
    "CACHE_SEARCH_FILE",
    "TAG_CACHE_FILE",
    "HISTORY_DB_FILE",
    "LOCAL_HISTORY_DB_FILE",
    "LASTFM_LOCAL_DB_FILE",
)


def _legacy_cache_value_to_runtime(value: str) -> str | None:
    """Return the runtime/ equivalent of a legacy cache/ path, else None.

    Returns None for values that are not under the legacy cache/ directory
    (custom locations or paths already pointing at runtime/), so callers can
    leave those untouched. Relative inputs stay relative (``cache/x`` ->
    ``runtime/x``); absolute inputs under the legacy dir are rebased onto
    ``PROJECT_ROOT/runtime``.
    """
    v = value.strip()
    if not v:
        return None
    p = Path(v)
    if p.is_absolute():
        try:
            rel = p.relative_to(_LEGACY_CACHE_DIR)
        except ValueError:
            return None
        return str(PROJECT_ROOT / "runtime" / rel)
    parts = p.parts
    if not parts or parts[0] != "cache":
        return None
    return "runtime" if len(parts) == 1 else "runtime/" + "/".join(parts[1:])


def migrate_env_to_runtime() -> bool:
    """Rewrite legacy cache/ paths in the on-disk .env to runtime/ (one-time).

    Idempotent and safe to call on every start:
    - Keys pointing under the old cache/ directory are rewritten to runtime/.
    - Keys pointing at a custom location are left untouched.
    - Keys already pointing at runtime/ are left untouched.

    Skipped entirely when RUNTIME_DIR or the legacy CACHE_DIR env var pins a
    custom runtime location - that is an explicit user choice we don't override.
    Returns True if the file was modified. Call this from process entry points
    (CLI / web server start), never at import time, so tests and library imports
    don't mutate a real .env.
    """
    if os.getenv("RUNTIME_DIR") or os.getenv("CACHE_DIR"):
        return False
    env_file = PROJECT_ROOT / ".env"
    if not env_file.exists():
        return False
    try:
        original = env_file.read_text(encoding="utf-8")
    except OSError:
        return False

    changed = False
    out_lines: list[str] = []
    for line in original.splitlines(keepends=True):
        key, value, _ = split_line(line)
        new_value = _legacy_cache_value_to_runtime(value) if key in _RUNTIME_PATH_ENV_KEYS else None
        if new_value is not None and new_value != value:
            out_lines.append(set_value(line, new_value))
            changed = True
        else:
            out_lines.append(line)

    if not changed:
        return False

    write_env(env_file, "".join(out_lines))
    logging.getLogger(__name__).info("Migrated legacy cache/ paths in .env to runtime/")
    return True


def warn_env_incomplete() -> None:
    """Log a one-line warning when .env is missing keys added in newer versions.

    Compares the on-disk ``.env`` against ``.env.example`` and lists any keys
    present only in the template. Purely informational and never raises - safe
    to call from any process entry point right after ``migrate_env_to_runtime``.
    No-op when either file is absent (a missing ``.env`` is first-time setup).
    """
    missing = missing_keys(PROJECT_ROOT / ".env", PROJECT_ROOT / ".env.example")
    if not missing:
        return
    logging.getLogger(__name__).warning(
        "Your .env is missing %d setting(s) added in a newer version: %s. Open the dashboard Settings tab to import optimized defaults.",
        len(missing),
        ", ".join(missing),
    )


def _strip_inline_comment(val: str | None) -> str | None:
    """A value from the environment, stripped; None when nothing is left or it is only a comment.

    python-dotenv has already taken quotes and inline comments off the
    ``.env`` lines it loads, so a ``#`` still in a value belongs to it
    (``NAME="a # b"`` is ``a # b``). The one comment it hands over as a value
    is ``KEY=# note``, which the app reads as empty (``src.envfile``).
    """
    if val is None:
        return None
    val = val.strip()
    return None if not val or comment_only(val) else val


def _str_to_bool(val: str | None, default: bool = False) -> bool:
    if val is None:
        return default
    val = _strip_inline_comment(val) or ""
    return val.lower() in {"1", "true", "t", "yes", "y", "on"}


def _str_to_float(val: str | None, default: float) -> float:
    try:
        val = _strip_inline_comment(val)
        return float(val) if val is not None else default
    except Exception:
        return default


def _str_to_int(val: str | None, default: int) -> int:
    try:
        val = _strip_inline_comment(val)
        return int(val) if val is not None else default
    except Exception:
        return default


_VALID_NORMALIZATIONS = {"linear", "log", "rank"}


def _parse_session_hours(val: str | None, default: tuple[int, int]) -> tuple[int, int]:
    """Parse a ``"START-END"`` hour window into a ``(start, end)`` pair.

    Both bounds must be integers in ``0..23``; otherwise ``default`` is
    returned. The window is interpreted as half-open ``[start, end)`` and may
    wrap around midnight (e.g. ``"22-4"``).
    """
    val = _strip_inline_comment(val)
    if not val:
        return default
    parts = val.split("-")
    if len(parts) != 2:
        return default
    try:
        start, end = int(parts[0]), int(parts[1])
    except ValueError:
        return default
    if not (0 <= start <= 23 and 0 <= end <= 23):
        return default
    return start, end


SCROBBLER_POLL_MINUTES_DEFAULT = 2
SCROBBLER_POLL_MINUTES_MIN = 1
SCROBBLER_POLL_MINUTES_MAX = 60
SCROBBLER_IDLE_MINUTES_DEFAULT = 10
SCROBBLER_FASTEST = "fastest"
SCROBBLER_IDLE = "idle"


def parse_scrobbler_poll_minutes(val: str | None) -> int:
    """Parse ``SCROBBLER_POLL_MINUTES``, clamped to 1..60 (default 2)."""
    minutes = _str_to_int(val, SCROBBLER_POLL_MINUTES_DEFAULT)
    return max(SCROBBLER_POLL_MINUTES_MIN, min(SCROBBLER_POLL_MINUTES_MAX, minutes))


def parse_scrobbler_idle_minutes(val: str | None, fastest: int) -> int:
    """Parse ``SCROBBLER_IDLE_MINUTES``, clamped to ``fastest``..60 (default 10)."""
    minutes = _str_to_int(val, SCROBBLER_IDLE_MINUTES_DEFAULT)
    return max(fastest, min(SCROBBLER_POLL_MINUTES_MAX, minutes))


def invalid_scrobbler_interval(fastest: str | None, idle: str | None) -> tuple[str, int] | None:
    """Check the two poll intervals as typed: whole minutes, the fastest from MIN to MAX, the idle one from the fastest to MAX.

    Returns the invalid one (``SCROBBLER_FASTEST`` or ``SCROBBLER_IDLE``) with
    the fastest interval in minutes, or None. An empty value is its default.
    """

    def minutes(raw: str | None, default: int) -> int | None:
        text = (raw or "").strip()
        if not text:
            return default
        return int(text) if text.isdigit() else None

    fastest_minutes = minutes(fastest, SCROBBLER_POLL_MINUTES_DEFAULT)
    if fastest_minutes is None or not SCROBBLER_POLL_MINUTES_MIN <= fastest_minutes <= SCROBBLER_POLL_MINUTES_MAX:
        return SCROBBLER_FASTEST, fastest_minutes or 0
    idle_minutes = minutes(idle, max(fastest_minutes, SCROBBLER_IDLE_MINUTES_DEFAULT))
    if idle_minutes is None or not fastest_minutes <= idle_minutes <= SCROBBLER_POLL_MINUTES_MAX:
        return SCROBBLER_IDLE, fastest_minutes
    return None


def _project_path(value: str) -> str:
    """A path from ``.env``, relative ones taken from the project root so that the CLI and the dashboard find the same file."""
    path = Path(value)
    return str(path if path.is_absolute() else PROJECT_ROOT / path)


_VALID_PRIVACY = {"PUBLIC", "UNLISTED", "PRIVATE"}
_BOOLEAN_PRIVACY_TOKENS = {"1", "true", "t", "yes", "y", "on", "0", "false", "f", "no", "n", "off"}


def _parse_privacy(val: str | None, default: str = "PRIVATE") -> str:
    """Parse a privacy value, with backward compat for true/false booleans."""
    if val is None:
        return default
    val = _strip_inline_comment(val) or ""
    upper = val.upper()
    if upper in _VALID_PRIVACY:
        return upper
    # Backward compatibility: treat boolean-truthy as PUBLIC
    if val.lower() in {"1", "true", "t", "yes", "y", "on"}:
        return "PUBLIC"
    if val.lower() in {"0", "false", "f", "no", "n", "off"}:
        return "PRIVATE"
    return default


def _resolve_privacy_setting(
    preferred_var: str,
    legacy_var: str,
    *,
    default: str = "PRIVATE",
    inherit: bool = False,
) -> str | None:
    """Resolve a privacy setting from a preferred and a legacy env var.

    ``preferred_var`` wins when set. ``legacy_var`` is still honoured for
    backward compatibility, but its legacy boolean form (``true``/``false``)
    is deprecated and emits a warning. When ``inherit`` is True and neither
    var is set, returns ``None`` so the caller can fall back to another value.
    """
    preferred = _strip_inline_comment(os.getenv(preferred_var))
    if preferred is not None:
        return _parse_privacy(preferred, default)

    legacy_raw = os.getenv(legacy_var)
    legacy = _strip_inline_comment(legacy_raw)
    if legacy is None:
        return None if inherit else default
    if legacy.lower() in _BOOLEAN_PRIVACY_TOKENS:
        logging.getLogger(__name__).warning(
            "%s is set to a boolean value (%r); this form is deprecated. Use %s=PRIVATE|UNLISTED|PUBLIC instead.",
            legacy_var,
            legacy,
            preferred_var,
        )
    return _parse_privacy(legacy_raw, default)


@dataclass(frozen=True)
class Settings:
    """Application configuration loaded from environment variables."""

    audioscrobbler_user: str = ""
    audioscrobbler_api_key: str = field(default="", repr=False)  # Exclude from repr
    ytm_auth_path: str = str(PROJECT_ROOT / "browser.json")
    playlist_name: str = DEFAULT_PLAYLIST_NAME
    playlist_description: str = ""
    privacy: str = "PRIVATE"
    limit: int = 100
    deduplicate: bool = True
    sleep_between_searches: float = 0.25
    use_anon_search: bool = True
    early_termination_score: float = 0.9
    use_recency_weighting: bool = True
    recency_half_life_hours: float = 48.0
    recency_play_weight: float = 0.7
    recency_min_plays: int = 1
    recency_normalization: str = "linear"
    recency_velocity_weight: float = 0.0
    recency_session_weighting: bool = False
    recency_session_start: int = 9
    recency_session_end: int = 23
    recency_session_timezone: str = "UTC"
    max_raw_scrobbles: int = 2000
    log_level: str = LOG_LEVEL_DEFAULT
    timezone: str = "UTC"
    weekly_enabled: bool = True
    weekly_playlist_prefix: str | None = None
    weekly_privacy_status: str | None = None
    weekly_week_start: str = "MON"
    weekly_timezone: str = "UTC"
    weekly_keep_weeks: int = 2
    api_max_retries: int = 3
    search_max_workers: int = 2
    backfill_passes: int = 3
    source_max_retries: int = 5
    source_max_consecutive_empty: int = 3
    force_ipv4: bool = True
    cache_playlist_file: str = str(RUNTIME_DIR / PLAYLIST_CACHE_NAME)
    cache_search_file: str = str(RUNTIME_DIR / SEARCH_CACHE_NAME)
    cache_overrides_file: str = str(CONFIG_DIR / SEARCH_OVERRIDES_NAME)
    cache_search_ttl_days: int = 30
    cache_notfound_ttl_days: int = 7
    custom_playlists_file: str = str(CONFIG_DIR / CUSTOM_PLAYLISTS_NAME)
    custom_playlists_privacy_status: str | None = None
    tag_cache_file: str = str(RUNTIME_DIR / TAG_CACHE_NAME)
    tag_cache_ttl_days: int = 90
    tag_min_count: int = 10
    tag_overrides_file: str = str(CONFIG_DIR / TAG_OVERRIDES_NAME)
    history_db_enabled: bool = False
    history_db_file: str = str(RUNTIME_DIR / HISTORY_DB_NAME)
    history_max_size_mb: float = 0
    history_retention_days: int = 0
    use_local_history_db: bool = False
    local_history_db_file: str = str(RUNTIME_DIR / LISTEN_HISTORY_DB_NAME)
    local_history_db_max_scrobbles: int = 0
    discovery_rediscover_days: int = 0
    webhook_url: str = ""  # DEPRECATED: legacy generic webhook, use apprise_urls instead
    webhook_events: str = "error"  # DEPRECATED: paired with webhook_url
    webhook_allow_private: bool = False  # DEPRECATED: paired with webhook_url
    apprise_urls: list[str] = field(default_factory=list)
    apprise_events: str = "error"
    audioscrobbler_api_secret: str = field(default="", repr=False)
    audioscrobbler_session_key: str = field(default="", repr=False)
    audioscrobbler_session_user: str = ""
    scrobbler_enabled: bool = False
    scrobbler_dry_run: bool = True
    scrobbler_poll_minutes: int = SCROBBLER_POLL_MINUTES_DEFAULT
    scrobbler_idle_minutes: int = SCROBBLER_IDLE_MINUTES_DEFAULT
    scrobbler_defer_to_realtime: bool = True
    scrobbler_db_file: str = str(RUNTIME_DIR / SCROBBLER_DB_NAME)
    scrobble_source: str = DEFAULT_SOURCE
    listenbrainz_user: str = ""
    listenbrainz_token: str = field(default="", repr=False)
    listenbrainz_token_user: str = ""
    listenbrainz_api_url: str = LISTENBRAINZ_DEFAULT_API_URL
    mbid_cache_file: str = str(RUNTIME_DIR / MBID_CACHE_NAME)

    @property
    def privacy_status(self) -> str:
        """Return YouTube privacy status string."""
        return self.privacy

    @property
    def source_user(self) -> str:
        """The account the active listen source reads."""
        return self.listenbrainz_user if self.scrobble_source == SOURCE_LISTENBRAINZ else self.audioscrobbler_user

    @staticmethod
    def from_env() -> "Settings":
        """Load settings from environment variables.

        Re-reads .env with override=True so edits made via the web UI take
        effect without restarting the server (long-running processes like
        gunicorn keep os.environ from their initial load otherwise). What is
        not set, or can't be read, is the field's default.
        """
        load_dotenv(PROJECT_ROOT / ".env", override=True)
        default = Settings()
        audioscrobbler_user = _env_text("AUDIOSCROBBLER_USER", default.audioscrobbler_user)
        audioscrobbler_api_key = _env_text("AUDIOSCROBBLER_API_KEY", default.audioscrobbler_api_key)
        listenbrainz_user = _env_text("LISTENBRAINZ_USER", default.listenbrainz_user)
        scrobble_source = resolve_source(
            os.getenv("SCROBBLE_SOURCE"),
            audioscrobbler_user=audioscrobbler_user,
            audioscrobbler_api_key=audioscrobbler_api_key,
            listenbrainz_user=listenbrainz_user,
        )
        missing = missing_source_settings(
            scrobble_source,
            audioscrobbler_user=audioscrobbler_user,
            audioscrobbler_api_key=audioscrobbler_api_key,
            listenbrainz_user=listenbrainz_user,
        )
        if missing:
            raise RuntimeError(f"{' and '.join(missing)} must be set in environment or .env for SCROBBLE_SOURCE={scrobble_source}")

        # Switches and numbers: the variable is the field's name in capitals.
        values: dict[str, Any] = {
            f.name: _SCALAR_PARSERS[f.type](_getenv(f.name.upper()), f.default) for f in fields(Settings) if f.type in _SCALAR_PARSERS
        }
        if not 0.0 <= values["recency_play_weight"] <= 1.0:
            values["recency_play_weight"] = default.recency_play_weight
        values["recency_min_plays"] = max(values["recency_min_plays"], 1)
        if not 0.0 <= values["recency_velocity_weight"] <= 1.0:
            values["recency_velocity_weight"] = default.recency_velocity_weight
        values["recency_session_start"], values["recency_session_end"] = _parse_session_hours(
            os.getenv("RECENCY_SESSION_HOURS"), (default.recency_session_start, default.recency_session_end)
        )
        if values["max_raw_scrobbles"] == 0:
            values["max_raw_scrobbles"] = 999999  # Effectively unlimited
        values["discovery_rediscover_days"] = max(values["discovery_rediscover_days"], 0)
        values["scrobbler_poll_minutes"] = parse_scrobbler_poll_minutes(os.getenv("SCROBBLER_POLL_MINUTES"))
        values["scrobbler_idle_minutes"] = parse_scrobbler_idle_minutes(os.getenv("SCROBBLER_IDLE_MINUTES"), values["scrobbler_poll_minutes"])

        ytm_auth_path = _project_path(os.getenv("YTM_AUTH_PATH", default.ytm_auth_path))
        playlist_name = os.getenv("PLAYLIST_NAME", default.playlist_name)
        playlist_description = _env_text("PLAYLIST_DESCRIPTION", default.playlist_description)
        privacy = _resolve_privacy_setting("PLAYLIST_PRIVACY", "MAKE_PUBLIC", default=default.privacy) or default.privacy

        recency_normalization = _env_text("RECENCY_NORMALIZATION", default.recency_normalization).lower()
        if recency_normalization not in _VALID_NORMALIZATIONS:
            recency_normalization = default.recency_normalization
        timezone = _env_text("TIMEZONE", default.timezone)
        recency_session_timezone = (
            _strip_inline_comment(os.getenv("RECENCY_SESSION_TIMEZONE")) or _strip_inline_comment(os.getenv("WEEKLY_TIMEZONE")) or timezone
        ).strip()

        log_level = _env_text("LOG_LEVEL", default.log_level).upper()
        if log_level not in {"CRITICAL", "ERROR", "WARNING", "INFO", "DEBUG"}:
            log_level = default.log_level

        weekly_playlist_prefix = _strip_inline_comment(os.getenv("WEEKLY_PLAYLIST_PREFIX"))

        weekly_privacy_status = _resolve_privacy_setting("WEEKLY_PLAYLIST_PRIVACY", "WEEKLY_MAKE_PUBLIC", default="PRIVATE", inherit=True)

        weekly_week_start = _env_text("WEEKLY_WEEK_START", default.weekly_week_start)
        weekly_timezone = _strip_inline_comment(os.getenv("WEEKLY_TIMEZONE")) or timezone

        cache_playlist_file = _runtime_file("CACHE_PLAYLIST_FILE", default.cache_playlist_file)
        cache_search_file = _runtime_file("CACHE_SEARCH_FILE", default.cache_search_file)
        cache_overrides_file = os.getenv("CACHE_OVERRIDES_FILE", default.cache_overrides_file)

        custom_playlists_file = os.getenv("CUSTOM_PLAYLISTS_FILE", default.custom_playlists_file)
        custom_playlists_privacy_env = _strip_inline_comment(os.getenv("CUSTOM_PLAYLISTS_PRIVACY"))
        custom_playlists_privacy_status: str | None = None
        if custom_playlists_privacy_env is not None:
            custom_playlists_privacy_status = _parse_privacy(custom_playlists_privacy_env, "PRIVATE")
        tag_cache_file = _runtime_file("TAG_CACHE_FILE", default.tag_cache_file)
        tag_overrides_file = os.getenv("TAG_OVERRIDES_FILE", default.tag_overrides_file)
        history_db_file = _runtime_file("HISTORY_DB_FILE", default.history_db_file)
        local_history_db_file = _runtime_file("LOCAL_HISTORY_DB_FILE", default.local_history_db_file)
        webhook_url = _env_text("WEBHOOK_URL", default.webhook_url)
        webhook_events = _env_text("WEBHOOK_EVENTS", default.webhook_events).lower()
        if webhook_events not in {"all", "error"}:
            webhook_events = default.webhook_events
        apprise_urls = parse_apprise_urls(_strip_inline_comment(os.getenv("APPRISE_URLS")) or "")
        apprise_events = _env_text("APPRISE_EVENTS", default.apprise_events).lower()
        if apprise_events not in {"all", "error"}:
            apprise_events = default.apprise_events
        audioscrobbler_api_secret = _env_text("AUDIOSCROBBLER_API_SECRET", default.audioscrobbler_api_secret)
        audioscrobbler_session_key = _env_text("AUDIOSCROBBLER_SESSION_KEY", default.audioscrobbler_session_key)
        audioscrobbler_session_user = _env_text("AUDIOSCROBBLER_SESSION_USER", default.audioscrobbler_session_user)
        scrobbler_db_file = _runtime_file("SCROBBLER_DB_FILE", default.scrobbler_db_file)
        listenbrainz_token = _env_text("LISTENBRAINZ_TOKEN", default.listenbrainz_token)
        listenbrainz_token_user = _env_text("LISTENBRAINZ_TOKEN_USER", default.listenbrainz_token_user)
        listenbrainz_api_url = (_strip_inline_comment(os.getenv("LISTENBRAINZ_API_URL")) or "").strip().rstrip("/") or LISTENBRAINZ_DEFAULT_API_URL
        mbid_cache_file = _runtime_file("MBID_CACHE_FILE", default.mbid_cache_file)

        return Settings(
            **values,
            audioscrobbler_user=audioscrobbler_user,
            audioscrobbler_api_key=audioscrobbler_api_key,
            ytm_auth_path=ytm_auth_path,
            playlist_name=playlist_name,
            playlist_description=playlist_description,
            privacy=privacy,
            recency_normalization=recency_normalization,
            recency_session_timezone=recency_session_timezone,
            timezone=timezone,
            log_level=log_level,
            weekly_playlist_prefix=weekly_playlist_prefix,
            weekly_privacy_status=weekly_privacy_status,
            weekly_week_start=weekly_week_start,
            weekly_timezone=weekly_timezone,
            cache_playlist_file=cache_playlist_file,
            cache_search_file=cache_search_file,
            cache_overrides_file=cache_overrides_file,
            custom_playlists_file=custom_playlists_file,
            custom_playlists_privacy_status=custom_playlists_privacy_status,
            tag_cache_file=tag_cache_file,
            tag_overrides_file=tag_overrides_file,
            history_db_file=history_db_file,
            local_history_db_file=local_history_db_file,
            webhook_url=webhook_url,
            webhook_events=webhook_events,
            apprise_urls=apprise_urls,
            apprise_events=apprise_events,
            audioscrobbler_api_secret=audioscrobbler_api_secret,
            audioscrobbler_session_key=audioscrobbler_session_key,
            audioscrobbler_session_user=audioscrobbler_session_user,
            scrobbler_db_file=scrobbler_db_file,
            scrobble_source=scrobble_source,
            listenbrainz_user=listenbrainz_user,
            listenbrainz_token=listenbrainz_token,
            listenbrainz_token_user=listenbrainz_token_user,
            listenbrainz_api_url=listenbrainz_api_url,
            mbid_cache_file=mbid_cache_file,
        )


# How ``Settings.from_env`` reads a switch or a number (the field's type) from its variable.
_SCALAR_PARSERS: dict[object, Callable[[str | None, Any], Any]] = {bool: _str_to_bool, int: _str_to_int, float: _str_to_float}


_VALID_FILTER_SORTS = ("plays", "recent", "stale", "first_seen", "random")

_VALID_FILTER_TEMPLATES = (
    "custom",
    "top_tracks_7d",
    "top_tracks_30d",
    "top_tracks_90d",
    "forgotten_favorites",
    "not_played_6mo",
    "active_artists",
    "rediscovered_artists",
    "new_to_me",
    "seasonal",
)


@dataclass(frozen=True)
class PlaylistFilterSpec:
    """Composable, reusable filter primitives for template ("filter") playlists.

    Every field is optional and independently combinable; a value of ``0`` (or an
    empty tuple) means "ignore this dimension". Templates are just pre-filled
    instances of this spec, so new playlist ideas rarely need new code: only a
    new preset. All ``*_days`` windows are measured against "now" at sync time.
    """

    min_plays: int = 0
    max_plays: int = 0
    played_within_days: int = 0
    not_played_within_days: int = 0
    first_played_within_days: int = 0
    first_played_before_days: int = 0
    months: tuple[int, ...] = ()
    per_artist_limit: int = 0
    sort: str = "plays"


def _parse_filter_spec(raw: object) -> PlaylistFilterSpec:
    """Parse a raw ``filters`` mapping into a validated ``PlaylistFilterSpec``."""
    if not isinstance(raw, dict):
        return PlaylistFilterSpec()

    def _int(key: str) -> int:
        value = raw.get(key, 0)
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            return 0
        return value

    raw_months = raw.get("months", [])
    months = tuple(sorted({m for m in raw_months if isinstance(m, int) and 1 <= m <= 12})) if isinstance(raw_months, list) else ()

    sort = raw.get("sort", "plays")
    if sort not in _VALID_FILTER_SORTS:
        sort = "plays"

    return PlaylistFilterSpec(
        min_plays=_int("min_plays"),
        max_plays=_int("max_plays"),
        played_within_days=_int("played_within_days"),
        not_played_within_days=_int("not_played_within_days"),
        first_played_within_days=_int("first_played_within_days"),
        first_played_before_days=_int("first_played_before_days"),
        months=months,
        per_artist_limit=_int("per_artist_limit"),
        sort=sort,
    )


@dataclass(frozen=True)
class CustomPlaylistConfig:
    """Configuration for a single custom playlist (tag-, artist-, discovery- or filter-based)."""

    name: str
    tags: tuple[str, ...] = ()
    artists: tuple[str, ...] = ()
    kind: str = "tags"
    match: str = "any"
    limit: int = 50
    blacklist: frozenset[str] = frozenset()
    blacklist_artists: frozenset[str] = frozenset()
    backfill: bool = True
    auto_sync: bool = True
    description: str = ""
    privacy: str | None = None
    discovery_seed: str = "artists"
    discovery_seed_auto: bool = True
    discovery_seed_artists: tuple[str, ...] = ()
    discovery_seed_tracks: tuple[tuple[str, str], ...] = ()
    discovery_exclude_scrobbled: bool = True
    filter_template: str = "custom"
    filters: PlaylistFilterSpec = PlaylistFilterSpec()


def load_custom_playlists(path: str) -> list[CustomPlaylistConfig]:
    """Load custom playlist configurations."""
    config_path = Path(path)
    if not config_path.exists():
        return []

    try:
        with config_path.open() as f:
            data = json.load(f)
    except (json.JSONDecodeError, OSError) as e:
        log = logging.getLogger(__name__)
        log.warning("Failed to load custom playlists from %s: %s", path, e)
        return []

    playlists = data.get("playlists", [])
    configs: list[CustomPlaylistConfig] = []

    for entry in playlists:
        name = entry.get("name")
        kind = entry.get("kind", "tags")
        if kind not in ("tags", "artists", "discovery", "filter"):
            kind = "tags"

        raw_artists = entry.get("artists", [])
        artists = tuple(a.lower() for a in raw_artists if isinstance(a, str) and a.strip())

        tags = entry.get("tags")
        if not name or (kind == "tags" and not tags) or (kind == "artists" and not artists):
            continue

        match = entry.get("match", "any")
        if match not in ("any", "all"):
            match = "any"

        raw_blacklist = entry.get("blacklist", [])
        blacklist = frozenset(k.lower() for k in raw_blacklist if isinstance(k, str))

        raw_blacklist_artists = entry.get("blacklist_artists", [])
        blacklist_artists = frozenset(k.lower() for k in raw_blacklist_artists if isinstance(k, str))

        backfill = entry.get("backfill", True)
        if not isinstance(backfill, bool):
            backfill = True

        auto_sync = entry.get("auto_sync", True)
        if not isinstance(auto_sync, bool):
            auto_sync = True

        description = entry.get("description", "")
        if not isinstance(description, str):
            description = ""

        raw_privacy = entry.get("privacy")
        privacy: str | None = None
        if isinstance(raw_privacy, str) and raw_privacy.strip().upper() in _VALID_PRIVACY:
            privacy = raw_privacy.strip().upper()

        discovery_seed = entry.get("discovery_seed", "artists")
        if discovery_seed not in ("artists", "tracks"):
            discovery_seed = "artists"

        discovery_seed_auto = entry.get("discovery_seed_auto", True)
        if not isinstance(discovery_seed_auto, bool):
            discovery_seed_auto = True

        raw_seed_artists = entry.get("discovery_seed_artists", [])
        discovery_seed_artists = tuple(a.strip() for a in raw_seed_artists if isinstance(a, str) and a.strip())

        raw_seed_tracks = entry.get("discovery_seed_tracks", [])
        seed_tracks: list[tuple[str, str]] = []
        for item in raw_seed_tracks:
            if isinstance(item, dict):
                artist = str(item.get("artist", "")).strip()
                track = str(item.get("track", "")).strip()
                if artist and track:
                    seed_tracks.append((artist, track))
        discovery_seed_tracks = tuple(seed_tracks)

        discovery_exclude_scrobbled = entry.get("discovery_exclude_scrobbled", True)
        if not isinstance(discovery_exclude_scrobbled, bool):
            discovery_exclude_scrobbled = True

        filter_template = entry.get("filter_template", "custom")
        if filter_template not in _VALID_FILTER_TEMPLATES:
            filter_template = "custom"

        filters = _parse_filter_spec(entry.get("filters"))

        configs.append(
            CustomPlaylistConfig(
                name=name,
                tags=tuple(t.lower() for t in tags) if tags else (),
                artists=artists,
                kind=kind,
                match=match,
                limit=entry.get("limit", 50),
                blacklist=blacklist,
                blacklist_artists=blacklist_artists,
                backfill=backfill,
                auto_sync=auto_sync,
                description=description,
                privacy=privacy,
                discovery_seed=discovery_seed,
                discovery_seed_auto=discovery_seed_auto,
                discovery_seed_artists=discovery_seed_artists,
                discovery_seed_tracks=discovery_seed_tracks,
                discovery_exclude_scrobbled=discovery_exclude_scrobbled,
                filter_template=filter_template,
                filters=filters,
            )
        )

    return configs


def configure_logging(level: str) -> None:
    """Configure logging."""
    logging.basicConfig(
        level=getattr(logging, level, logging.INFO),
        format="%(levelname)s: %(message)s",
    )
