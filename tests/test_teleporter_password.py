"""The Teleporter export API asks for the same password length as the browser."""

from __future__ import annotations

import pytest

from web.services.teleporter import MIN_PASSWORD_LENGTH


@pytest.fixture
def exported(monkeypatch):
    from web.routes import api

    calls = []
    monkeypatch.setattr(api, "export_config", lambda password, cache_keys=None: calls.append((password, cache_keys)) or b"bundle")
    return calls


@pytest.mark.parametrize("password", ["abcd", "abcdefg"])
def test_export_refuses_a_password_shorter_than_the_minimum(client, exported, password):
    resp = client.post("/api/teleporter/export", json={"password": password})

    assert resp.status_code == 400
    assert resp.get_json() == {"error": "Password must be at least 8 characters"}
    assert exported == []


def test_export_takes_a_password_of_the_minimum_length(client, exported):
    resp = client.post("/api/teleporter/export", json={"password": "a" * MIN_PASSWORD_LENGTH, "cache_keys": ["search_cache"]})

    assert resp.status_code == 200
    assert resp.get_data() == b"bundle"
    assert exported == [("a" * MIN_PASSWORD_LENGTH, ["search_cache"])]
    assert MIN_PASSWORD_LENGTH == 8
