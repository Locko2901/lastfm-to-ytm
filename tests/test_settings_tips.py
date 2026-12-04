"""Settings' explanations: each one a tip (data-docs, linked to the setting's entry in the docs) or kept in sight (data-stays)."""

from __future__ import annotations

import re
from pathlib import Path

from web.services.env import SETTINGS_DOCS, SETTINGS_RESTART, docs_anchor, setting_docs

ROOT = Path(__file__).resolve().parent.parent
SETTINGS_FORM = ROOT / "web" / "templates" / "partials" / "_panel_settings.html"
EXPLANATION = re.compile(r'<(?:span|p|div)\b[^>]*\bclass="(?:form-hint|settings-help)\b[^"]*"[^>]*>', re.S)


def test_every_explanation_in_settings_is_a_tip_or_stays_in_sight():
    template = SETTINGS_FORM.read_text(encoding="utf-8")
    tags = EXPLANATION.findall(template)
    assert len(tags) > 75
    unmarked = [tag for tag in tags if "data-docs=" not in tag and "data-stays" not in tag]
    assert unmarked == [], "mark each explanation: data-docs for a tip, data-stays for what tells the current state"


def test_every_setting_has_a_docs_page_and_the_template_names_known_settings():
    assert set(SETTINGS_DOCS) == set(SETTINGS_RESTART)
    named = re.findall(r"setting_docs\('([A-Z0-9_]+)'\)", SETTINGS_FORM.read_text(encoding="utf-8"))
    assert named
    assert [key for key in named if key not in SETTINGS_DOCS] == []
    assert setting_docs("RECENCY_PLAY_WEIGHT") == "configuration#recency-play-weight"
    assert docs_anchor("AUTO_SYNC_CRON") == "auto-sync-cron"


def test_every_settings_anchor_is_on_its_docs_page():
    missing = []
    for key, page in SETTINGS_DOCS.items():
        source = (ROOT / "docs" / f"{page}.md").read_text(encoding="utf-8")
        if f'id="{docs_anchor(key)}"' not in source:
            missing.append(f"{page}.md: {key}")
    assert missing == []
