"""Settings' explanations: each one a tip (data-docs, linked to the setting's entry in the docs) or kept in sight (data-stays)."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from web.services.env import (
    ALL_SETTINGS,
    BOOL_SETTINGS,
    SCROBBLER_SETTINGS,
    SETTINGS_DOCS,
    SETTINGS_REGISTRY,
    SETTINGS_RESTART,
    SWITCH_DEFAULTS,
    SYNC_SCHEDULE_SETTINGS,
    docs_anchor,
    playlist_docs,
    setting_docs,
)

ROOT = Path(__file__).resolve().parent.parent
EXPLANATION = re.compile(r'<(?:span|p|div)\b[^>]*\bclass="(?:form-hint|settings-help)\b[^"]*"[^>]*>', re.S)
# A settings table in the docs (its first column is "Variable" or "Setting") and the key each of its rows describes.
SETTINGS_TABLE = re.compile(r"^[ \t]*\|[ \t]*(?:Variable|Setting)[ \t]*\|.*\n[ \t]*\|[-| :]+\|[ \t]*\n((?:[ \t]*\|.*(?:\n|$))*)", re.M)
ROW_KEY = re.compile(r'^[ \t]*\|[ \t]*(?:<span id="[^"]*"></span>)?`([A-Z0-9_]+)`', re.M)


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


def test_the_settings_tables_are_made_from_the_one_registry():
    assert list(SETTINGS_DOCS) == list(SETTINGS_RESTART) == ALL_SETTINGS == list(SETTINGS_REGISTRY)
    assert {key: (SETTINGS_DOCS[key], SETTINGS_RESTART[key]) for key in ALL_SETTINGS} == SETTINGS_REGISTRY
    scrobbler = {"SCROBBLER_ENABLED", "SCROBBLER_DRY_RUN", "SCROBBLER_POLL_MINUTES", "SCROBBLER_IDLE_MINUTES", "SCROBBLER_DEFER_TO_REALTIME"}
    assert scrobbler == SCROBBLER_SETTINGS
    assert {"AUTO_SYNC_ENABLED", "AUTO_SYNC_TYPE", "AUTO_SYNC_INTERVAL_HOURS", "AUTO_SYNC_START_TIME", "AUTO_SYNC_CRON"} == SYNC_SCHEDULE_SETTINGS
    assert set(SWITCH_DEFAULTS) == BOOL_SETTINGS, "every switch is a setting the dashboard saves"
    assert len(BOOL_SETTINGS) == 17


def test_every_setting_has_a_docs_page_and_the_form_names_known_settings(rendered):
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


def test_a_settings_row_lives_only_on_the_page_its_tip_links_to():
    on_its_page, elsewhere = set(), []
    for path in sorted((ROOT / "docs").rglob("*.md")):
        page = path.relative_to(ROOT / "docs").with_suffix("").as_posix()
        for table in SETTINGS_TABLE.finditer(path.read_text(encoding="utf-8")):
            for key in ROW_KEY.findall(table.group(1)):
                if SETTINGS_DOCS.get(key) == page:
                    on_its_page.add(key)
                elif key in SETTINGS_DOCS:
                    elsewhere.append(f"{page}.md: {key} (its row is on {SETTINGS_DOCS[key]}.md, link there)")
    assert sorted(set(SETTINGS_DOCS) - on_its_page) == []
    assert elsewhere == []
