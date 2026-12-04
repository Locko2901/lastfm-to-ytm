"""Which saved settings wait for a restart: one table (``SETTINGS_RESTART``) for the server and the Settings page."""

from __future__ import annotations

import re
from pathlib import Path

from web.services import env
from web.services.env import ALL_SETTINGS, SETTINGS_RESTART, restart_needed

SETTINGS_FORM = Path(__file__).resolve().parent.parent / "web" / "templates" / "partials" / "_panel_settings.html"


def test_every_setting_the_form_can_save_says_whether_it_waits_for_a_restart():
    form = set(re.findall(r'\bname="([A-Z0-9_]+)"', SETTINGS_FORM.read_text(encoding="utf-8")))
    assert form - set(SETTINGS_RESTART) == set(), "add these to SETTINGS_RESTART in web/services/env.py, FRESH or with the reason"
    assert set(SETTINGS_RESTART) - form == set(), "SETTINGS_RESTART lists settings the form no longer has"
    assert list(SETTINGS_RESTART) == ALL_SETTINGS


def test_no_setting_waits_for_a_restart_now_that_the_schedule_applies_on_save():
    assert {key for key, why in SETTINGS_RESTART.items() if why} == set()
    assert restart_needed(["RECENCY_MIN_PLAYS", "AUTO_SYNC_CRON", "AUDIOSCROBBLER_SESSION_KEY"]) == []


def test_a_setting_marked_with_a_reason_still_asks_for_a_restart(monkeypatch):
    monkeypatch.setitem(env.SETTINGS_RESTART, "LOG_LEVEL", "a stand-in reason")
    assert restart_needed(["LIMIT", "LOG_LEVEL"]) == ["LOG_LEVEL"]


def test_a_save_answers_which_settings_wait_for_a_restart(client, web_paths):
    web_paths["ENV_FILE"].write_text("", encoding="utf-8")
    resp = client.post("/api/settings", json={"RECENCY_MIN_PLAYS": "2", "HISTORY_RETENTION_DAYS": "30"})
    assert resp.status_code == 200
    assert resp.get_json()["restart"] == []
    resp = client.post("/api/settings", json={"AUTO_SYNC_INTERVAL_HOURS": "6", "LIMIT": "50"})
    assert resp.get_json()["restart"] == []
