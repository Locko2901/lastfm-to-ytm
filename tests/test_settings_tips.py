"""Settings' explanations: each one a tip (data-docs, linked to the setting's entry in the docs) or kept in sight (data-stays)."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from web.services.env import SETTINGS_DOCS, SETTINGS_RESTART, docs_anchor, playlist_docs, setting_docs

ROOT = Path(__file__).resolve().parent.parent
EXPLANATION = re.compile(r'<(?:span|p|div)\b[^>]*\bclass="(?:form-hint|settings-help)\b[^"]*"[^>]*>', re.S)


@pytest.mark.parametrize(("name", "element_id", "at_least"), [("Settings", "settingsModal", 75), ("the playlist dialog", "customPlaylistModal", 24)])
def test_every_explanation_is_a_tip_or_stays_in_sight(rendered, name, element_id, at_least):
    tags = EXPLANATION.findall(rendered(element_id))
    assert len(tags) >= at_least, name
    unmarked = [tag for tag in tags if "data-docs=" not in tag and "data-stays" not in tag]
    assert unmarked == [], f"{name}: mark each explanation, data-docs for a tip, data-stays for what tells the current state"


def test_every_custom_playlist_field_the_dialog_links_has_its_anchor_in_the_docs(rendered):
    anchors = re.findall(r'data-docs="tag-playlists#(playlist-[a-z0-9-]+)"', rendered("customPlaylistModal"))
    assert len(anchors) >= 20
    docs = (ROOT / "docs" / "tag-playlists.md").read_text(encoding="utf-8")
    assert [anchor for anchor in anchors if f'id="{anchor}"' not in docs] == []
    assert playlist_docs("filters.min_plays") == "tag-playlists#playlist-filters-min-plays"


def test_every_setting_has_a_docs_page_and_the_form_names_known_settings(rendered):
    assert set(SETTINGS_DOCS) == set(SETTINGS_RESTART)
    form = rendered("settingsForm")
    named = re.findall(r'\bname="([A-Z0-9_]+)"', form)
    assert named
    assert [key for key in named if key not in SETTINGS_DOCS] == []
    linked = set(re.findall(r'data-docs="([a-z-]+#[a-z0-9-]+)"', form))
    assert {setting_docs(key) for key in ("LIMIT", "RECENCY_PLAY_WEIGHT", "SCROBBLER_POLL_MINUTES")} <= linked
    assert setting_docs("RECENCY_PLAY_WEIGHT") == "configuration#recency-play-weight"
    assert docs_anchor("AUTO_SYNC_CRON") == "auto-sync-cron"


def test_every_settings_anchor_is_on_its_docs_page():
    missing = []
    for key, page in SETTINGS_DOCS.items():
        source = (ROOT / "docs" / f"{page}.md").read_text(encoding="utf-8")
        if f'id="{docs_anchor(key)}"' not in source:
            missing.append(f"{page}.md: {key}")
    assert missing == []
