"""The dashboard's standing notices: the unsupported Last.fm preset and an image under its 2.x name."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from web.services.notices import LEGACY_IMAGE_UNTIL, dashboard_notices, legacy_image_notice

CI = Path(__file__).resolve().parents[1] / ".github" / "workflows" / "ci.yml"


@pytest.mark.parametrize(
    "image",
    ["ghcr.io/locko2901/lastfm-to-ytm", "ghcr.io/locko2901/lastfm-to-ytm:latest", "ghcr.io/locko2901/lastfm-to-ytm:2.8.3"],
)
def test_an_image_under_the_2x_name_gets_the_notice(image):
    notice = legacy_image_notice(image)
    assert notice["image"] == image
    assert notice["new_image"] == "ghcr.io/locko2901/scrobble-sync"
    assert notice["until"] == LEGACY_IMAGE_UNTIL.isoformat()


@pytest.mark.parametrize("image", ["", "ghcr.io/locko2901/scrobble-sync", "ghcr.io/locko2901/scrobble-sync:3.0.0"])
def test_the_new_name_or_a_local_build_gets_none(image):
    assert legacy_image_notice(image) is None


def test_the_cutoff_date_matches_ci():
    dates = set(re.findall(r'LEGACY_UNTIL: "(\d{4}-\d{2}-\d{2})"', CI.read_text(encoding="utf-8")))
    assert dates == {LEGACY_IMAGE_UNTIL.isoformat()}


def test_only_the_lastfm_preset_is_flagged_unsupported(monkeypatch):
    monkeypatch.delenv("SCROBBLE_SYNC_IMAGE", raising=False)
    assert dashboard_notices("lastfm") == {"source": "lastfm", "unsupported_source": True, "legacy_image": None}
    assert dashboard_notices("listenbrainz")["unsupported_source"] is False
    assert dashboard_notices("librefm")["unsupported_source"] is False
    assert dashboard_notices(None) == {"source": "", "unsupported_source": False, "legacy_image": None}


@pytest.mark.usefixtures("web_paths")
def test_the_dashboard_shows_both_notices(client, monkeypatch):
    from web.services import dashboard

    monkeypatch.setattr(dashboard, "get_scrobble_source", lambda: "lastfm")
    monkeypatch.setenv("SCROBBLE_SYNC_IMAGE", "ghcr.io/locko2901/lastfm-to-ytm")
    page = client.get("/").get_data(as_text=True)

    assert 'id="unsupportedSourceNotice"' in page
    assert 'id="legacyImageNotice"' in page
    assert "ghcr.io/locko2901/lastfm-to-ytm" in page
    assert "Docker Hub" not in page
    assert 'data-listen-source="lastfm"' in page


@pytest.mark.usefixtures("web_paths")
def test_the_dashboard_shows_no_notice_on_listenbrainz_and_the_new_image(client, monkeypatch):
    from web.services import dashboard

    monkeypatch.setattr(dashboard, "get_scrobble_source", lambda: "listenbrainz")
    monkeypatch.setenv("SCROBBLE_SYNC_IMAGE", "ghcr.io/locko2901/scrobble-sync")
    page = client.get("/").get_data(as_text=True)

    assert "standing-notice" not in page
    assert 'data-listen-source="listenbrainz"' in page
