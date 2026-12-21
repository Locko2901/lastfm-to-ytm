"""The ListenBrainz client: history, the scrobbler's reads and writes, the token check.

Reads need no token; the submit and the history export do. A call goes out at
most once per second per process (ListenBrainz asks every client for that),
and a 429 or a used up rate limit window holds every call until the window
resets (``X-RateLimit-Reset-In``).

The whole history comes from ListenBrainz's export (a ZIP of the user's
listens), as ListenBrainz asks; the listens endpoint is only paged for recent
listens and for the time after the last sync.
"""

from __future__ import annotations

import io
import json
import logging
import re
import shutil
import tempfile
import time
import zipfile
from collections.abc import Callable, Iterator, Mapping, Sequence
from typing import Any
from urllib.parse import quote

import requests

from ..listens.scrobble import Scrobble
from .base import (
    CONNECT_TOKEN,
    SUPPORTED,
    Capabilities,
    NowPlaying,
    SourceAuthError,
    SourceError,
    SourceUnavailable,
    SubmitEntry,
    SubmitOutcome,
    TooManyListens,
    between,
    capped,
    check_batch,
    iter_batches,
    unique_new,
)
from .http import (
    CLIENT_NAME,
    JsonResponse,
    Pacer,
    Retry,
    app_version,
    doubling,
    header_seconds,
    json_of,
    pacer_for,
    retry_call,
    send_json,
    user_agent,
)
from .names import LISTENBRAINZ_API_URL, SOURCE_LISTENBRAINZ

log = logging.getLogger(__name__)

PAGE_SIZE = 1000
SUBMIT_BATCH_SIZE = 50
MAX_RANGE_PAGES = 25
MIN_CALL_INTERVAL_SECONDS = 1.0
EXPORT_TIMEOUT_SECONDS = 300
EXPORT_POLL_FIRST_SECONDS = 30
EXPORT_POLL_MAX_SECONDS = 120
EXPORT_WAIT_SECONDS = 20 * 60
LOOKUP_BATCH_SIZE = 50
METADATA_BATCH_SIZE = 50
LABS_URL = "https://labs.api.listenbrainz.org"
MUSIC_SERVICE = "music.youtube.com"
MEDIA_PLAYER = "YouTube Music"

CAPABILITIES = Capabilities(
    name=SOURCE_LISTENBRAINZ,
    label="ListenBrainz",
    status=SUPPORTED,
    connect=CONNECT_TOKEN,
    batch_size=SUBMIT_BATCH_SIZE,
    reports_stored_at=True,
)


Transport = Callable[[str, str, Mapping[str, str], Any, Mapping[str, str]], JsonResponse]
"""``(method, url, params, json_body, headers) -> JsonResponse``."""


def session_transport(session: requests.Session) -> Transport:
    """A transport that sends through ``session`` (e.g. an IPv4-only one); an export download is spooled to a file."""

    def send(method: str, url: str, params: Mapping[str, str], body: Any, headers: Mapping[str, str]) -> JsonResponse:
        if url.endswith("/download"):
            return _download(session, method, url, params, headers)
        return send_json(session, method, url, params=dict(params) or None, json=body, headers=headers)

    return send


def _download(session: requests.Session, method: str, url: str, params: Mapping[str, str], headers: Mapping[str, str]) -> JsonResponse:
    """Stream an export archive into a temporary file (an error answer is read as JSON); it sends the User-Agent ``send_json`` would."""
    headers = {"User-Agent": user_agent(), **headers}
    resp = session.request(method, url, params=dict(params) or None, headers=headers, timeout=EXPORT_TIMEOUT_SECONDS, stream=True)
    if resp.status_code == 200:
        spool = tempfile.TemporaryFile()  # noqa: SIM115 (closed by the caller that reads the archive)
        shutil.copyfileobj(resp.raw, spool)
        spool.seek(0)
        return JsonResponse(resp.status_code, None, dict(resp.headers), spool)
    return JsonResponse(resp.status_code, json_of(resp), dict(resp.headers))


def _epoch(value: Any) -> int | None:
    """A whole number of seconds from an API field, or None when it is missing or not a number."""
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def _names(meta: Mapping[str, Any]) -> tuple[str, str, str]:
    """The artist, title and album of a listen's ``track_metadata``, trimmed."""

    def text(key: str) -> str:
        return str(meta.get(key) or "").strip()

    return text("artist_name"), text("track_name"), text("release_name")


def listen_from_json(item: Mapping[str, Any]) -> Scrobble | None:
    """A listen of the API or of an export line, or None without artist, title or time; ``inserted_at`` becomes ``stored_at``."""
    artist, track, album = _names(item.get("track_metadata") or {})
    ts = _epoch(item.get("listened_at") or 0)
    if ts is None or not artist or not track or ts <= 0:
        return None
    return Scrobble(artist=artist, track=track, album=album, ts=ts, stored_at=_epoch(item.get("inserted_at")))


def _listen_items(payload: Any) -> list[Any]:
    """The listens of a listens or playing now answer, as the API sends them."""
    return ((payload or {}).get("payload") or {}).get("listens") or []


def _listens_of(payload: Any) -> list[Scrobble]:
    listens = [listen_from_json(item) for item in _listen_items(payload) if isinstance(item, dict)]
    return [s for s in listens if s is not None]


def _export_month(name: str) -> tuple[int, ...]:
    """The year and month of an export's ``listens/<year>/<month>.jsonl`` file, to read it oldest month first.

    ListenBrainz writes the month without a leading zero, so as text
    ``10.jsonl`` would come before ``2.jsonl``.
    """
    return tuple(int(number) for number in re.findall(r"\d+", name))


class ListenBrainzClient:
    """A user's listens at ListenBrainz (or a server with its API), with the scrobbler's writes."""

    def __init__(
        self,
        user: str,
        token: str = "",
        *,
        api_url: str = LISTENBRAINZ_API_URL,
        max_retries: int = 5,
        transport: Transport | None = None,
        pacer: Pacer | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ):
        self._user = user
        self.token = token
        self.api_url = api_url.rstrip("/")
        self.max_retries = max(1, max_retries)
        self._transport = transport or session_transport(requests.Session())
        self._pacer = pacer or pacer_for(self.api_url, MIN_CALL_INTERVAL_SECONDS)
        self._sleep = sleep

    @property
    def capabilities(self) -> Capabilities:
        """What ListenBrainz can do."""
        return CAPABILITIES

    @property
    def user(self) -> str:
        """The account whose listens are read."""
        return self._user

    def _headers(self, token: str | None = None) -> dict[str, str]:
        """The Authorization header of the client's token (or ``token``); the transport adds the User-Agent."""
        token = self.token if token is None else token
        return {"Authorization": f"Token {token}"} if token else {}

    def _request(
        self,
        method: str,
        path: str,
        *,
        params: Mapping[str, str] | None = None,
        body: Any = None,
        token: str | None = None,
        accept: tuple[int, ...] = (200,),
    ) -> JsonResponse:
        """Send one call, waiting for the pacer and retrying 429, 5xx and network errors.

        Every call here is safe to repeat: reads, and submits (ListenBrainz keeps
        one listen per user, time and track, so a resend changes nothing). The
        backoff doubles from 2 s; a 429 waits as long as ListenBrainz asks and
        holds every call to the host until then.
        """
        url = f"{self.api_url}{path}"
        headers = self._headers(token)

        def judge(resp: JsonResponse, backoff: float) -> JsonResponse | Retry:
            remaining = header_seconds(resp.headers, "X-RateLimit-Remaining")
            reset_in = header_seconds(resp.headers, "X-RateLimit-Reset-In", "Retry-After")
            if remaining is not None and remaining <= 0 and reset_in is not None:
                self._pacer.hold(reset_in)
            if resp.status in accept:
                return resp
            if resp.status == 401:
                raise SourceAuthError(f"ListenBrainz refused the token: {self._message(resp)}", 401)
            if resp.status == 429:
                wait = reset_in if reset_in is not None else backoff
                self._pacer.hold(wait)
                return Retry("HTTP 429 (rate limited)", max(wait, 1.0))
            if resp.status >= 500:
                return Retry(f"HTTP {resp.status}", backoff)
            raise SourceError(f"ListenBrainz answered HTTP {resp.status}: {self._message(resp)}", resp.status)

        return retry_call(
            lambda: self._transport(method, url, params or {}, body, headers),
            judge,
            network_error=lambda e, backoff: Retry(f"network error: {e}", backoff),
            backoff=doubling(2.0),
            pace=self._pacer.wait,
            sleep=self._sleep,
            max_retries=self.max_retries,
            label=f"ListenBrainz {method} {path}",
            logger=log,
        )

    @staticmethod
    def _message(resp: JsonResponse) -> str:
        if isinstance(resp.payload, dict):
            return str(resp.payload.get("error") or resp.payload.get("message") or "")
        return ""

    def _listens_page(self, *, min_ts: int | None = None, max_ts: int | None = None) -> list[Scrobble]:
        params = {"count": str(PAGE_SIZE)}
        if min_ts is not None:
            params["min_ts"] = str(max(0, min_ts))
        if max_ts is not None:
            params["max_ts"] = str(max(0, max_ts))
        resp = self._request("GET", f"/1/user/{quote(self._user, safe='')}/listens", params=params)
        return _listens_of(resp.payload)

    def _backwards(self, start: int | None, end: int | None, max_pages: int | None = None) -> Iterator[list[Scrobble]]:
        """Pages from ``end`` (now when None) back to ``start``, newest first; both bounds included.

        ``max_ts`` is strict, so the next page asks for everything before the
        oldest listen plus that second again, and drops what it already saw.
        """
        seen: set[tuple[int, str, str]] = set()
        cursor = None if end is None else end + 1
        pages = 0
        while True:
            if max_pages is not None and pages >= max_pages:
                raise TooManyListens(f"More than {max_pages * PAGE_SIZE} listens to check")
            page = self._listens_page(min_ts=None if start is None else start - 1, max_ts=cursor)
            pages += 1
            fresh = unique_new(page, seen)
            if not fresh:
                return
            yield fresh
            if len(page) < PAGE_SIZE:
                return
            cursor = min(s.ts for s in page) + 1

    def _forwards(self, since: int) -> Iterator[list[Scrobble]]:
        """Pages of the listens after ``since``, oldest first (``min_ts`` returns the oldest ones after it)."""
        seen: set[tuple[int, str, str]] = set()
        cursor = since
        while True:
            page = self._listens_page(min_ts=cursor)
            fresh = sorted(unique_new(page, seen), key=lambda s: s.ts)
            if not fresh:
                return
            yield fresh
            if len(page) < PAGE_SIZE:
                return
            cursor = max(max(s.ts for s in page) - 1, cursor + 1)

    def history(self, since: int | None = None, *, max_listens: int = 0) -> Iterator[list[Scrobble]]:
        """Yield the listens newer than ``since`` oldest first; the whole history (``since`` None) comes from an export.

        The export needs the token: ListenBrainz asks clients not to page
        through a whole history with the listens endpoint.
        """
        yield from capped(self._export_history() if since is None else self._forwards(since), max_listens)

    def recent(self) -> Iterator[list[Scrobble]]:
        """Yield pages of listens from the newest backwards."""
        yield from self._backwards(None, None)

    def listens_between(self, start: int, end: int) -> list[Scrobble]:
        """Every listen from ``start`` to ``end``, newest first; ``TooManyListens`` past 25,000."""
        return between(self._backwards(start, end, MAX_RANGE_PAGES), start, end)

    def now_playing(self) -> NowPlaying | None:
        """The user's playing now listen, if a client reported one."""
        resp = self._request("GET", f"/1/user/{quote(self._user, safe='')}/playing-now")
        for item in _listen_items(resp.payload):
            meta = (item or {}).get("track_metadata") or {}
            artist, track, album = _names(meta)
            if artist and track:
                info = meta.get("additional_info") or {}
                release = str(info.get("release_mbid") or "").strip()
                image = f"https://coverartarchive.org/release/{release}/front-250" if release else ""
                return NowPlaying(artist=artist, track=track, album=album, image=image)
        return None

    def submit(self, entries: Sequence[SubmitEntry]) -> list[SubmitOutcome]:
        """Send up to 50 plays in one ``submit-listens`` call; every play of an accepted call counts as accepted."""
        if not check_batch(entries, SUBMIT_BATCH_SIZE, "submit"):
            return []
        if not self.token:
            raise SourceAuthError("Not connected to ListenBrainz: no token")
        payload = []
        for entry in entries:
            info: dict[str, Any] = {
                "submission_client": CLIENT_NAME,
                "submission_client_version": app_version(),
                "music_service": MUSIC_SERVICE,
                "media_player": MEDIA_PLAYER,
            }
            if entry.duration:
                info["duration_ms"] = int(entry.duration) * 1000
            meta: dict[str, Any] = {"artist_name": entry.artist, "track_name": entry.track, "additional_info": info}
            if entry.album:
                meta["release_name"] = entry.album
            payload.append({"listened_at": int(entry.timestamp), "track_metadata": meta})
        body = {"listen_type": "single" if len(payload) == 1 else "import", "payload": payload}
        self._request("POST", "/1/submit-listens", body=body)
        return [SubmitOutcome(accepted=True, ignored_code=0, ignored_message="", artist=e.artist, track=e.track) for e in entries]

    def validate_token(self, token: str) -> str | None:
        """The user name a token belongs to, or None when ListenBrainz says it is not valid."""
        resp = self._request("GET", "/1/validate-token", token=token, accept=(200, 400))
        data = resp.payload if isinstance(resp.payload, dict) else {}
        if resp.status != 200 or not data.get("valid"):
            return None
        return str(data.get("user_name") or "") or None

    def lookup_recordings(self, items: Sequence[tuple[str, str]]) -> list[dict[str, Any]]:
        """ListenBrainz's mapper for up to 50 ``(artist, title)`` pairs (needs the token): one result per pair, in order.

        A result without ``recording_mbid`` found nothing.
        """
        if not items:
            return []
        body = {"recordings": [{"artist_name": a, "recording_name": t} for a, t in items[:LOOKUP_BATCH_SIZE]]}
        resp = self._request("POST", "/1/metadata/lookup/", body=body)
        results = resp.payload if isinstance(resp.payload, list) else []
        by_index: dict[int, dict[str, Any]] = {}
        for result in results:
            if isinstance(result, dict) and isinstance(result.get("index"), int):
                by_index[result["index"]] = result
        return [by_index.get(i, {}) for i in range(min(len(items), LOOKUP_BATCH_SIZE))]

    def metadata(self, entity: str, mbids: Sequence[str], inc: str = "tag artist") -> dict[str, Any]:
        """Names, artists and tags of recordings or artists (``entity`` "recording" or "artist") by MBID, keyed by MBID.

        No token needed. ListenBrainz answers recordings keyed by MBID and
        artists as a list; both come back keyed by MBID.
        """
        found: dict[str, Any] = {}
        for batch in iter_batches(mbids, METADATA_BATCH_SIZE):
            chunk = [m for m in batch if m]
            if not chunk:
                continue
            resp = self._request("GET", f"/1/metadata/{entity}/", params={f"{entity}_mbids": ",".join(chunk), "inc": inc})
            if isinstance(resp.payload, dict):
                found.update(resp.payload)
            elif isinstance(resp.payload, list):
                key = f"{entity}_mbid"
                found.update({str(item[key]): item for item in resp.payload if isinstance(item, dict) and item.get(key)})
        return found

    def radio_artist(self, artist_mbid: str, *, similar_artists: int, recordings_per_artist: int) -> dict[str, list[dict[str, Any]]]:
        """ListenBrainz radio for an artist: recordings of the artist and its most similar artists, keyed by artist MBID."""
        params = {
            "mode": "easy",
            "max_similar_artists": str(similar_artists),
            "max_recordings_per_artist": str(recordings_per_artist),
            "pop_begin": "0",
            "pop_end": "100",
        }
        resp = self._request("GET", f"/1/lb-radio/artist/{quote(artist_mbid, safe='')}", params=params)
        return resp.payload if isinstance(resp.payload, dict) else {}

    def labs_similar_recordings(self, recording_mbid: str, algorithm: str) -> list[dict[str, Any]]:
        """Recordings similar to one recording, from the ListenBrainz Labs API (only on the labs address)."""
        resp = self._request("GET", "/similar-recordings/json", params={"recording_mbids": recording_mbid, "algorithm": algorithm})
        return [r for r in resp.payload if isinstance(r, dict)] if isinstance(resp.payload, list) else []

    def _export_history(self) -> Iterator[list[Scrobble]]:
        """The whole history from a ListenBrainz export, oldest month first.

        Reuses a completed or running export, else asks for one; waits for it
        up to ``EXPORT_WAIT_SECONDS`` (the next sync goes on waiting for the
        same export), then streams the ZIP to a temporary file and reads its
        ``listens/<year>/<month>.jsonl`` files in the order of their months.
        """
        if not self.token:
            raise SourceAuthError("Reading the whole ListenBrainz history needs your ListenBrainz token (Settings, General)")
        export = self._find_or_start_export()
        export = self._wait_for_export(export)
        export_id = export.get("export_id")
        resp = self._request("GET", f"/1/export/{export_id}/download")
        if resp.file is None:
            raise SourceError(f"The ListenBrainz export {export_id} could not be downloaded")
        with resp.file as tmp, zipfile.ZipFile(tmp) as archive:
            names = sorted((n for n in archive.namelist() if n.startswith("listens/") and n.endswith(".jsonl")), key=_export_month)
            for name in names:
                listens: list[Scrobble] = []
                with archive.open(name) as raw:
                    for raw_line in io.TextIOWrapper(raw, encoding="utf-8"):
                        line = raw_line.strip()
                        if not line:
                            continue
                        try:
                            item = json.loads(line)
                        except ValueError:
                            continue
                        listen = listen_from_json(item) if isinstance(item, dict) else None
                        if listen is not None:
                            listens.append(listen)
                listens.sort(key=lambda s: s.ts)
                yield listens

    def _find_or_start_export(self) -> dict[str, Any]:
        resp = self._request("GET", "/1/export/list")
        exports = resp.payload if isinstance(resp.payload, list) else []
        for export in exports:
            if not isinstance(export, dict) or export.get("start_time") or export.get("end_time"):
                continue
            if export.get("status") in ("waiting", "in_progress", "completed"):
                log.info("Using the ListenBrainz export %s (%s)", export.get("export_id"), export.get("status"))
                return export
        log.info("Asking ListenBrainz for an export of the whole history (it can take a while)")
        resp = self._request("POST", "/1/export/", body={})
        return resp.payload if isinstance(resp.payload, dict) else {}

    def _wait_for_export(self, export: dict[str, Any]) -> dict[str, Any]:
        export_id = export.get("export_id")
        if export_id is None:
            raise SourceError("ListenBrainz did not return an export")
        waited = 0.0
        delay = float(EXPORT_POLL_FIRST_SECONDS)
        while export.get("status") != "completed":
            if export.get("status") == "failed":
                raise SourceError(f"The ListenBrainz export {export_id} failed: {export.get('progress') or ''}")
            if waited >= EXPORT_WAIT_SECONDS:
                state = export.get("progress") or export.get("status")
                raise SourceUnavailable(f"The ListenBrainz export {export_id} is not ready yet ({state}); the next sync goes on waiting for it")
            self._sleep(delay)
            waited += delay
            delay = min(EXPORT_POLL_MAX_SECONDS, delay * 1.5)
            resp = self._request("GET", f"/1/export/{export_id}")
            export = resp.payload if isinstance(resp.payload, dict) else {}
        return export
