"""How far behind the listen source is, and whether the polls around a play rule out another scrobbler.

ListenBrainz stores a finished listen only after its queue, which can run
minutes to hours behind, while a now playing shows at once. A play the
scrobbler would send may still be covered by a listen of another scrobbler
that the source has not stored yet, so such a play waits until the source has
caught up. The rule, the estimate and their limits are explained in
docs/scrobbler.md.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from itertools import pairwise

LAG_MARGIN_SECONDS = 120
MAX_WAIT_SECONDS = 6 * 3600
LAG_SAMPLE_SECONDS = 30 * 60


@dataclass(frozen=True, slots=True)
class StoredListen:
    """A listen the source has stored: ``sent_after`` is a time it was certainly sent after, ``stored_at`` when it was stored."""

    sent_after: float
    stored_at: float


@dataclass(frozen=True, slots=True)
class SourceLag:
    """What the stored listens read so far show about the source's queue.

    ``proven``: the source has stored everything sent before this time (it
    stores listens in the order they arrive, so a stored listen vouches for
    every one sent before it). ``lag``: how far behind the source was at most
    when it stored the newest listen read so far, at ``measured_at``. Both are
    None until a listen with a stored time was read.
    """

    proven: float | None = None
    lag: float | None = None
    measured_at: float | None = None

    def stored_through(self, now: float) -> float | None:
        """Up to when the source has stored everything: the proof, or ``now`` minus the last measured lag, whichever is later.

        None while nothing is known. A source nobody sends to keeps its last
        measured lag: no new listens is no sign of a queue.
        """
        bounds = [b for b in (self.proven, None if self.lag is None else now - self.lag) if b is not None]
        return min(now, max(bounds)) if bounds else None


def observe(state: SourceLag, listens: Iterable[StoredListen], now: float) -> SourceLag:
    """Fold the stored listens of one read into ``state``.

    The proof moves to the latest send time a stored listen vouches for. The
    lag is measured again when the read holds a listen stored after the last
    measurement: the smallest ``stored_at - sent_after`` among the listens
    stored in the half hour up to the newest one. Each is an upper bound and
    the smallest the tightest; a listen sent long after it was played (an
    import, an offline cache) only gives a loose one.
    """
    listens = list(listens)
    if not listens:
        return state
    proven = min(now, max(s.sent_after for s in listens))
    if state.proven is not None:
        proven = max(proven, state.proven)
    newest = max(s.stored_at for s in listens)
    if state.measured_at is not None and newest <= state.measured_at:
        return SourceLag(proven, state.lag, state.measured_at)
    lag = min(s.stored_at - s.sent_after for s in listens if s.stored_at >= newest - LAG_SAMPLE_SECONDS)
    return SourceLag(proven, max(0.0, lag), newest)


def quiet(sightings: Sequence[tuple[float, bool]], start: float, end: float, gap: float) -> bool:
    """True when polls from ``start`` to ``end`` all saw nothing playing, none further than ``gap`` from the next one or from either end.

    ``sightings`` are ``(poll time, anything shown as playing)``. A now playing
    stays shown for its track's length (10 minutes on ListenBrainz when a
    scrobbler sends no length), so polls that close together would have seen
    a real-time scrobbler at work.
    """
    if any(playing for _at, playing in sightings):
        return False
    points = [start, *(at for at, _playing in sightings), end]
    return len(points) > 2 and all(later - earlier <= gap for earlier, later in pairwise(points))
