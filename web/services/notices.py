"""The dashboard's standing notices: the unsupported Last.fm preset, and an image pulled under its 2.x name."""

from __future__ import annotations

import os
from datetime import date
from typing import Any

from src.sources import SOURCE_LASTFM

IMAGE = "ghcr.io/locko2901/scrobble-sync"
DOCKERHUB_IMAGE = "lockooo/scrobble-sync"
LEGACY_IMAGE_NAMES = ("lastfm-to-ytm",)
# The last day CI publishes under the 2.x names (LEGACY_UNTIL in .github/workflows/ci.yml).
LEGACY_IMAGE_UNTIL = date(2027, 3, 31)


def legacy_image_notice(published_image: str | None = None) -> dict[str, Any] | None:
    """The old-name notice when this container's image was published under a 2.x name, else None."""
    image = published_image if published_image is not None else os.getenv("SCROBBLE_SYNC_IMAGE", "")
    name = image.rsplit("/", 1)[-1].split(":", 1)[0]
    if name not in LEGACY_IMAGE_NAMES:
        return None
    return {"image": image, "until": LEGACY_IMAGE_UNTIL.isoformat(), "new_image": IMAGE, "new_dockerhub_image": DOCKERHUB_IMAGE}


def dashboard_notices(scrobble_source: str | None) -> dict[str, Any]:
    """What the dashboard shows above the tabs."""
    return {
        "source": scrobble_source or "",
        "unsupported_source": scrobble_source == SOURCE_LASTFM,
        "legacy_image": legacy_image_notice(),
    }
