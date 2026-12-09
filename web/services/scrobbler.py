"""History scrobbler glue for the dashboard: scheduled polls, failure notifications, status."""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from flask_babel import gettext as _

from src.config import Settings, source_from_env
from src.observability.webhooks import fire_webhook
from src.scrobbler import Poller, PollOutcome, ScrobblerStore, history_reader
from src.scrobbler.errors import POLL_ERRORS
from src.scrobbler.pacing import next_poll_at, pace, poll_due
from src.scrobbler.service import ERROR_ACCOUNT_MISMATCH, ERROR_HISTORY_AUTH, last_error_kind, live_problem, oldest_accepted_timestamp
from src.sources import (
    CONNECT_WEB,
    SOURCE_LISTENBRAINZ,
    SOURCE_NAMES,
    ListenSource,
    build_source,
    needs_api_secret,
    source_capabilities,
    source_label,
)

from . import events as bus
from . import notifications
from .data import load_settings
from .env import parse_env_file
from .http import source_session

logger = logging.getLogger(__name__)

_store: ScrobblerStore | None = None
_store_lock = threading.Lock()
_poll_lock = threading.Lock()

STATS_WINDOW_SECONDS = 24 * 3600


def get_store(settings: Settings) -> ScrobblerStore:
    """Return the shared store for ``SCROBBLER_DB_FILE``, reopening it when the path changes."""
    global _store
    with _store_lock:
        path = Path(settings.scrobbler_db_file)
        if _store is None or _store.path != path:
            if _store is not None:
                _store.close()
            _store = ScrobblerStore(path)
        return _store


def reset_store() -> None:
    """Drop the shared store (tests, or after the database file changed)."""
    global _store
    with _store_lock:
        if _store is not None:
            _store.close()
        _store = None


def build_client(settings: Settings) -> ListenSource:
    """The configured listen source, through the IPv4-only session when ``FORCE_IPV4`` is on (``source_session``)."""
    return build_source(settings, source_session(settings))


def max_age(settings: Settings) -> int | None:
    """The configured source's maximum play age (None: no limit)."""
    caps = source_capabilities(settings.scrobble_source)
    return caps.max_age_seconds if caps else None


def poll_now(settings: Settings | None = None) -> PollOutcome | None:
    """Run one poll when the scrobbler is enabled and no other poll is running.

    Returns None when it is disabled or busy.
    """
    settings = settings or load_settings()
    if settings is None or not settings.scrobbler_enabled:
        return None
    if not _poll_lock.acquire(blocking=False):
        return None
    try:
        outcome = Poller(settings, get_store(settings), history_reader(settings), build_client(settings)).run()
    finally:
        _poll_lock.release()
    if outcome.status == "busy":
        return None
    if outcome.notify:
        notify_failure(settings, outcome)
    publish_session_state(outcome)
    bus.publish("scrobbler_changed", {"status": outcome.status})
    return outcome


def poll_error_text(poll: Mapping[str, Any]) -> str:
    """A poll's error (a stored poll or an outcome) in the dashboard's language; its English text when it names no message.

    Polls stored before the messages were kept name none.
    """
    english = str(poll.get("error") or "")
    template = POLL_ERRORS.get(str(poll.get("error_message") or ""))
    if template is None:
        return english
    try:
        return str(_(template)) % dict(poll.get("error_values") or {})
    except (KeyError, TypeError, ValueError):
        return english


def publish_session_state(outcome: PollOutcome) -> None:
    """Tell the dashboard when a poll finds the YouTube Music session expired, and when a read works again after that."""
    if outcome.error_kind == ERROR_HISTORY_AUTH:
        bus.publish("auth_status", {"valid": False, "expired": True})
    elif outcome.previous_error_kind == ERROR_HISTORY_AUTH and not outcome.history_failed:
        bus.publish("auth_status", {"valid": True})


def youtube_session_expired(settings: Settings | None) -> bool:
    """Whether the last poll found the YouTube Music session expired and the auth file has not been replaced since."""
    if settings is None or not Path(settings.scrobbler_db_file).exists():
        return False
    store = get_store(settings)
    last = store.last_poll()
    if last is None or last_error_kind(store) != ERROR_HISTORY_AUTH:
        return False
    auth = Path(settings.ytm_auth_path)
    return not auth.exists() or auth.stat().st_mtime <= last["finished_at"]


def poll_if_due(settings: Settings | None = None) -> PollOutcome | None:
    """One scheduler tick: poll only when adaptive pacing says a poll is due (see ``scrobbler.pacing``)."""
    settings = settings or load_settings()
    if settings is None or not settings.scrobbler_enabled:
        return None
    last_attempt, last_change, errors = get_store(settings).pacing_state()
    fastest, idle = settings.scrobbler_poll_minutes * 60, settings.scrobbler_idle_minutes * 60
    if not poll_due(fastest, time.time(), last_attempt, last_change, errors, idle=idle):
        return None
    return poll_now(settings)


def run_scheduled_poll() -> None:
    """Scheduler entry point: one tick, never raising."""
    try:
        poll_if_due()
    except Exception:
        logger.exception("Scheduled scrobbler poll failed")


def notify_failure(settings: Settings, outcome: PollOutcome) -> None:
    """Send a failure through the dashboard notifications, Apprise and the legacy webhook."""
    message = f"History scrobbler: {outcome.error}"
    try:
        notifications.add(message, "error", source="scrobbler")
    except Exception:
        logger.exception("Could not store the scrobbler notification")
    fire_webhook(
        settings,
        status="error",
        sync_type="scrobbler",
        error=outcome.error,
        tracks_resolved=outcome.scrobbled,
        tracks_missed=outcome.failed,
    )


def clear_store(settings: Settings) -> bool:
    """Forget the snapshot and every decision, unless a poll is running (then return False)."""
    if not _poll_lock.acquire(blocking=False):
        return False
    try:
        store = get_store(settings)
        with store.exclusive() as owned:
            if owned:
                store.clear()
            return owned
    finally:
        _poll_lock.release()


def dry_run_offer(settings: Settings) -> dict[str, int]:
    """How many "would scrobble" plays of the dry run were never offered: still accepted by age, and too old."""
    eligible, too_old = get_store(settings).dry_run_offer(oldest_accepted_timestamp(time.time(), max_age(settings)))
    return {"eligible": eligible, "too_old": too_old}


def record_dry_run_choice(settings: Settings, send: bool) -> dict[str, int] | None:
    """Record the answer to the dry-run offer; None while a poll is running.

    Sending queues the plays the source still accepts for the next poll, which
    checks each one for duplicates and sends it like any other play.
    """
    if not _poll_lock.acquire(blocking=False):
        return None
    try:
        store = get_store(settings)
        with store.exclusive() as owned:
            if not owned:
                return None
            now = time.time()
            count, too_old = store.record_dry_run_choice(send, oldest_accepted_timestamp(now, max_age(settings)), now)
    finally:
        _poll_lock.release()
    bus.publish("scrobbler_changed", {"status": "dry_run_choice"})
    return {"queued": count, "too_old": too_old} if send else {"kept": count}


def is_polling() -> bool:
    """True while a poll runs."""
    return _poll_lock.locked()


def connections(settings: Settings | None) -> dict[str, dict[str, Any]]:
    """Whether each listen source has scrobbling credentials, and whose they are (never the token or key).

    The ListenBrainz token is ListenBrainz's whichever source is saved. An
    Audioscrobbler session belongs to the saved source only: saving another
    source forgets it. Settings can follow the source picked in the form with
    this, before anything is saved. Without settings (no username saved yet)
    the credentials are read from ``.env``.
    """
    if settings is not None:
        source = settings.scrobble_source
        token, token_user = settings.listenbrainz_token, settings.listenbrainz_token_user
        session_key, session_user = settings.audioscrobbler_session_key, settings.audioscrobbler_session_user
    else:
        env = parse_env_file()
        source = source_from_env(env)
        token, token_user = env.get("LISTENBRAINZ_TOKEN", "").strip(), env.get("LISTENBRAINZ_TOKEN_USER", "").strip()
        session_key, session_user = env.get("AUDIOSCROBBLER_SESSION_KEY", "").strip(), env.get("AUDIOSCROBBLER_SESSION_USER", "").strip()
    result: dict[str, dict[str, Any]] = {}
    for name in SOURCE_NAMES:
        if name == SOURCE_LISTENBRAINZ:
            result[name] = {"connected": bool(token), "user": token_user if token else ""}
        else:
            owned = name == source and bool(session_key)
            result[name] = {"connected": owned, "user": session_user if owned else ""}
    return result


def forget_session() -> dict[str, str]:
    """The ``.env`` updates that forget the Audioscrobbler session."""
    return {"AUDIOSCROBBLER_SESSION_KEY": "", "AUDIOSCROBBLER_SESSION_USER": ""}


def source_updates(source: str, saved: Mapping[str, str]) -> dict[str, str]:
    """The ``.env`` updates that save ``source`` as the listen source, ``saved`` being the ``.env`` before.

    A session belongs to the server that approved it, so another source
    forgets it; the ListenBrainz token stays valid whatever the source.
    """
    updates = {"SCROBBLE_SOURCE": source}
    if source != source_from_env(saved):
        updates.update(forget_session())
    return updates


def get_status(settings: Settings | None, next_poll: str | None = None) -> dict[str, Any]:
    """Everything the dashboard shows about the scrobbler."""
    if settings is None:
        return {"configured": False, "enabled": False, "connections": connections(None)}
    caps = source_capabilities(settings.scrobble_source)
    connect = caps.connect if caps else CONNECT_WEB
    label = source_label(settings.scrobble_source)
    every = connections(settings)
    connection = every[settings.scrobble_source]
    age = max_age(settings)
    problem = live_problem(settings, connect, label)
    status: dict[str, Any] = {
        "configured": True,
        "enabled": settings.scrobbler_enabled,
        "dry_run": settings.scrobbler_dry_run,
        "poll_minutes": settings.scrobbler_poll_minutes,
        "source": settings.scrobble_source,
        "source_label": label,
        "source_status": caps.status if caps else "",
        "connect": connect,
        "max_age_days": None if age is None else round(age / 86400),
        "has_secret": not needs_api_secret(settings),
        "connected": connection["connected"],
        "session_user": connection["user"],
        "source_user": settings.source_user,
        "account_mismatch": problem is not None and problem.kind == ERROR_ACCOUNT_MISMATCH,
        "connections": every,
        "polling": is_polling(),
        "next_poll": next_poll if settings.scrobbler_enabled else None,
        "idle_minutes": settings.scrobbler_idle_minutes,
        "pace": None,
        "pace_seconds": None,
        "last_poll": None,
        "counts": {},
    }
    if settings.scrobbler_enabled or Path(settings.scrobbler_db_file).exists():
        store = get_store(settings)
        now = time.time()
        last = store.last_poll()
        if last is not None:
            last["error"] = poll_error_text(last)
        status["last_poll"] = last
        status["counts"] = store.status_counts(now - STATS_WINDOW_SECONDS)
        status["youtube_session_expired"] = youtube_session_expired(settings)
        if settings.scrobbler_enabled:
            fastest, idle = settings.scrobbler_poll_minutes * 60, settings.scrobbler_idle_minutes * 60
            last_attempt, last_change, errors = store.pacing_state()
            status["pace"], status["pace_seconds"] = pace(fastest, now, last_change, errors, idle=idle)
            if next_poll:
                tick = datetime.fromisoformat(next_poll).timestamp()
                due = next_poll_at(tick, fastest, last_attempt, last_change, errors, idle=idle)
                status["next_poll"] = datetime.fromtimestamp(due, UTC).isoformat()
    return status
