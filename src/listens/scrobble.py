from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Scrobble:
    """One listen (a scrobble): artist, track, album and when it was played."""

    artist: str
    track: str
    album: str
    ts: int
