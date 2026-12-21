"""Observability helpers: failure logs, run logs, history DB recording, webhooks."""

from .failure_log import clear_failure_log, save_dry_run_preview, save_failure_log, save_run_log
from .history_recording import (
    clip_error,
    finish_history_sync,
    get_history_db,
    history_sync_id,
    record_near_misses_to_history,
    record_sync_error,
    record_tracks_to_history,
    sync_trigger,
)
from .http_status import describe_sync_error, extract_http_status, is_rate_limited, is_retryable
from .webhooks import fire_webhook

__all__ = [
    "clear_failure_log",
    "clip_error",
    "describe_sync_error",
    "extract_http_status",
    "finish_history_sync",
    "fire_webhook",
    "get_history_db",
    "history_sync_id",
    "is_rate_limited",
    "is_retryable",
    "record_near_misses_to_history",
    "record_sync_error",
    "record_tracks_to_history",
    "save_dry_run_preview",
    "save_failure_log",
    "save_run_log",
    "sync_trigger",
]
