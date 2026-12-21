"""What every listen source offers: the ``ListenSource`` interface, its capabilities, and the shared types and errors.

A listen source is where the app reads a user's listening history (for the
playlists and the local history DB) and where the history scrobbler reads
recent listens and now playing and sends its plays. ListenBrainz and the
Audioscrobbler servers (Libre.fm, Last.fm) implement it; ``Capabilities``
tells the callers what differs between them.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from typing import Protocol, TypeVar

from ..cache import track_id
from ..listens.scrobble import Scrobble

SUPPORTED = "supported"
EXPERIMENTAL = "experimental"
UNSUPPORTED = "unsupported"

CONNECT_TOKEN = "token"
CONNECT_WEB = "web"

MAX_SCROBBLE_AGE_SECONDS = 14 * 24 * 3600
"""The oldest play Last.fm takes (14 days): its ``max_age_seconds``, and the scrobbler's default."""


@dataclass(frozen=True, slots=True)
class Capabilities:
    """What a source can do and what its rules are.

    ``max_age_seconds`` is how old a play may be to be accepted (None: no
    limit). ``answers_per_play`` says whether a submit tells, per play, whether
    it was accepted and under which names; without it every play of a
    successful submit counts as accepted under the names that were sent.
    ``daily_limit_code`` is the ignored code meaning "daily limit reached, try
    later", when the source has one. ``reports_stored_at`` says whether its
    listens tell when the source stored them (``Scrobble.stored_at``), which is
    how the scrobbler sees that the source is behind.
    """

    name: str
    label: str
    status: str
    connect: str
    batch_size: int
    max_age_seconds: int | None = None
    answers_per_play: bool = False
    daily_limit_code: int | None = None
    reports_stored_at: bool = False


@dataclass(frozen=True, slots=True)
class NowPlaying:
    """The track a source currently shows as playing for the user."""

    artist: str
    track: str
    album: str
    image: str = ""


@dataclass(frozen=True, slots=True)
class SubmitEntry:
    """One play to submit."""

    artist: str
    track: str
    timestamp: int
    album: str = ""
    duration: int | None = None


@dataclass(frozen=True, slots=True)
class SubmitOutcome:
    """What the source did with one submitted play.

    ``ignored_code`` is 0 for an accepted play. ``artist`` and ``track`` are the
    names the source recorded (corrected by the server, or as sent).
    """

    accepted: bool
    ignored_code: int
    ignored_message: str
    artist: str
    track: str


class SourceError(Exception):
    """A call that failed for good (bad request, rejected parameters)."""

    def __init__(self, message: str, code: int | None = None):
        super().__init__(message)
        self.code = code


class SourceUnavailable(SourceError):
    """The source could not be reached or stayed unavailable after every retry."""


class SourceAuthError(SourceError):
    """The credentials were rejected: the user revoked them or they are invalid."""


class TooManyListens(SourceError):
    """A time range holds more listens than one check may read."""


class TokenPending(SourceError):
    """The approval token exists but the user has not approved it yet."""


class ListenSource(Protocol):
    """A user's listening history at one service, and the place the scrobbler sends to."""

    @property
    def capabilities(self) -> Capabilities:
        """What this source can do."""

    @property
    def user(self) -> str:
        """The account whose listens are read."""

    def history(self, since: int | None = None, *, max_listens: int = 0) -> Iterator[list[Scrobble]]:
        """Yield the listens newer than ``since`` (the whole history when None), oldest first, in pages.

        ``max_listens`` caps the total (0: no cap). Oldest first, a cap keeps
        the oldest listens, and a read that stops anywhere (a stopped sync, a
        restart, a source that fails) has stored the oldest ones: a caller
        that goes on after the newest listen it stored misses none (``capped``).
        """

    def recent(self) -> Iterator[list[Scrobble]]:
        """Yield pages of listens from the newest backwards, until the caller stops."""

    def listens_between(self, start: int, end: int) -> list[Scrobble]:
        """Every listen from ``start`` to ``end`` (both included), newest first.

        Raises ``TooManyListens`` when the range holds more than one check may read.
        """

    def now_playing(self) -> NowPlaying | None:
        """The user's now playing track, if the source shows one."""

    def submit(self, entries: Sequence[SubmitEntry]) -> list[SubmitOutcome]:
        """Send up to ``capabilities.batch_size`` plays; one outcome per play, in order."""


def capped(pages: Iterable[list[Scrobble]], max_listens: int) -> Iterator[list[Scrobble]]:
    """``pages`` (oldest first) in chunks of whole seconds, cut to ``max_listens`` listens in all (0: no cap).

    A chunk never ends inside a second, so a read that stops after any chunk,
    or at the cap, has stored every listen up to the newest one stored, and a
    read that goes on after that one misses none. The listens of a page's
    last second wait for the next page (which may go on with that second);
    the cut takes the other listens of the second it ends in too. No page is
    read past the one the cut ends in, unless it ends in that page's last
    second.
    """
    taken = 0
    second: list[Scrobble] = []
    for page in pages:
        chunk: list[Scrobble] = []
        for listen in page:
            if second and listen.ts != second[0].ts:
                chunk += second
                second = []
                if 0 < max_listens <= taken:
                    yield chunk
                    return
            second.append(listen)
            taken += 1
        if chunk:
            yield chunk
    if second:
        yield second


def between(pages: Iterable[list[Scrobble]], start: int, end: int) -> list[Scrobble]:
    """The listens of ``pages`` from ``start`` to ``end`` (both included), newest first."""
    found = [s for page in pages for s in page if start <= s.ts <= end]
    return sorted(found, key=lambda s: -s.ts)


def check_batch(entries: Sequence[SubmitEntry], size: int, call: str) -> bool:
    """Whether a submit has plays to send; more than ``size`` plays is a ``ValueError`` (``call`` names the API call)."""
    if len(entries) > size:
        raise ValueError(f"{call} takes at most {size} plays per call")
    return bool(entries)


Item = TypeVar("Item")


def iter_batches(items: Sequence[Item], size: int) -> list[Sequence[Item]]:
    """Split ``items`` into consecutive chunks of at most ``size`` (at least 1)."""
    size = max(1, size)
    return [items[i : i + size] for i in range(0, len(items), size)]


def recent_with_diversity(
    source: ListenSource,
    target_unique: int = 100,
    max_raw_limit: int = 1000,
    max_consecutive_empty: int = 3,
) -> list[Scrobble]:
    """Read recent listens until ``target_unique`` distinct tracks, ``max_raw_limit`` listens, or no more variety.

    Stops early after ``max_consecutive_empty`` pages that add no new track.
    """
    listens: list[Scrobble] = []
    seen: set[tuple[str, str]] = set()
    empty_pages = 0
    for page in source.recent():
        if not page:
            break
        before = len(seen)
        for s in page:
            if len(listens) >= max_raw_limit:
                break
            listens.append(s)
            seen.add(track_id(s.artist, s.track))
        if len(seen) >= target_unique or len(listens) >= max_raw_limit:
            break
        empty_pages = empty_pages + 1 if len(seen) == before else 0
        if empty_pages >= max_consecutive_empty:
            break
    return listens


def unique_new(page: Sequence[Scrobble], seen: set[tuple[int, str, str]]) -> list[Scrobble]:
    """The listens of ``page`` not in ``seen`` (by time, artist and track), adding them to ``seen``."""
    fresh: list[Scrobble] = []
    for s in page:
        key = (s.ts, s.artist, s.track)
        if key not in seen:
            seen.add(key)
            fresh.append(s)
    return fresh
