"""Unified Server-Sent Events stream for dashboard state changes."""

from __future__ import annotations

import logging
import queue
import time
from collections.abc import Iterator
from typing import Any

from flask import Blueprint
from flask.typing import ResponseReturnValue

from ..services import events as bus
from ..services import notifications as notif_store
from ..services import sync_lock, sync_state
from ..services.data import load_settings
from ..services.scheduler import get_scheduler_status
from ..services.scrobbler import youtube_session_expired
from ..services.state import KEEPALIVE_SECONDS, PING, sse, sse_response

events_bp = Blueprint("events", __name__, url_prefix="/api/events")

logger = logging.getLogger(__name__)


def _snapshot() -> dict[str, Any]:
    """Capture current values that subscribers want on initial connect."""
    with sync_lock:
        sync_snap = {
            "running": sync_state["running"],
            "started_at": sync_state["started_at"],
            "finished_at": sync_state["finished_at"],
            "exit_code": sync_state["exit_code"],
        }
    try:
        scheduler_snap = get_scheduler_status()
    except Exception:
        logger.exception("Failed to read scheduler status for snapshot")
        scheduler_snap = None
    try:
        notifications_snap = notif_store.list_all()
    except Exception:
        logger.exception("Failed to read notifications for snapshot")
        notifications_snap = {"notifications": [], "last_seen_at": None}
    snapshot = {
        "sync_state": sync_snap,
        "scheduler": scheduler_snap,
        "notifications": notifications_snap,
    }
    try:
        if youtube_session_expired(load_settings()):
            snapshot["auth_status"] = {"valid": False, "expired": True}
    except Exception:
        logger.exception("Failed to read the YouTube Music session state for snapshot")
    return snapshot


@events_bp.route("")
def stream() -> ResponseReturnValue:
    """SSE stream emitting typed events: ``sync_state``, ``stats_changed``, etc."""

    def gen() -> Iterator[str]:
        q = bus.subscribe()
        try:
            yield sse(_snapshot(), "snapshot")

            last_ping = time.time()
            while True:
                try:
                    event = q.get(timeout=KEEPALIVE_SECONDS)
                except queue.Empty:
                    event = None

                if event is not None:
                    yield sse(event)

                now = time.time()
                if now - last_ping >= KEEPALIVE_SECONDS:
                    yield PING
                    last_ping = now
        except GeneratorExit:
            pass
        finally:
            bus.unsubscribe(q)

    return sse_response(gen())
