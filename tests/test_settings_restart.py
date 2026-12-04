"""Which saved settings wait for a restart: one table (``SETTINGS_RESTART``) for the server and the Settings page."""

from __future__ import annotations

import re
from pathlib import Path

from web.services.env import ALL_SETTINGS, SCHEDULE_AT_START, SETTINGS_RESTART, restart_needed

SETTINGS_FORM = Path(__file__).resolve().parent.parent / "web" / "templates" / "partials" / "_panel_settings.html"


def test_every_setting_the_form_can_save_says_whether_it_waits_for_a_restart():
    form = set(re.findall(r'\bname="([A-Z0-9_]+)"', SETTINGS_FORM.read_text(encoding="utf-8")))
    assert form - set(SETTINGS_RESTART) == set(), "add these to SETTINGS_RESTART in web/services/env.py, FRESH or with the reason"
    assert set(SETTINGS_RESTART) - form == set(), "SETTINGS_RESTART lists settings the form no longer has"
    assert list(SETTINGS_RESTART) == ALL_SETTINGS


def test_only_the_automated_sync_schedule_waits_for_a_restart():
    waiting = {key for key, why in SETTINGS_RESTART.items() if why}
    assert waiting == {"AUTO_SYNC_ENABLED", "AUTO_SYNC_TYPE", "AUTO_SYNC_INTERVAL_HOURS", "AUTO_SYNC_START_TIME", "AUTO_SYNC_CRON"}
    assert {SETTINGS_RESTART[key] for key in waiting} == {SCHEDULE_AT_START}
    assert restart_needed(["RECENCY_MIN_PLAYS", "AUTO_SYNC_CRON", "AUDIOSCROBBLER_SESSION_KEY"]) == ["AUTO_SYNC_CRON"]


def test_a_save_answers_which_settings_wait_for_a_restart(client, web_paths):
    web_paths["ENV_FILE"].write_text("", encoding="utf-8")
    resp = client.post("/api/settings", json={"RECENCY_MIN_PLAYS": "2", "HISTORY_RETENTION_DAYS": "30"})
    assert resp.status_code == 200
    assert resp.get_json()["restart"] == []
    resp = client.post("/api/settings", json={"AUTO_SYNC_INTERVAL_HOURS": "6", "LIMIT": "50"})
    assert resp.get_json()["restart"] == ["AUTO_SYNC_INTERVAL_HOURS"]
