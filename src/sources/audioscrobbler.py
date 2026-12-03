"""The Audioscrobbler (2.0 web service) client, with a preset per server: Libre.fm (experimental) and Last.fm (unsupported).

Write calls (``auth.getToken``, ``auth.getSession``, ``track.scrobble``) are
signed with the API secret as the protocol describes. Every request goes
through an injectable transport so tests never reach the network.

Reads page by time windows (always page 1, ``to`` moved back to the oldest
listen seen), because Libre.fm answers deep page numbers with a 503. Libre.fm
also sends HTML-escaped names and a dict instead of a number for some errors;
both are handled here.
"""

from __future__ import annotations

import hashlib
import html
import logging
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Protocol
from urllib.parse import urlencode

import requests

from ..listens.scrobble import Scrobble
from .base import (
    CONNECT_WEB,
    EXPERIMENTAL,
    UNSUPPORTED,
    Capabilities,
    NowPlaying,
    SourceAuthError,
    SourceError,
    SourceUnavailable,
    SubmitEntry,
    SubmitOutcome,
    TokenPending,
    TooManyListens,
    unique_new,
)
from .http import user_agent

log = logging.getLogger(__name__)

SCROBBLE_BATCH_SIZE = 50
PAGE_SIZE = 200
MAX_RANGE_PAGES = 25
RETRYABLE_ERROR_CODES = frozenset({8, 11, 16, 29})
NOT_PROCESSED_ERROR_CODES = frozenset({11, 16, 29})
INVALID_RESOURCE_CODE = 7
INVALID_SESSION_CODE = 9
TOKEN_NOT_AUTHORIZED_CODE = 14
PRO_REQUIRED_CODE = 33
MIN_CALL_INTERVAL_SECONDS = 0.25
MAX_BACKOFF_SECONDS = 60
HTTP_TIMEOUT_SECONDS = 30
LASTFM_MAX_AGE_SECONDS = 14 * 24 * 3600
_UNSIGNED_PARAMS = frozenset({"format", "callback"})
_PLACEHOLDER_IMAGE = "2a96cbd8b46e442fc41c2b86b821562f.png"


def _placeholder_credential(label: str) -> str:
    """A fixed 32 character value for servers that accept any key and secret (Libre.fm checks neither)."""
    return hashlib.md5(label.encode("utf-8"), usedforsecurity=False).hexdigest()


@dataclass(frozen=True, slots=True)
class Preset:
    """One Audioscrobbler server: where its API and approval page are, and its rules."""

    capabilities: Capabilities
    api_url: str
    auth_url: str
    key_url: str = ""
    default_api_key: str = ""
    default_api_secret: str = ""
    html_escaped: bool = False


LIBREFM = Preset(
    capabilities=Capabilities(
        name="librefm",
        label="Libre.fm",
        status=EXPERIMENTAL,
        connect=CONNECT_WEB,
        batch_size=SCROBBLE_BATCH_SIZE,
        answers_per_play=True,
    ),
    api_url="https://libre.fm/2.0/",
    auth_url="https://libre.fm/api/auth/",
    default_api_key=_placeholder_credential("libre.fm api key"),
    default_api_secret=_placeholder_credential("libre.fm api secret"),
    html_escaped=True,
)

LASTFM = Preset(
    capabilities=Capabilities(
        name="lastfm",
        label="Last.fm",
        status=UNSUPPORTED,
        connect=CONNECT_WEB,
        batch_size=SCROBBLE_BATCH_SIZE,
        max_age_seconds=LASTFM_MAX_AGE_SECONDS,
        answers_per_play=True,
        daily_limit_code=5,
    ),
    api_url="https://ws.audioscrobbler.com/2.0/",
    auth_url="https://www.last.fm/api/auth/",
    key_url="https://www.last.fm/api/account/create",
)

PRESETS = {p.capabilities.name: p for p in (LIBREFM, LASTFM)}


@dataclass(frozen=True, slots=True)
class HttpResponse:
    """The parts of an HTTP response the client looks at."""

    status: int
    payload: dict[str, Any] | None
    retry_after: int | None = None


Transport = Callable[[str, Mapping[str, str]], HttpResponse]


class HttpSender(Protocol):
    """What a transport sends through: a ``requests.Session``, or the ``requests`` module itself."""

    def get(self, url: str, *, params: Mapping[str, str], timeout: float, headers: Mapping[str, str]) -> requests.Response:
        """Send a GET request."""

    def post(self, url: str, *, data: Mapping[str, str], timeout: float, headers: Mapping[str, str]) -> requests.Response:
        """Send a POST request."""


def session_transport(session: HttpSender, api_url: str) -> Transport:
    """A transport that sends to ``api_url`` through ``session`` (e.g. an IPv4-only one)."""

    def send(http_method: str, params: Mapping[str, str]) -> HttpResponse:
        headers = {"User-Agent": user_agent()}
        if http_method == "POST":
            resp = session.post(api_url, data=dict(params), timeout=HTTP_TIMEOUT_SECONDS, headers=headers)
        else:
            resp = session.get(api_url, params=dict(params), timeout=HTTP_TIMEOUT_SECONDS, headers=headers)
        return _to_http_response(resp)

    return send


def _to_http_response(resp: requests.Response) -> HttpResponse:
    """Keep the status, JSON body and Retry-After of a ``requests`` response."""
    try:
        payload = resp.json()
    except ValueError:
        payload = None
    retry_after_raw = resp.headers.get("Retry-After", "")
    retry_after = int(retry_after_raw) if retry_after_raw.isdigit() else None
    return HttpResponse(resp.status_code, payload if isinstance(payload, dict) else None, retry_after)


def api_signature(params: Mapping[str, str], secret: str) -> str:
    """Return the ``api_sig`` for a call: md5 of the sorted ``<name><value>`` pairs plus the secret."""
    raw = "".join(f"{name}{params[name]}" for name in sorted(params) if name not in _UNSIGNED_PARAMS)
    return hashlib.md5((raw + secret).encode("utf-8"), usedforsecurity=False).hexdigest()


def field_text(value: Any) -> str:
    """Return the ``#text`` of a field, or the field itself when it is a string."""
    if isinstance(value, dict):
        return str(value.get("#text") or "")
    if isinstance(value, str):
        return value
    return ""


def as_list(value: Any) -> list[Any]:
    """A single item comes as a dict instead of a one-element list; normalise both to a list."""
    if isinstance(value, list):
        return value
    if isinstance(value, dict):
        return [value]
    return []


def error_of(payload: Mapping[str, Any]) -> tuple[int | None, str]:
    """The ``error`` code and message of a response, or ``(None, "")`` for a success.

    Last.fm sends ``{"error": 6, "message": "..."}``; Libre.fm sometimes sends
    ``{"error": {"#text": "...", "code": "7"}}``.
    """
    raw = payload.get("error")
    message = str(payload.get("message") or "")
    if isinstance(raw, dict):
        message = message or field_text(raw)
        raw = raw.get("code")
    if isinstance(raw, bool) or raw is None:
        return None, ""
    if isinstance(raw, int):
        return raw, message
    if isinstance(raw, str) and raw.strip().isdigit():
        return int(raw.strip()), message
    return None, ""


def parse_tracks(tracks: list[dict[str, Any]], *, unescape: bool = False) -> list[Scrobble]:
    """Parse the ``track`` items of ``user.getRecentTracks`` into listens (the now playing row is left out)."""
    clean = html.unescape if unescape else (lambda text: text)
    scrobbles: list[Scrobble] = []
    for t in tracks:
        if (t.get("@attr") or {}).get("nowplaying") == "true":
            continue
        uts = (t.get("date") or {}).get("uts")
        if not uts:
            continue
        artist = clean(field_text(t.get("artist"))).strip()
        track = clean(str(t.get("name") or "")).strip()
        album = clean(field_text(t.get("album"))).strip()
        if artist and track:
            scrobbles.append(Scrobble(artist=artist, track=track, album=album, ts=int(uts)))
    return scrobbles


def parse_scrobble_response(payload: Mapping[str, Any], count: int, *, unescape: bool = False) -> list[SubmitOutcome]:
    """Turn a ``track.scrobble`` response into one outcome per submitted play."""
    clean = html.unescape if unescape else (lambda text: text)
    items = as_list((payload.get("scrobbles") or {}).get("scrobble"))
    if len(items) != count:
        raise SourceError(f"The server answered {len(items)} results for {count} scrobbles")
    outcomes: list[SubmitOutcome] = []
    for item in items:
        ignored = item.get("ignoredMessage") or {}
        try:
            code = int(ignored.get("code", 0) or 0)
        except (TypeError, ValueError, AttributeError):
            code = 0
        outcomes.append(
            SubmitOutcome(
                accepted=code == 0,
                ignored_code=code,
                ignored_message=field_text(ignored),
                artist=clean(field_text(item.get("artist"))),
                track=clean(field_text(item.get("track"))),
            )
        )
    return outcomes


def _image_url(track: Mapping[str, Any]) -> str:
    """The best album art URL of a recent track, without the server's placeholder."""
    images = as_list(track.get("image"))
    for size in ("large", "extralarge", "medium", "small"):
        for img in images:
            if isinstance(img, dict) and img.get("size") == size:
                url = str(img.get("#text") or "")
                if url and not url.endswith(_PLACEHOLDER_IMAGE):
                    return url
    return ""


class AudioscrobblerClient:
    """A user's history at one Audioscrobbler server, with the scrobbler's writes; retries and pacing included."""

    def __init__(
        self,
        preset: Preset,
        user: str,
        api_key: str = "",
        api_secret: str = "",
        session_key: str = "",
        *,
        max_retries: int = 5,
        transport: Transport | None = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ):
        self.preset = preset
        self._user = user
        self.api_key = api_key or preset.default_api_key
        self.api_secret = api_secret or preset.default_api_secret
        self.session_key = session_key
        self.max_retries = max(1, max_retries)
        self._transport = transport or session_transport(requests, preset.api_url)
        self._sleep = sleep
        self._clock = clock
        self._last_call: float | None = None

    @property
    def capabilities(self) -> Capabilities:
        """What this server can do."""
        return self.preset.capabilities

    @property
    def user(self) -> str:
        """The account whose listens are read."""
        return self._user

    def _pace(self) -> None:
        """Keep at least ``MIN_CALL_INTERVAL_SECONDS`` between calls."""
        now = self._clock()
        if self._last_call is not None:
            wait = MIN_CALL_INTERVAL_SECONDS - (now - self._last_call)
            if wait > 0:
                self._sleep(wait)
        self._last_call = self._clock()

    def _explain(self, code: int, message: str) -> str:
        if code == PRO_REQUIRED_CODE:
            return (
                f"{self.preset.capabilities.label} error {code}: {message or 'Pro required'}. "
                "Reading needs an API key whose owner has a Pro subscription; this source is unsupported, switch to ListenBrainz"
            )
        return f"{self.preset.capabilities.label} error {code}: {message}"

    def _call(
        self,
        method: str,
        params: Mapping[str, str],
        *,
        signed: bool,
        http_method: str = "GET",
        idempotent: bool = True,
        empty_codes: frozenset[int] = frozenset(),
    ) -> dict[str, Any]:
        """Call ``method``, retrying transient failures with exponential backoff.

        A call that is not ``idempotent`` is only retried when the server said it
        did not process it (HTTP 429, errors 11, 16, 29, or no connection at all).
        Any other failure may have been processed, so it is raised at once as
        ``SourceUnavailable`` instead of being sent again. An error code in
        ``empty_codes`` answers as an empty response (Libre.fm's "invalid
        resource" for a range without listens).
        """
        label = self.preset.capabilities.label
        full: dict[str, str] = {"method": method, "api_key": self.api_key, **params}
        if signed:
            if not self.api_secret:
                raise SourceError("The API secret is not set")
            full["api_sig"] = api_signature(full, self.api_secret)
        full["format"] = "json"

        delay = 1.0
        last_problem = ""
        for attempt in range(1, self.max_retries + 1):
            self._pace()
            retry_after: int | None = None
            unprocessed = False
            try:
                resp = self._transport(http_method, full)
            except requests.RequestException as e:
                last_problem = f"network error: {e}"
                unprocessed = isinstance(e, requests.ConnectTimeout)
            else:
                payload = resp.payload or {}
                code, message = error_of(payload)
                retry_after = resp.retry_after
                if code == INVALID_SESSION_CODE:
                    raise SourceAuthError(message or "Invalid session key", code)
                if code == TOKEN_NOT_AUTHORIZED_CODE:
                    raise TokenPending(message or "Token not authorised yet", code)
                if code is not None and code in empty_codes:
                    return {}
                if resp.status == 429 or resp.status >= 500 or code in RETRYABLE_ERROR_CODES:
                    last_problem = f"HTTP {resp.status}" + (f", error {code}: {message}" if code else "")
                    unprocessed = resp.status == 429 or code in NOT_PROCESSED_ERROR_CODES
                elif code is not None:
                    raise SourceError(self._explain(code, message), code)
                elif resp.status >= 400:
                    raise SourceError(f"{label} returned HTTP {resp.status}")
                elif resp.payload is None:
                    last_problem = "unreadable response"
                else:
                    return resp.payload
            if not idempotent and not unprocessed:
                raise SourceUnavailable(f"{label} {method} got no clear answer ({last_problem}); not sent again")
            if attempt < self.max_retries:
                wait = min(MAX_BACKOFF_SECONDS, max(delay, float(retry_after or 0)))
                log.warning("%s %s failed (%s), retrying in %.0fs (%d/%d)", label, method, last_problem, wait, attempt, self.max_retries)
                self._sleep(wait)
                delay *= 2
        raise SourceUnavailable(f"{label} {method} failed after {self.max_retries} attempts: {last_problem}")

    def _recent_page(self, start: int | None, end: int | None, limit: int = PAGE_SIZE) -> tuple[list[Scrobble], list[dict[str, Any]]]:
        """One ``user.getRecentTracks`` page (page 1) within ``start``..``end``: the listens and the raw items."""
        params = {"user": self._user, "limit": str(limit), "page": "1"}
        if start is not None:
            params["from"] = str(max(0, start))
        if end is not None:
            params["to"] = str(max(0, end))
        data = self._call("user.getRecentTracks", params, signed=False, empty_codes=frozenset({INVALID_RESOURCE_CODE}))
        items = as_list((data.get("recenttracks") or {}).get("track"))
        return parse_tracks(items, unescape=self.preset.html_escaped), items

    def _windows(self, start: int | None, end: int | None, max_pages: int | None = None) -> Iterator[list[Scrobble]]:
        """Pages of listens from ``end`` (now when None) back to ``start``, by moving ``to`` to the oldest listen seen.

        Listens at the boundary second come again on the next page and are
        dropped as already seen; a page with nothing new steps one second back.
        """
        seen: set[tuple[int, str, str]] = set()
        cursor = end
        pages = 0
        while True:
            if max_pages is not None and pages >= max_pages:
                raise TooManyListens(f"More than {max_pages} pages of listens to check")
            listens, items = self._recent_page(start, cursor)
            pages += 1
            if not items:
                return
            fresh = unique_new(listens, seen)
            oldest = min((s.ts for s in listens), default=None)
            if oldest is None:
                return
            if fresh:
                yield fresh
                cursor = oldest
            else:
                cursor = oldest - 1
            if start is not None and cursor < start:
                return

    def history(self, since: int | None = None, *, max_listens: int = 0) -> Iterator[list[Scrobble]]:
        """Yield the listens newer than ``since`` (everything when None), newest first, in pages."""
        yielded = 0
        for page in self._windows(None if since is None else since + 1, None):
            chunk = page[: max_listens - yielded] if max_listens > 0 and yielded + len(page) > max_listens else page
            if chunk:
                yielded += len(chunk)
                yield chunk
            if max_listens > 0 and yielded >= max_listens:
                return

    def recent(self) -> Iterator[list[Scrobble]]:
        """Yield pages of listens from the newest backwards."""
        yield from self._windows(None, None)

    def listens_between(self, start: int, end: int) -> list[Scrobble]:
        """Every listen from ``start`` to ``end``, newest first; ``TooManyListens`` past 25 pages."""
        found: list[Scrobble] = []
        for page in self._windows(max(0, start), max(0, end), MAX_RANGE_PAGES):
            found.extend(s for s in page if start <= s.ts <= end)
        return sorted(found, key=lambda s: -s.ts)

    def now_playing(self) -> NowPlaying | None:
        """The user's now playing track, if the server shows one."""
        data = self._call("user.getRecentTracks", {"user": self._user, "limit": "1"}, signed=False, empty_codes=frozenset({INVALID_RESOURCE_CODE}))
        clean = html.unescape if self.preset.html_escaped else (lambda text: text)
        for item in as_list((data.get("recenttracks") or {}).get("track")):
            if (item.get("@attr") or {}).get("nowplaying") == "true":
                artist = clean(field_text(item.get("artist"))).strip()
                track = clean(str(item.get("name") or "")).strip()
                if artist and track:
                    return NowPlaying(artist=artist, track=track, album=clean(field_text(item.get("album"))).strip(), image=_image_url(item))
        return None

    def submit(self, entries: Sequence[SubmitEntry]) -> list[SubmitOutcome]:
        """Send up to 50 plays in one ``track.scrobble`` call."""
        if not entries:
            return []
        if len(entries) > SCROBBLE_BATCH_SIZE:
            raise ValueError(f"track.scrobble takes at most {SCROBBLE_BATCH_SIZE} plays per call")
        if not self.session_key:
            raise SourceAuthError(f"Not connected to {self.preset.capabilities.label}: no session key")
        params: dict[str, str] = {"sk": self.session_key}
        for i, entry in enumerate(entries):
            params[f"artist[{i}]"] = entry.artist
            params[f"track[{i}]"] = entry.track
            params[f"timestamp[{i}]"] = str(int(entry.timestamp))
            if entry.album:
                params[f"album[{i}]"] = entry.album
            if entry.duration:
                params[f"duration[{i}]"] = str(int(entry.duration))
        data = self._call("track.scrobble", params, signed=True, http_method="POST", idempotent=False)
        return parse_scrobble_response(data, len(entries), unescape=self.preset.html_escaped)

    def get_token(self) -> str:
        """Fetch a fresh, not yet approved auth token."""
        data = self._call("auth.getToken", {}, signed=True)
        token = str(data.get("token") or "")
        if not token:
            raise SourceError("The server returned no token")
        return token

    def auth_url(self, token: str) -> str:
        """The page where the user approves ``token``."""
        return f"{self.preset.auth_url}?{urlencode({'api_key': self.api_key, 'token': token})}"

    def get_session(self, token: str) -> tuple[str, str]:
        """Exchange an approved token for ``(session_key, username)``; ``TokenPending`` until it is approved."""
        data = self._call("auth.getSession", {"token": token}, signed=True)
        session = data.get("session") or {}
        key = str(session.get("key") or "")
        name = str(session.get("name") or "")
        if not key:
            raise SourceError("The server returned no session key")
        return key, name
