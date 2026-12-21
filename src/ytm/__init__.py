"""YouTube Music API wrapper."""

from .client import build_oauth_client
from .operations import (
    add_items_fallback,
    create_playlist_with_items,
    get_existing_playlist_by_name,
    get_or_rename_playlist,
)
from .retry import retry_with_backoff
from .session import is_signed_out
from .urls import ytm_playlist_url, ytm_watch_url

__all__ = [
    "add_items_fallback",
    "build_oauth_client",
    "create_playlist_with_items",
    "get_existing_playlist_by_name",
    "get_or_rename_playlist",
    "is_signed_out",
    "retry_with_backoff",
    "ytm_playlist_url",
    "ytm_watch_url",
]
