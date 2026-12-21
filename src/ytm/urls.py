"""Addresses of tracks and playlists on YouTube Music."""

from __future__ import annotations

YTM_URL = "https://music.youtube.com"


def ytm_watch_url(video_id: str) -> str:
    """A track's page on YouTube Music."""
    return f"{YTM_URL}/watch?v={video_id}"


def ytm_playlist_url(playlist_id: str) -> str:
    """A playlist's page on YouTube Music."""
    return f"{YTM_URL}/playlist?list={playlist_id}"
