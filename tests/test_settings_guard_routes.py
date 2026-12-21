"""Routes that need the settings answer 400 when they can't be read, instead of failing."""

from __future__ import annotations

from types import SimpleNamespace

import pytest


@pytest.fixture
def unreadable_settings(monkeypatch):
    def unreadable():
        raise ValueError("no .env")

    monkeypatch.setattr("src.config.Settings.from_env", unreadable)


@pytest.mark.usefixtures("unreadable_settings")
def test_the_webhook_test_without_settings(client, monkeypatch):
    sent = []
    monkeypatch.setattr("src.webhook.send_webhook", lambda _url, **kwargs: sent.append(kwargs) or True)

    resp = client.post("/api/webhook/test", json={"url": "https://hooks.example/test"})

    assert resp.status_code == 400
    assert resp.get_json() == {"error": "Settings not configured"}
    assert sent == []


def test_the_webhook_test_follows_the_private_address_setting(client, monkeypatch):
    from web.routes import api

    sent = []
    monkeypatch.setattr("src.webhook.send_webhook", lambda _url, **kwargs: sent.append(kwargs) or True)
    monkeypatch.setattr(api, "load_settings", lambda: SimpleNamespace(webhook_allow_private=True))

    resp = client.post("/api/webhook/test", json={"url": "https://hooks.example/test"})

    assert resp.get_json() == {"status": "ok"}
    assert sent[0]["allow_private"] is True


@pytest.mark.usefixtures("unreadable_settings")
def test_the_history_vacuum_without_settings(client, monkeypatch):
    from web.routes import api

    class FakeHistoryDB:
        vacuumed = False

        def vacuum(self):
            FakeHistoryDB.vacuumed = True

    monkeypatch.setattr(api, "get_history_db", FakeHistoryDB)

    resp = client.post("/api/history/vacuum")

    assert resp.status_code == 400
    assert resp.get_json() == {"error": "Settings not configured"}
    assert FakeHistoryDB.vacuumed is False
