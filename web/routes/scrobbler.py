"""API routes for the history scrobbler: status, decision log, polling, and connecting the listen source."""

from __future__ import annotations

import logging
from dataclasses import asdict

import requests
from flask import Blueprint, jsonify, request
from flask.typing import ResponseReturnValue
from flask_babel import gettext as _

from src.config import Settings
from src.scrobbler.store import ALL_STATUSES, FAILED, OPEN_STATUSES, SCROBBLED, SKIPPED, WOULD_SCROBBLE
from src.sources import (
    LISTENBRAINZ,
    LISTENBRAINZ_API_URL,
    SOURCE_LASTFM,
    SOURCE_LISTENBRAINZ,
    SOURCE_NAMES,
    SourceError,
    TokenPending,
    build_audioscrobbler,
    build_listenbrainz,
    source_label,
)
from src.sources.listenbrainz import ListenBrainzClient, session_transport

from ..services import scrobbler as service
from ..services.data import load_settings
from ..services.env import parse_env_file, update_env_file
from ..services.http import ipv4_session
from ..services.scheduler import scrobbler_next_poll

scrobbler_bp = Blueprint("scrobbler", __name__, url_prefix="/api/scrobbler")

logger = logging.getLogger(__name__)

MAX_PAGE_SIZE = 200
STATUS_GROUPS = {
    "done": [SCROBBLED, WOULD_SCROBBLE],
    "skipped": [SKIPPED],
    "open": list(OPEN_STATUSES),
    "failed": [FAILED],
}


@scrobbler_bp.route("/status")
def status() -> ResponseReturnValue:
    """Settings, connection, last poll and the last 24 hours of decisions."""
    return jsonify(service.get_status(load_settings(), scrobbler_next_poll()))


@scrobbler_bp.route("/plays")
def plays() -> ResponseReturnValue:
    """Decision log, newest first. ``status`` filters by a status or a group (done, skipped, open, failed)."""
    settings = load_settings()
    if settings is None:
        return jsonify({"plays": [], "total": 0})
    wanted = request.args.get("status", "").strip()
    statuses = STATUS_GROUPS.get(wanted) or ([wanted] if wanted in ALL_STATUSES else None)
    try:
        limit = max(1, min(MAX_PAGE_SIZE, int(request.args.get("limit", 50))))
        offset = max(0, int(request.args.get("offset", 0)))
    except ValueError:
        return jsonify({"error": _("Invalid paging parameters")}), 400
    rows, total = service.get_store(settings).list_plays(statuses=statuses, limit=limit, offset=offset)
    return jsonify({"plays": rows, "total": total})


@scrobbler_bp.route("/polls")
def polls() -> ResponseReturnValue:
    """The latest polls, newest first."""
    settings = load_settings()
    if settings is None:
        return jsonify({"polls": []})
    try:
        limit = max(1, min(MAX_PAGE_SIZE, int(request.args.get("limit", 20))))
    except ValueError:
        limit = 20
    return jsonify({"polls": service.get_store(settings).recent_polls(limit)})


@scrobbler_bp.route("/poll", methods=["POST"])
def poll() -> ResponseReturnValue:
    """Run a poll right away."""
    settings = load_settings()
    if settings is None or not settings.scrobbler_enabled:
        return jsonify({"error": _("The history scrobbler is disabled. Enable it in Settings first.")}), 400
    if service.is_polling():
        return jsonify({"error": _("A poll is already running.")}), 409
    outcome = service.poll_now(settings)
    if outcome is None:
        return jsonify({"error": _("A poll is already running.")}), 409
    return jsonify(asdict(outcome))


@scrobbler_bp.route("/reset", methods=["POST"])
def reset() -> ResponseReturnValue:
    """Forget the snapshot and every decision; the next poll starts a new baseline."""
    settings = load_settings()
    if settings is None:
        return jsonify({"error": _("The listen source is not configured")}), 400
    if not service.clear_store(settings):
        return jsonify({"error": _("A poll is already running.")}), 409
    return jsonify({"status": "cleared"})


@scrobbler_bp.route("/dry-run-plays")
def dry_run_plays() -> ResponseReturnValue:
    """Plays the dry run recorded as "would scrobble" that were never offered for sending."""
    settings = load_settings()
    if settings is None:
        return jsonify({"eligible": 0, "too_old": 0})
    return jsonify(service.dry_run_offer(settings))


@scrobbler_bp.route("/dry-run-plays", methods=["POST"])
def dry_run_plays_choice() -> ResponseReturnValue:
    """Answer the offer made when the dry run is turned off: send those plays (``send: true``) or keep them."""
    data = request.get_json(silent=True) or {}
    send = data.get("send") is True
    settings = load_settings()
    if settings is None:
        return jsonify({"error": _("The listen source is not configured")}), 400
    if send and (settings.scrobbler_dry_run or not settings.scrobbler_enabled):
        return jsonify({"error": _("Turn the dry run off before sending its plays.")}), 400
    result = service.record_dry_run_choice(settings, send)
    if result is None:
        return jsonify({"error": _("A poll is already running.")}), 409
    return jsonify(result)


def _http_session(settings: Settings) -> requests.Session | None:
    """The IPv4-only session when ``FORCE_IPV4`` is on."""
    return ipv4_session() if settings.force_ipv4 else None


def _token_checker(settings: Settings | None) -> ListenBrainzClient:
    """A ListenBrainz client to check tokens with, also before any username is saved (address from ``.env``)."""
    if settings is not None:
        return build_listenbrainz(settings, _http_session(settings), token="")
    api_url = parse_env_file().get("LISTENBRAINZ_API_URL", "").strip().rstrip("/") or LISTENBRAINZ_API_URL
    return ListenBrainzClient("", api_url=api_url, transport=session_transport(requests.Session()))


@scrobbler_bp.route("/auth/start", methods=["POST"])
def auth_start() -> ResponseReturnValue:
    """Start the web approval (Libre.fm, Last.fm): save the API secret if given, fetch a token, return the approval URL."""
    data = request.get_json(silent=True) or {}
    secret = str(data.get("api_secret") or "").strip()
    wanted = str(data.get("source") or "").strip().lower()
    if wanted in SOURCE_NAMES and wanted != SOURCE_LISTENBRAINZ:
        saved = load_settings(fresh=True)
        if saved is None or saved.scrobble_source != wanted:
            label = source_label(wanted)
            message = _("Save %(source)s as the listen source first, then connect: the approval is for the saved source.", source=label)
            return jsonify({"error": message}), 400
    if secret:
        try:
            update_env_file({"AUDIOSCROBBLER_API_SECRET": secret})
        except OSError as e:
            logger.error(f"Failed to save the API secret: {e}")
            return jsonify({"error": _("Failed to save credentials")}), 500
    settings = load_settings(fresh=True)
    if settings is None:
        return jsonify({"error": _("Save your username first.")}), 400
    if settings.scrobble_source == SOURCE_LISTENBRAINZ:
        return jsonify({"error": _("ListenBrainz connects with your user token, not with an approval page.")}), 400
    label = source_label(settings.scrobble_source)
    if settings.scrobble_source == SOURCE_LASTFM and not settings.audioscrobbler_api_secret:
        return jsonify({"error": _("Enter the API secret of your Last.fm API account first.")}), 400
    client = build_audioscrobbler(settings, _http_session(settings))
    try:
        token = client.get_token()
    except SourceError as e:
        logger.warning("%s auth.getToken failed: %s", label, e)
        return jsonify({"error": _("%(source)s refused the request: %(error)s", source=label, error=str(e))}), 502
    return jsonify({"token": token, "auth_url": client.auth_url(token), "source_label": label})


@scrobbler_bp.route("/auth/finish", methods=["POST"])
def auth_finish() -> ResponseReturnValue:
    """Exchange an approved token for a session key and store it in ``.env``."""
    data = request.get_json(silent=True) or {}
    token = str(data.get("token") or "").strip()
    if not token:
        return jsonify({"error": _("No token provided")}), 400
    settings = load_settings()
    if settings is None or settings.scrobble_source == SOURCE_LISTENBRAINZ:
        return jsonify({"error": _("The listen source is not configured")}), 400
    label = source_label(settings.scrobble_source)
    if settings.scrobble_source == SOURCE_LASTFM and not settings.audioscrobbler_api_secret:
        return jsonify({"error": _("Enter the API secret of your Last.fm API account first.")}), 400
    try:
        session_key, name = build_audioscrobbler(settings, _http_session(settings)).get_session(token)
    except TokenPending:
        return jsonify({"status": "pending"}), 202
    except SourceError as e:
        logger.warning("%s auth.getSession failed: %s", label, e)
        return jsonify({"error": _("%(source)s refused the request: %(error)s", source=label, error=str(e))}), 502
    if name and name.casefold() != settings.audioscrobbler_user.casefold():
        return jsonify(
            {
                "error": _(
                    "You approved access as %(name)s, but the username in Settings is %(user)s. Connect again as %(user)s.",
                    name=name,
                    user=settings.audioscrobbler_user,
                )
            }
        ), 400
    try:
        update_env_file({"AUDIOSCROBBLER_SESSION_KEY": session_key, "AUDIOSCROBBLER_SESSION_USER": name or settings.audioscrobbler_user})
    except OSError as e:
        logger.error(f"Failed to save the session key: {e}")
        return jsonify({"error": _("Failed to save credentials")}), 500
    return jsonify({"status": "connected", "user": name or settings.audioscrobbler_user, "source_label": label})


@scrobbler_bp.route("/auth/token", methods=["POST"])
def auth_token() -> ResponseReturnValue:
    """Check a ListenBrainz user token and store it, with the account it belongs to.

    Nothing has to be saved first: ``user`` is the username in the form (the
    saved one when it is not sent). An empty username takes the token's
    account, which the form then fills in; another account is refused.
    """
    data = request.get_json(silent=True) or {}
    token = str(data.get("token") or "").strip()
    if not token:
        return jsonify({"error": _("Paste your ListenBrainz user token first.")}), 400
    settings = load_settings(fresh=True)
    saved_user = settings.listenbrainz_user if settings is not None else ""
    user = data["user"].strip() if isinstance(data.get("user"), str) else saved_user
    try:
        name = _token_checker(settings).validate_token(token)
    except SourceError as e:
        logger.warning("ListenBrainz validate-token failed: %s", e)
        return jsonify({"error": _("%(source)s refused the request: %(error)s", source=LISTENBRAINZ.label, error=str(e))}), 502
    if not name:
        return jsonify({"error": _("ListenBrainz says this token is not valid. Copy it again from listenbrainz.org/settings.")}), 400
    if user and name.casefold() != user.casefold():
        return jsonify(
            {
                "error": _(
                    "This token belongs to %(name)s, but the username in Settings is %(user)s. Use the token of %(user)s.",
                    name=name,
                    user=user,
                )
            }
        ), 400
    try:
        update_env_file({"LISTENBRAINZ_TOKEN": token, "LISTENBRAINZ_TOKEN_USER": name})
    except OSError as e:
        logger.error(f"Failed to save the ListenBrainz token: {e}")
        return jsonify({"error": _("Failed to save credentials")}), 500
    return jsonify({"status": "connected", "user": name, "source_label": LISTENBRAINZ.label, "filled_user": not user})


@scrobbler_bp.route("/auth/disconnect", methods=["POST"])
def auth_disconnect() -> ResponseReturnValue:
    """Forget the token (``source`` ListenBrainz) or the session key, of the saved source when no ``source`` is sent."""
    data = request.get_json(silent=True) or {}
    wanted = str(data.get("source") or "").strip().lower()
    settings = load_settings()
    if wanted not in SOURCE_NAMES:
        wanted = settings.scrobble_source if settings is not None else ""
    if wanted == SOURCE_LISTENBRAINZ:
        updates = {"LISTENBRAINZ_TOKEN": "", "LISTENBRAINZ_TOKEN_USER": ""}
    elif settings is not None and wanted != settings.scrobble_source:
        # The stored session belongs to the saved source: the one asked about has none.
        return jsonify({"status": "disconnected"})
    else:
        updates = {"AUDIOSCROBBLER_SESSION_KEY": "", "AUDIOSCROBBLER_SESSION_USER": ""}
    try:
        update_env_file(updates)
    except OSError as e:
        logger.error(f"Failed to remove the credentials: {e}")
        return jsonify({"error": _("Failed to save credentials")}), 500
    return jsonify({"status": "disconnected"})
