"""Persistent failure / run-log files consumed by the web dashboard."""

import json
import logging
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

from ..config import CACHE_DIR, DRY_RUN_PREVIEW_NAME, FAILURE_LOG_NAME, RUN_LOG_NAME
from .http_status import extract_http_status

log = logging.getLogger(__name__)


def save_run_log(mappings: list[dict[str, Any]]) -> None:
    """Save the run log for the web dashboard."""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    log_file = CACHE_DIR / RUN_LOG_NAME
    data = {
        "timestamp": datetime.now(UTC).isoformat(),
        "total": len(mappings),
        "mappings": mappings,
    }
    with log_file.open("w") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    log.info("Saved run log with %d mappings to %s", len(mappings), log_file)


def _hint(error_message: str) -> str | None:
    """What to try for a known failure: an expired login, rate limiting, or access denied (by HTTP status or wording)."""
    status = extract_http_status(error_message)
    error_lower = error_message.lower()
    if status == 401 or "unauthorized" in error_lower:
        return "Authentication expired. Try regenerating YouTube Music auth or check your listen source settings."
    if status == 429 or "rate limit" in error_lower:
        return "Rate limited by YouTube Music. Wait a few minutes before trying again."
    if status == 403 or "forbidden" in error_lower:
        return "Access denied. You may need to regenerate YouTube Music auth, or you've been rate-limited."
    return None


def save_failure_log(
    error_message: str,
    traceback_str: str | None = None,
    *,
    sync_type: str = "main",
    extra: Mapping[str, Any] | None = None,
) -> None:
    """Save the failure log the dashboard shows, with a hint for known failures and ``extra`` fields.

    A log that can't be written is only a warning: it never fails the run.
    """
    log_file = CACHE_DIR / FAILURE_LOG_NAME
    data = {
        "timestamp": datetime.now(UTC).isoformat(),
        "error": error_message,
        "traceback": traceback_str,
        "hint": _hint(error_message),
        "sync_type": sync_type,
        **(extra or {}),
    }
    try:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        with log_file.open("w") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
    except Exception as e:
        log.warning("Could not write the failure log %s: %s", log_file, e)
        return
    log.info("Saved failure log to %s", log_file)


def clear_failure_log() -> None:
    """Clear the failure log."""
    log_file = CACHE_DIR / FAILURE_LOG_NAME
    if log_file.exists():
        log_file.unlink()
        log.debug("Cleared failure log")


def save_dry_run_preview(playlists: list[dict[str, Any]], *, kind: str = "main") -> None:
    """Save the latest dry-run sync preview for the web dashboard.

    Args:
        playlists: One preview dict per playlist (see ``build_sync_preview``).
        kind: The sync kind that produced the preview (``"main"`` or ``"custom"``).
    """
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    preview_file = CACHE_DIR / DRY_RUN_PREVIEW_NAME
    data = {
        "timestamp": datetime.now(UTC).isoformat(),
        "kind": kind,
        "playlists": playlists,
    }
    with preview_file.open("w") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    log.info("Saved dry-run preview (%s) with %d playlist(s) to %s", kind, len(playlists), preview_file)
