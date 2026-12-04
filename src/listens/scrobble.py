from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Scrobble:
    """One listen (a scrobble): artist, track, album and when it was played.

    ``stored_at`` is when the source stored it, where the source says so
    (ListenBrainz's ``inserted_at``); None elsewhere.
    """

    artist: str
    track: str
    album: str
    ts: int
    stored_at: int | None = None
