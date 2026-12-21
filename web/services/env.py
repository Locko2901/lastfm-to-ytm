"""Environment file parsing and updating."""

from __future__ import annotations

import dataclasses
from collections.abc import Iterable

from flask_babel import gettext as _

from src.config import LOG_LEVEL_DEFAULT, PROJECT_ROOT, RUNTIME_DIR, Settings
from src.envfile import add_line, backup_env, format_value, missing_keys, read_env, set_value, split_line, write_env

ENV_FILE = PROJECT_ROOT / ".env"
ENV_EXAMPLE_FILE = PROJECT_ROOT / ".env.example"
BROWSER_JSON_FILE = PROJECT_ROOT / "browser.json"

_PRESERVED_HEADER = "# ---- Custom / unrecognised settings (preserved) ----"

# The switches the app reads outside ``Settings``, with their defaults: the dashboard reads
# ``DISPLAY_TIPS`` and hands ``NOW_PLAYING_ENABLED`` and ``USE_24_HOUR_CLOCK`` to the browser with the
# page; the scheduler reads ``AUTO_SYNC_ENABLED`` and ``AUTO_TAG_SYNC_ENABLED``.
DASHBOARD_SWITCH_DEFAULTS = {"DISPLAY_TIPS": True, "NOW_PLAYING_ENABLED": True, "USE_24_HOUR_CLOCK": True}
SCHEDULER_SWITCH_DEFAULTS = {"AUTO_SYNC_ENABLED": False, "AUTO_TAG_SYNC_ENABLED": False}

# Every switch's default: a switch with a ``Settings`` field has that field's default.
SWITCH_DEFAULTS: dict[str, bool] = {
    **{field.name.upper(): field.default for field in dataclasses.fields(Settings) if isinstance(field.default, bool)},
    **DASHBOARD_SWITCH_DEFAULTS,
    **SCHEDULER_SWITCH_DEFAULTS,
}


# What the app uses when .env leaves one of these out or empty, for a control that has no empty
# choice: Settings would show its first option instead (DEBUG for the log level).
VALUE_DEFAULTS = {"LOG_LEVEL": LOG_LEVEL_DEFAULT}


def missing_setting_value(key: str) -> str:
    """The value a key missing from ``.env`` stands for: the switch's default, the app's default value, else empty."""
    default = SWITCH_DEFAULTS.get(key)
    if default is None:
        return VALUE_DEFAULTS.get(key, "")
    return "true" if default else "false"


def shown_setting_value(key: str, raw: str | None) -> str:
    """The value Settings shows for ``key``: what the app uses when .env leaves it out or empty."""
    value = raw if raw is not None else missing_setting_value(key)
    if key in VALUE_DEFAULTS:
        return value.strip().upper() or VALUE_DEFAULTS[key]
    return value


PRIVACY_SETTINGS = {
    "MAKE_PUBLIC",
    "WEEKLY_MAKE_PUBLIC",
    "CUSTOM_PLAYLISTS_PRIVACY",
}

# Why a saved change waits for a restart: what a running process took from .env at its start and
# keeps. FRESH: every consumer reads the setting again, so a save applies with no restart. The syncs
# run as subprocesses that start with ``Settings.from_env()``, and the server reads .env again per
# request and per scheduler job; a save rebuilds the scrobbler's job, the automated sync's job and the
# history databases. No setting waits for a restart today; one that will gets its reason here.
FRESH = ""

# Every setting the dashboard can save: the docs page that describes it, and why a change waits for a
# restart. The setting's anchor on its page is made from the key (``docs_anchor``), so a link stays
# when the setting's name changes; Settings links each setting's tip to it. The server answers a save
# with the settings that wait (``restart_needed``) and the Settings page shows its restart banner from
# that answer, so the two can't drift apart. ``tests/test_settings_restart.py`` fails when the
# Settings form has a setting that is missing here. The other tables below are made from this one.
SETTINGS_REGISTRY: dict[str, tuple[str, str]] = {
    "SCROBBLE_SOURCE": ("configuration", FRESH),
    "LISTENBRAINZ_USER": ("configuration", FRESH),
    "AUDIOSCROBBLER_USER": ("configuration", FRESH),
    "AUDIOSCROBBLER_API_KEY": ("configuration", FRESH),
    "AUDIOSCROBBLER_API_SECRET": ("configuration", FRESH),
    "PLAYLIST_NAME": ("configuration", FRESH),
    "PLAYLIST_DESCRIPTION": ("configuration", FRESH),
    "MAKE_PUBLIC": ("configuration", FRESH),
    "LIMIT": ("configuration", FRESH),
    "DEDUPLICATE": ("configuration", FRESH),
    "USE_RECENCY_WEIGHTING": ("configuration", FRESH),
    "RECENCY_HALF_LIFE_HOURS": ("configuration", FRESH),
    "RECENCY_PLAY_WEIGHT": ("configuration", FRESH),
    "RECENCY_MIN_PLAYS": ("configuration", FRESH),
    "RECENCY_NORMALIZATION": ("configuration", FRESH),
    "RECENCY_VELOCITY_WEIGHT": ("configuration", FRESH),
    "RECENCY_SESSION_WEIGHTING": ("configuration", FRESH),
    "RECENCY_SESSION_HOURS": ("configuration", FRESH),
    "RECENCY_SESSION_TIMEZONE": ("configuration", FRESH),
    "TIMEZONE": ("configuration", FRESH),
    "WEEKLY_ENABLED": ("configuration", FRESH),
    "WEEKLY_WEEK_START": ("configuration", FRESH),
    "WEEKLY_TIMEZONE": ("configuration", FRESH),
    "WEEKLY_KEEP_WEEKS": ("configuration", FRESH),
    "WEEKLY_PLAYLIST_PREFIX": ("configuration", FRESH),
    "WEEKLY_MAKE_PUBLIC": ("configuration", FRESH),
    "USE_ANON_SEARCH": ("configuration", FRESH),
    "EARLY_TERMINATION_SCORE": ("configuration", FRESH),
    "SLEEP_BETWEEN_SEARCHES": ("configuration", FRESH),
    "SEARCH_MAX_WORKERS": ("configuration", FRESH),
    "MAX_RAW_SCROBBLES": ("configuration", FRESH),
    "BACKFILL_PASSES": ("configuration", FRESH),
    "CACHE_SEARCH_TTL_DAYS": ("configuration", FRESH),
    "CACHE_NOTFOUND_TTL_DAYS": ("configuration", FRESH),
    "API_MAX_RETRIES": ("configuration", FRESH),
    "SOURCE_MAX_RETRIES": ("configuration", FRESH),
    "SOURCE_MAX_CONSECUTIVE_EMPTY": ("configuration", FRESH),
    "FORCE_IPV4": ("configuration", FRESH),
    "LOG_LEVEL": ("configuration", FRESH),
    "AUTO_SYNC_ENABLED": ("dashboard", FRESH),
    "AUTO_SYNC_TYPE": ("dashboard", FRESH),
    "AUTO_SYNC_INTERVAL_HOURS": ("dashboard", FRESH),
    "AUTO_SYNC_START_TIME": ("dashboard", FRESH),
    "AUTO_SYNC_CRON": ("dashboard", FRESH),
    "AUTO_TAG_SYNC_ENABLED": ("dashboard", FRESH),
    "AUTO_TAG_SYNC_FREQUENCY": ("dashboard", FRESH),
    "USE_24_HOUR_CLOCK": ("configuration", FRESH),
    "DATE_FORMAT": ("configuration", FRESH),
    "NOW_PLAYING_ENABLED": ("configuration", FRESH),
    "NOW_PLAYING_INTERVAL": ("configuration", FRESH),
    "DISPLAY_TIPS": ("configuration", FRESH),
    "CUSTOM_PLAYLISTS_PRIVACY": ("tag-playlists", FRESH),
    "TAG_CACHE_TTL_DAYS": ("tag-playlists", FRESH),
    "TAG_MIN_COUNT": ("tag-playlists", FRESH),
    "HISTORY_DB_ENABLED": ("history", FRESH),
    "HISTORY_MAX_SIZE_MB": ("history", FRESH),
    "HISTORY_RETENTION_DAYS": ("history", FRESH),
    "USE_LOCAL_HISTORY_DB": ("local-history", FRESH),
    "DISCOVERY_REDISCOVER_DAYS": ("tag-playlists", FRESH),
    "WEBHOOK_URL": ("webhooks", FRESH),
    "WEBHOOK_EVENTS": ("webhooks", FRESH),
    "WEBHOOK_ALLOW_PRIVATE": ("webhooks", FRESH),
    "APPRISE_URLS": ("webhooks", FRESH),
    "APPRISE_EVENTS": ("webhooks", FRESH),
    "SCROBBLER_ENABLED": ("scrobbler", FRESH),
    "SCROBBLER_DRY_RUN": ("scrobbler", FRESH),
    "SCROBBLER_POLL_MINUTES": ("scrobbler", FRESH),
    "SCROBBLER_IDLE_MINUTES": ("scrobbler", FRESH),
    "SCROBBLER_DEFER_TO_REALTIME": ("scrobbler", FRESH),
}

ALL_SETTINGS = list(SETTINGS_REGISTRY)
SETTINGS_RESTART: dict[str, str] = {key: restart for key, (_page, restart) in SETTINGS_REGISTRY.items()}
SETTINGS_DOCS: dict[str, str] = {key: page for key, (page, _restart) in SETTINGS_REGISTRY.items()}
SCROBBLER_SETTINGS = {key for key, page in SETTINGS_DOCS.items() if page == "scrobbler"}
# The automated sync's schedule: a save puts the running scheduler on it (``apply_saved_schedule``).
SYNC_SCHEDULE_SETTINGS = {key for key in SETTINGS_REGISTRY if key.startswith("AUTO_SYNC_")}
BOOL_SETTINGS = {key for key in SETTINGS_REGISTRY if key in SWITCH_DEFAULTS}


def docs_anchor(key: str) -> str:
    """An anchor in the docs, from a key: ``RECENCY_PLAY_WEIGHT`` is ``recency-play-weight``, ``filters.min_plays`` ``filters-min-plays``."""
    return key.lower().replace(".", "-").replace("_", "-")


def setting_docs(key: str) -> str:
    """``<page>#<anchor>`` of a setting's entry in the docs (what a tip's "More in the docs" links to)."""
    return f"{SETTINGS_DOCS[key]}#{docs_anchor(key)}"


def playlist_docs(field: str) -> str:
    """``<page>#<anchor>`` of a custom playlist's field (its key in custom_playlists.json) in the docs."""
    return f"tag-playlists#playlist-{docs_anchor(field)}"


def restart_needed(keys: Iterable[str]) -> list[str]:
    """The saved settings among ``keys`` that take effect only after a restart."""
    return [key for key in keys if SETTINGS_RESTART.get(key)]


def parse_env_file() -> dict[str, str]:
    """Parse .env file into key-value pairs."""
    return read_env(ENV_FILE)


def parse_env_example() -> dict[str, str]:
    """Parse .env.example into key-value pairs (insertion order = template order)."""
    return read_env(ENV_EXAMPLE_FILE)


def update_env_file(updates: dict[str, str]) -> None:
    """Update the .env file with new values, preserving comments and structure."""
    lines = ENV_FILE.read_text(encoding="utf-8").splitlines(keepends=True) if ENV_FILE.exists() else []
    updated_keys = set()
    new_lines = []

    for line in lines:
        key = split_line(line)[0]
        if key in updates:
            new_lines.append(set_value(line, updates[key]))
            updated_keys.add(key)
            continue
        new_lines.append(line)

    for key, value in updates.items():
        if key not in updated_keys:
            add_line(new_lines, f"{key}={format_value(value)}\n")

    write_env(ENV_FILE, "".join(new_lines))


def check_env_completeness() -> dict[str, object]:
    """Report which ``.env.example`` keys are missing from the current ``.env``.

    Returns a dict with ``env_present``, ``example_present``, the ordered list
    of ``missing_keys`` (present in the example but not in ``.env``) and its
    ``missing_count``. Returns an empty missing list when either file is absent
    (a missing ``.env`` means first-time setup, handled separately; a missing
    ``.env.example`` is surfaced via ``example_present`` so callers can prompt
    the user to re-download it).
    """
    missing = missing_keys(ENV_FILE, ENV_EXAMPLE_FILE)
    return {
        "env_present": ENV_FILE.exists(),
        "example_present": ENV_EXAMPLE_FILE.exists(),
        "missing_keys": missing,
        "missing_count": len(missing),
    }


def reconcile_env_file() -> dict[str, object]:
    """Regenerate ``.env`` from the ``.env.example`` template, backing up first.

    The rewritten file follows the example's ordering and inline comments while
    keeping every existing user value. Missing keys are inserted in their
    correct position using the example's default value. Keys present in ``.env``
    but not in the example (custom/deprecated) are preserved at the end under a
    dedicated header - nothing is ever deleted. A timestamped backup of the
    existing ``.env`` is always created before writing.

    Returns a dict with ``imported`` (keys added from the example),
    ``preserved_unknown`` (custom keys kept) and ``backup`` (backup filename or
    ``None`` when there was no pre-existing ``.env``).

    Raises ``FileNotFoundError`` when ``.env.example`` is missing.
    """
    if not ENV_EXAMPLE_FILE.exists():
        raise FileNotFoundError(str(ENV_EXAMPLE_FILE))

    current_values = parse_env_file()
    example_keys: set[str] = set()
    imported: list[str] = []
    out_lines: list[str] = []

    for raw in ENV_EXAMPLE_FILE.read_text(encoding="utf-8").splitlines():
        key, example_value, comment = split_line(raw)
        if not key:
            out_lines.append(raw)
            continue
        example_keys.add(key)
        if key in current_values:
            value = current_values[key]
        else:
            value = example_value
            imported.append(key)
        out_lines.append(f"{key}={format_value(value)}{comment}")

    preserved = [key for key in current_values if key not in example_keys]
    if preserved:
        out_lines.append("")
        out_lines.append(_PRESERVED_HEADER)
        out_lines.extend(f"{key}={format_value(current_values[key])}" for key in preserved)

    new_content = "\n".join(out_lines).rstrip("\n") + "\n"

    backup_name = _backup_env_file()

    write_env(ENV_FILE, new_content)

    return {
        "imported": imported,
        "preserved_unknown": preserved,
        "backup": backup_name,
    }


def _backup_env_file() -> str | None:
    """Copy the current ``.env`` to a timestamped backup, returning its path.

    The copy is ``backup_env``'s (``runtime/backups/``, else next to
    ``.env``). Returns a path relative to the project root when possible, or
    ``None`` when there is no ``.env`` to back up or it could not be copied.
    """
    if not ENV_FILE.exists():
        return None
    try:
        dest = backup_env(ENV_FILE, RUNTIME_DIR, ".env.bak")
    except OSError:
        return None
    try:
        return str(dest.relative_to(PROJECT_ROOT))
    except ValueError:
        return str(dest)


def _resolve_example_ref() -> str:
    """Resolve the GitHub ref to fetch ``.env.example`` from for this build.

    Stable channel &rarr; the release tag (``vX.Y.Z``); otherwise the exact
    build commit SHA when known, falling back to the default branch.
    """
    from src.sources.http import read_version

    from . import update_check as uc

    if uc._read_channel() == "stable":
        version = read_version()
        if version:
            return "v" + version.strip().lstrip("vV")
    sha = uc._read_commit_sha()
    if sha:
        return sha
    return uc._DEFAULT_BRANCH


def example_download_info() -> dict[str, str]:
    """Return GitHub URLs to (re)download ``.env.example`` for this build."""
    from . import update_check as uc

    ref = _resolve_example_ref()
    return {
        "ref": ref,
        "raw_url": f"https://raw.githubusercontent.com/{uc.REPO}/{ref}/.env.example",
        "blob_url": f"https://github.com/{uc.REPO}/blob/{ref}/.env.example",
    }


def download_example_from_github() -> dict[str, object]:
    """Download ``.env.example`` from GitHub for this build's ref and save it.

    Tries the version/commit-pinned ref first, then the default branch. Only
    writes content that looks like a valid dotenv template (size-capped and
    containing a known key) to avoid persisting an error page.
    """
    import requests

    from . import update_check as uc

    info = example_download_info()
    urls = [info["raw_url"]]
    fallback = f"https://raw.githubusercontent.com/{uc.REPO}/{uc._DEFAULT_BRANCH}/.env.example"
    if fallback not in urls:
        urls.append(fallback)

    last_error = ""
    for url in urls:
        try:
            resp = requests.get(url, timeout=uc.HTTP_TIMEOUT)
        except requests.RequestException as exc:
            last_error = str(exc)
            continue
        if resp.status_code != 200:
            last_error = f"HTTP {resp.status_code}"
            continue
        text = resp.text
        if len(text) > 262_144 or "AUDIOSCROBBLER_USER" not in text:
            last_error = _("unexpected content")
            continue
        try:
            ENV_EXAMPLE_FILE.write_text(text, encoding="utf-8")
        except OSError as exc:
            return {"ok": False, "error": str(exc), "url": url}
        return {"ok": True, "url": url, "ref": info["ref"]}

    return {"ok": False, "error": last_error or _("download failed"), "url": info["raw_url"]}
