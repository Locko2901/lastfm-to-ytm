"""Tags and similar tracks from ListenBrainz and MusicBrainz, for every listen source.

A track is found by its MusicBrainz recording: through ListenBrainz's mapper
when a ListenBrainz token is set (50 tracks per request), else through the
MusicBrainz search (one request per second, as MusicBrainz asks); when that
finds nothing, a second search asks for the title the duplicate rule compares
(no "feat.", brackets or leading artist name) by the first credited artist. A
match only counts when the app's own duplicate rule says it is the same track
(same title, a shared artist, the same version). Found and missing recordings
are cached, so each track is looked up once (a miss again after a week).

Tags come from ListenBrainz's copy of the MusicBrainz tags: the recording's
and its release group's, and its artist's as well. A track with no recording
takes its artist's tags when MusicBrainz knows the artist. Their counts are
votes, so the minimum is a share of the top tag's votes.
"""

from __future__ import annotations

import logging
import re
import time
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlencode

import requests

from ..cache import JSONCache
from ..scrobbler.matching import MATCH, artist_keys, compare, track_key
from ..search.normalization import RE_ARTIST_SPLIT, match_key, strip_feat_clauses, tokens
from ..search.queries import title_core
from .base import SourceError
from .http import Pacer, header_seconds, pacer_for, user_agent
from .listenbrainz import LABS_URL, ListenBrainzClient

log = logging.getLogger(__name__)

MUSICBRAINZ_SITE = "https://musicbrainz.org"
MUSICBRAINZ_URL = f"{MUSICBRAINZ_SITE}/ws/2"
MUSICBRAINZ_INTERVAL_SECONDS = 1.1
SEARCH_LIMIT = 15
MIN_ARTIST_SCORE = 90
FOUND_TTL_DAYS = 180
MISSING_TTL_DAYS = 7
SIMILAR_RECORDINGS_ALGORITHM = "session_based_days_7500_session_300_contribution_5_threshold_15_limit_50_skip_30_top_n_listeners_1000"

TRACK = "track"
ARTIST = "artist"
PROVIDER = "musicbrainz"
LOOKUP_VERSION = 2
"""How tracks are looked up and their tags picked: 2 adds the cleaned second search and the artist's tags
(merged with the track's, and for tracks with no recording). Misses and tag cache entries of an older
version are looked up again."""

_LUCENE_SPECIAL = re.compile(r'([+\-!(){}\[\]^"~*?:\\/]|&&|\|\|)')


@dataclass(frozen=True, slots=True)
class Recording:
    """A MusicBrainz recording a track was matched to."""

    mbid: str
    artist_mbids: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class TrackTags:
    """The tags of one track, and whether a recording matched it (``found`` false: its artist's tags, if any)."""

    found: bool
    tags: list[dict[str, Any]]


def _lucene(text: str) -> str:
    return _LUCENE_SPECIAL.sub(r"\\\1", text)


def _younger_than(stamp: Any, days: int) -> bool:
    """Whether the ISO time ``stamp`` is less than ``days`` old (False when it is not a time)."""
    try:
        at = datetime.fromisoformat(str(stamp))
    except ValueError:
        return False
    return datetime.now(UTC) - at < timedelta(days=days)


def _version(entry: Mapping[str, Any]) -> int:
    """The ``LOOKUP_VERSION`` a cache entry was made with (1 for entries from before versions)."""
    try:
        return int(entry.get("version") or 1)
    except (TypeError, ValueError):
        return 1


def current_entry(entry: Mapping[str, Any]) -> bool:
    """Whether a tag cache entry stands as it is.

    It must hold MusicBrainz's tags of the current ``LOOKUP_VERSION`` and, for
    a track with no recording, be younger than ``MISSING_TTL_DAYS``.
    """
    if entry.get("provider") != PROVIDER or _version(entry) < LOOKUP_VERSION:
        return False
    return bool(entry.get("found", True)) or _younger_than(entry.get("timestamp"), MISSING_TTL_DAYS)


def cleaned_query(artist: str, title: str) -> tuple[str, str] | None:
    """The first credited artist and the title the duplicate rule compares, for the second search.

    None when that would ask the same as the first search.
    """
    first = next((p.strip() for p in RE_ARTIST_SPLIT.split(artist) if p.strip()), artist)
    clean = title_core(title, tokens(strip_feat_clauses(artist))) or title
    if match_key(first) == match_key(artist) and match_key(clean) == match_key(title):
        return None
    return first, clean


def same_track(artist: str, title: str, other_artists: Sequence[str], other_title: str) -> bool:
    """The app's duplicate rule: the same title, a shared artist, the same version."""
    return compare(track_key(artist, title), track_key(list(other_artists), other_title)) == MATCH


MbTransport = Callable[[str, Mapping[str, str]], tuple[int, Any, Mapping[str, str]]]
"""``(url, params) -> (status, payload, headers)``."""


def requests_mb_transport(session: requests.Session | None = None) -> MbTransport:
    """A MusicBrainz transport through ``session`` (a new one when None)."""
    sender = session or requests.Session()

    def send(url: str, params: Mapping[str, str]) -> tuple[int, Any, Mapping[str, str]]:
        resp = sender.get(url, params=dict(params), headers={"User-Agent": user_agent(), "Accept": "application/json"}, timeout=30)
        try:
            payload = resp.json()
        except ValueError:
            payload = None
        return resp.status_code, payload, dict(resp.headers)

    return send


class MusicBrainzSearch:
    """The MusicBrainz search for recordings and artists, at most one request per second per process."""

    def __init__(
        self,
        *,
        transport: MbTransport | None = None,
        pacer: Pacer | None = None,
        sleep: Callable[[float], None] = time.sleep,
        max_retries: int = 3,
    ):
        self._transport = transport or requests_mb_transport()
        self._pacer = pacer or pacer_for("musicbrainz.org", MUSICBRAINZ_INTERVAL_SECONDS)
        self._sleep = sleep
        self.max_retries = max(1, max_retries)

    def _get(self, entity: str, query: str) -> dict[str, Any]:
        params = {"query": query, "limit": str(SEARCH_LIMIT), "fmt": "json"}
        problem = ""
        for attempt in range(1, self.max_retries + 1):
            self._pacer.wait()
            try:
                status, payload, headers = self._transport(f"{MUSICBRAINZ_URL}/{entity}", params)
            except requests.RequestException as e:
                problem = f"network error: {e}"
                wait = 5.0 * attempt
            else:
                if status == 200 and isinstance(payload, dict):
                    return payload
                if status in (429, 503) or status >= 500:
                    problem = f"HTTP {status}"
                    wait = header_seconds(headers, "Retry-After") or 5.0 * attempt
                    self._pacer.hold(wait)
                else:
                    raise SourceError(f"MusicBrainz answered HTTP {status}", status)
            if attempt < self.max_retries:
                # Said at INFO so a slow lookup doesn't look stuck in the sync console.
                if problem.startswith("HTTP"):
                    log.info("MusicBrainz is busy (%s), waiting %s s", problem, f"{wait:g}")
                else:
                    log.info("MusicBrainz did not answer (%s), waiting %s s", problem, f"{wait:g}")
                self._sleep(wait)
        raise SourceError(f"MusicBrainz search failed after {self.max_retries} attempts: {problem}")

    def recording(self, artist: str, title: str) -> Recording | None:
        """The best recording of ``title`` by ``artist`` that is the same track, preferring the one on most releases.

        When the search finds none, a second one asks for the cleaned title by
        the first credited artist (see ``cleaned_query``); the same-track rule
        still decides against the names as given.
        """
        found = self._pick(self._recordings(artist, title), artist, title)
        query = cleaned_query(artist, title) if found is None else None
        if query is not None:
            found = self._pick(self._recordings(*query), artist, title)
        return found

    def _recordings(self, artist: str, title: str) -> list[dict[str, Any]]:
        data = self._get("recording", f'recording:"{_lucene(title)}" AND artist:"{_lucene(artist)}"')
        return [r for r in data.get("recordings") or [] if isinstance(r, dict)]

    @staticmethod
    def _pick(recordings: Iterable[Mapping[str, Any]], artist: str, title: str) -> Recording | None:
        """The recording that is the same track as ``title`` by ``artist`` and on most releases, or None."""
        best: tuple[int, int, Mapping[str, Any]] | None = None
        for rec in recordings:
            credits = [c for c in rec.get("artist-credit") or [] if isinstance(c, dict)]
            names = [str(c.get("name") or "") for c in credits] + [str((c.get("artist") or {}).get("name") or "") for c in credits]
            if not same_track(artist, title, [n for n in names if n], str(rec.get("title") or "")):
                continue
            rank = (len(rec.get("releases") or []), int(rec.get("score") or 0))
            if best is None or rank > best[:2]:
                best = (*rank, rec)
        if best is None:
            return None
        rec = best[2]
        artists = tuple(str((c.get("artist") or {}).get("id") or "") for c in rec.get("artist-credit") or [] if isinstance(c, dict))
        return Recording(mbid=str(rec["id"]), artist_mbids=tuple(a for a in artists if a))

    def artist(self, name: str) -> str | None:
        """The MBID of the artist called ``name`` (the best scored exact name or alias, score 90 or more), or None.

        Exact means the same artist keys: "Ren" is not "Ren & Stimpy", whose name only contains it.
        """
        data = self._get("artist", f'artist:"{_lucene(name)}"')
        wanted = artist_keys(name)
        for found in data.get("artists") or []:
            if int(found.get("score") or 0) < MIN_ARTIST_SCORE:
                continue
            names = [str(found.get("name") or "")] + [str(a.get("name") or "") for a in found.get("aliases") or [] if isinstance(a, dict)]
            if any(artist_keys(n) == wanted for n in names if n):
                return str(found["id"])
        return None


class MbidCache(JSONCache[Any]):
    """Which MusicBrainz recording (or artist) a name was matched to, and which names had none (for a week).

    Entries of an older ``LOOKUP_VERSION`` are searched again once: recording
    misses (the second search is new) and artists (the exact name rule is).
    """

    def __init__(self, cache_file: str):
        super().__init__(cache_file)
        self._load()

    @staticmethod
    def _key(kind: str, *parts: str) -> str:
        return f"{kind}:" + "|".join(p.strip().lower() for p in parts)

    @staticmethod
    def _fresh(kind: str, entry: Mapping[str, Any]) -> bool:
        found = bool(entry.get("mbid"))
        if (kind == "artist" or not found) and _version(entry) < LOOKUP_VERSION:
            return False
        return _younger_than(entry.get("at"), FOUND_TTL_DAYS if found else MISSING_TTL_DAYS)

    def lookup(self, kind: str, *parts: str) -> tuple[bool, dict[str, Any]]:
        """``(known, entry)``: known is False when the name was never looked up or its entry expired."""
        entry = self._cache.get(self._key(kind, *parts))
        if not isinstance(entry, dict) or not self._fresh(kind, entry):
            return False, {}
        return True, entry

    def store(self, kind: str, parts: Sequence[str], mbid: str | None, artists: Sequence[str] = ()) -> None:
        """Remember a match (or that there was none); call ``save`` to write."""
        entry = {"mbid": mbid or "", "artists": list(artists), "at": datetime.now(UTC).isoformat(), "version": LOOKUP_VERSION}
        self._cache[self._key(kind, *parts)] = entry

    def save(self) -> None:
        """Write the cache."""
        self._save()

    def tag_links(self, artist: str, title: str) -> dict[str, str]:
        """Where to tag a track on musicbrainz.org, from what this cache knows (no lookup).

        ``artist``: the artist's tags page (one artist tag reaches all of its
        tracks); ``track``: the recording's tags page; ``search``: a search for
        the artist, when the cache knows neither.
        """
        found, rec = self.lookup("recording", artist, title)
        if found and rec.get("mbid"):
            artist_mbid = next((str(a) for a in rec.get("artists") or [] if a), "")
        else:
            rec = {}
            known, entry = self.lookup("artist", artist)
            artist_mbid = str(entry.get("mbid") or "") if known else ""
        links: dict[str, str] = {}
        if artist_mbid:
            links["artist"] = f"{MUSICBRAINZ_SITE}/artist/{artist_mbid}/tags"
        if rec:
            links["track"] = f"{MUSICBRAINZ_SITE}/recording/{rec['mbid']}/tags"
        if not links:
            links["search"] = f"{MUSICBRAINZ_SITE}/search?{urlencode({'query': artist, 'type': 'artist', 'method': 'indexed'})}"
        return links


def select_tags(groups: Iterable[Iterable[Mapping[str, Any]]], source: str, min_share: float) -> list[dict[str, Any]]:
    """Merge tag lists (votes add up), keep those with at least ``min_share`` of the top tag's votes, most voted first."""
    votes: dict[str, int] = {}
    genre: dict[str, bool] = {}
    for group in groups:
        for tag in group or []:
            name = str(tag.get("tag") or "").strip().lower()
            if not name:
                continue
            try:
                count = int(tag.get("count") or 0)
            except (TypeError, ValueError):
                count = 0
            votes[name] = votes.get(name, 0) + max(count, 1)
            genre[name] = genre.get(name, False) or bool(tag.get("genre_mbid"))
    if not votes:
        return []
    floor = max(1.0, max(votes.values()) * min_share)
    kept = [{"name": n, "count": c, "source": source, "genre": genre[n]} for n, c in votes.items() if c >= floor]
    return sorted(kept, key=lambda t: (-int(t["count"]), str(t["name"])))


def tags_of(metadata: Mapping[str, Any], min_share: float) -> list[dict[str, Any]]:
    """Tags of a recording's or an artist's metadata: the recording's and its release group's, then the artist's ones the track has not.

    The minimum share applies to each level on its own, so an artist tag counts
    however many votes the track's own tags have.
    """
    tag = metadata.get("tag") or {}
    track = select_tags([tag.get("recording") or [], tag.get("release_group") or []], TRACK, min_share)
    names = {t["name"] for t in track}
    return track + [t for t in select_tags([tag.get("artist") or []], ARTIST, min_share) if t["name"] not in names]


class Metadata:
    """Tags and similar tracks for (artist, title) pairs, whatever the listen source is."""

    def __init__(
        self,
        listenbrainz: ListenBrainzClient,
        musicbrainz: MusicBrainzSearch,
        cache: MbidCache,
        *,
        labs: ListenBrainzClient | None = None,
        min_share: float = 0.10,
    ):
        self.lb = listenbrainz
        self.mb = musicbrainz
        self.cache = cache
        self.labs = labs or ListenBrainzClient("", api_url=LABS_URL)
        self.min_share = min_share

    def recordings(self, tracks: Sequence[tuple[str, str]], progress: Callable[[], None] | None = None) -> dict[tuple[str, str], Recording | None]:
        """The recording of every ``(artist, title)``, None when none matches; cached ones first, then lookups.

        ``progress`` is called once for every track looked up (not for cached ones).
        """
        result: dict[tuple[str, str], Recording | None] = {}
        todo: list[tuple[str, str]] = []
        for artist, title in tracks:
            key = (artist, title)
            if key in result:
                continue
            known, entry = self.cache.lookup("recording", artist, title)
            if known:
                result[key] = Recording(entry["mbid"], tuple(entry.get("artists") or ())) if entry.get("mbid") else None
            else:
                result[key] = None
                todo.append(key)
        if not todo:
            return result
        found = self._lookup_listenbrainz(todo) if self.lb.token else {}
        try:
            for key in todo:
                rec = found.get(key)
                if rec is None:
                    try:
                        rec = self.mb.recording(*key)
                    except SourceError as e:
                        log.info("MusicBrainz search failed for %s, %s: %s", key[0], key[1], e)
                        if progress is not None:
                            progress()
                        continue
                result[key] = rec
                self.cache.store("recording", key, rec.mbid if rec else None, rec.artist_mbids if rec else ())
                if progress is not None:
                    progress()
        finally:
            self.cache.save()
        return result

    def _lookup_listenbrainz(self, todo: Sequence[tuple[str, str]]) -> dict[tuple[str, str], Recording]:
        found: dict[tuple[str, str], Recording] = {}
        for i in range(0, len(todo), 50):
            chunk = list(todo[i : i + 50])
            try:
                results = self.lb.lookup_recordings(chunk)
            except SourceError as e:
                log.info("ListenBrainz lookup failed, using the MusicBrainz search: %s", e)
                return found
            for (artist, title), res in zip(chunk, results, strict=False):
                mbid = str(res.get("recording_mbid") or "")
                if mbid and same_track(artist, title, [str(res.get("artist_credit_name") or "")], str(res.get("recording_name") or "")):
                    found[(artist, title)] = Recording(mbid, tuple(str(a) for a in res.get("artist_mbids") or []))
        return found

    def tags(self, tracks: Sequence[tuple[str, str]], progress: Callable[[], None] | None = None) -> dict[tuple[str, str], TrackTags]:
        """Tags of every track (an empty list when MusicBrainz has none); a track with no recording takes its artist's.

        ``progress`` is called once for every recording looked up (see ``recordings``).
        """
        recs = self.recordings(tracks, progress)
        meta = self.lb.metadata("recording", sorted({r.mbid for r in recs.values() if r is not None}), inc="tag")
        unknown = sorted({artist for (artist, _title), rec in recs.items() if rec is None})
        if unknown:
            log.info("Looking up the artists of tracks MusicBrainz doesn't know (%d)", len(unknown))
        artist_mbids = {name: self.artist_mbid(name) for name in unknown}
        artist_meta = self.lb.metadata("artist", sorted({m for m in artist_mbids.values() if m}), inc="tag")
        out: dict[tuple[str, str], TrackTags] = {}
        for key, rec in recs.items():
            if rec is not None:
                out[key] = TrackTags(True, tags_of(meta.get(rec.mbid) or {}, self.min_share))
            else:
                out[key] = TrackTags(False, tags_of(artist_meta.get(artist_mbids.get(key[0]) or "") or {}, self.min_share))
        return out

    def artist_mbid(self, name: str) -> str | None:
        """The MBID of an artist by name (cached)."""
        known, entry = self.cache.lookup("artist", name)
        if known:
            return str(entry.get("mbid") or "") or None
        try:
            mbid = self.mb.artist(name)
        except SourceError as e:
            log.info("MusicBrainz artist search failed for %s: %s", name, e)
            return None
        self.cache.store("artist", [name], mbid)
        self.cache.save()
        return mbid

    def similar_tracks(self, artist: str, title: str, limit: int = 40) -> list[dict[str, Any]]:
        """Tracks similar to one track (ListenBrainz Labs), ``match`` scaled to 0..1.

        Labs only knows recordings people listen to; when it knows nothing for
        the matched recording (another release of the song, for example), the
        artist radio of the track's artist stands in.
        """
        rec = self.recordings([(artist, title)]).get((artist, title))
        rows: list[dict[str, Any]] = []
        if rec is not None:
            try:
                rows = self.labs.labs_similar_recordings(rec.mbid, SIMILAR_RECORDINGS_ALGORITHM)
            except SourceError as e:
                log.info("ListenBrainz Labs similar recordings failed for %s, %s: %s", artist, title, e)
        if not rows:
            log.info("No similar recordings for %s, %s; using the artist radio", artist, title)
            return self.similar_artist_tracks(artist)[: max(1, limit)]
        top = max((float(r.get("score") or 0) for r in rows), default=0.0) or 1.0
        out = []
        for r in rows[: max(1, limit)]:
            name, credit = str(r.get("recording_name") or "").strip(), str(r.get("artist_credit_name") or "").strip()
            if name and credit:
                out.append({"artist": credit, "track": name, "match": float(r.get("score") or 0) / top})
        return out

    def similar_artist_tracks(self, artist: str, similar_artists: int = 6, tracks_per_artist: int = 6) -> list[dict[str, Any]]:
        """Popular tracks of artists similar to ``artist`` (ListenBrainz radio), the seed's own tracks left out.

        ``match`` falls from 1.0 with the order ListenBrainz lists the artists in.
        """
        mbid = self.artist_mbid(artist)
        if mbid is None:
            return []
        try:
            radio = self.lb.radio_artist(mbid, similar_artists=similar_artists + 1, recordings_per_artist=tracks_per_artist)
        except SourceError as e:
            log.info("ListenBrainz radio failed for %s: %s", artist, e)
            return []
        picks: list[tuple[float, str]] = []
        rank = 0
        for artist_mbid, recordings in radio.items():
            if artist_mbid == mbid or not isinstance(recordings, list):
                continue
            score = 1.0 / (1 + 0.15 * rank)
            rank += 1
            picks += [(score, str(r.get("recording_mbid") or "")) for r in recordings[:tracks_per_artist] if isinstance(r, dict)]
        meta = self.lb.metadata("recording", [m for _s, m in picks if m], inc="artist")
        out = []
        for score, rec_mbid in picks:
            info = meta.get(rec_mbid) or {}
            name = str((info.get("recording") or {}).get("name") or "").strip()
            credit_info = info.get("artist") or {}
            credit = str(credit_info.get("name") or "").strip()
            credited = {str(a.get("artist_mbid") or "") for a in credit_info.get("artists") or [] if isinstance(a, dict)}
            if name and credit and mbid not in credited:
                out.append({"artist": credit, "track": name, "match": score})
        return out
