"""A saved schedule applies to the running scheduler, with no restart (a real APScheduler, a stand-in job)."""

from __future__ import annotations

from datetime import datetime

import pytest

pytest.importorskip("apscheduler")

from web.services import scheduler as service
from web.services.state import sync_lock, sync_state

ran: list[str] = []
pytestmark = pytest.mark.usefixtures("live")


@pytest.fixture
def live(monkeypatch):
    """The dashboard's scheduler, fresh, with a job that only records that it ran."""
    service.stop_scheduler()
    ran.clear()
    monkeypatch.setattr(service, "_get_sync_function", lambda: lambda: ran.append("sync"))
    yield service
    service.stop_scheduler()


def job():
    return service._scheduler.get_job("auto_sync") if service._scheduler is not None else None


def save(client, **values) -> dict:
    resp = client.post("/api/settings", json=values)
    assert resp.status_code == 200, resp.get_json()
    return resp.get_json()


def hours_ahead(when: datetime) -> float:
    return (when - datetime.now(when.tzinfo)).total_seconds() / 3600


def test_turning_the_schedule_on_adds_the_job_and_asks_for_no_restart(client, web_paths):
    web_paths["ENV_FILE"].write_text("AUTO_SYNC_ENABLED=false\n", encoding="utf-8")
    assert job() is None
    answer = save(client, AUTO_SYNC_ENABLED=True, AUTO_SYNC_TYPE="interval", AUTO_SYNC_INTERVAL_HOURS="6")
    assert answer["restart"] == []
    assert job() is not None
    assert 5.9 < hours_ahead(job().next_run_time) <= 6.0
    assert service.get_scheduler_status()["next_run"] == job().next_run_time.isoformat()


def test_a_saved_interval_moves_the_next_run(client, web_paths):
    web_paths["ENV_FILE"].write_text("AUTO_SYNC_ENABLED=true\nAUTO_SYNC_TYPE=interval\nAUTO_SYNC_INTERVAL_HOURS=6\n", encoding="utf-8")
    service.apply_saved_schedule()
    assert 5.9 < hours_ahead(job().next_run_time) <= 6.0
    save(client, AUTO_SYNC_INTERVAL_HOURS="2")
    assert 1.9 < hours_ahead(job().next_run_time) <= 2.0


def test_a_saved_cron_moves_the_next_run(client, web_paths):
    web_paths["ENV_FILE"].write_text("AUTO_SYNC_ENABLED=true\nAUTO_SYNC_TYPE=interval\n", encoding="utf-8")
    service.apply_saved_schedule()
    save(client, AUTO_SYNC_TYPE="cron", AUTO_SYNC_CRON="17 3 * * *")
    next_run = job().next_run_time
    assert (next_run.hour, next_run.minute) == (3, 17)
    assert 0 < hours_ahead(next_run) <= 24


def test_turning_the_schedule_off_removes_the_job(client, web_paths):
    web_paths["ENV_FILE"].write_text("AUTO_SYNC_ENABLED=true\nAUTO_SYNC_TYPE=interval\n", encoding="utf-8")
    service.apply_saved_schedule()
    assert job() is not None
    save(client, AUTO_SYNC_ENABLED=False)
    assert job() is None
    assert service.get_scheduler_status()["next_run"] is None


def test_other_settings_leave_the_schedule_alone(client, web_paths):
    web_paths["ENV_FILE"].write_text("AUTO_SYNC_ENABLED=true\nAUTO_SYNC_TYPE=interval\nAUTO_SYNC_INTERVAL_HOURS=6\n", encoding="utf-8")
    service.apply_saved_schedule()
    before = job().next_run_time
    save(client, LIMIT="40", AUTO_TAG_SYNC_ENABLED=True)
    assert job().next_run_time == before


def test_a_schedule_change_during_a_sync_neither_stops_it_nor_starts_another(client, web_paths):
    web_paths["ENV_FILE"].write_text("AUTO_SYNC_ENABLED=true\nAUTO_SYNC_TYPE=interval\nAUTO_SYNC_INTERVAL_HOURS=6\n", encoding="utf-8")
    service.apply_saved_schedule()
    running = object()
    with sync_lock:
        sync_state["running"], sync_state["process"] = True, running
    try:
        save(client, AUTO_SYNC_INTERVAL_HOURS="1")
        assert sync_state["running"] is True and sync_state["process"] is running
        assert 0.9 < hours_ahead(job().next_run_time) <= 1.0
        assert ran == []
    finally:
        with sync_lock:
            sync_state["running"], sync_state["process"] = False, None


def test_the_configure_route_applies_through_the_same_path_and_checks(client, web_paths):
    web_paths["ENV_FILE"].write_text("", encoding="utf-8")
    resp = client.post("/api/scheduler/configure", json={"enabled": True, "schedule_type": "interval", "interval_hours": 3})
    assert resp.status_code == 200
    assert 2.9 < hours_ahead(job().next_run_time) <= 3.0
    assert "AUTO_SYNC_INTERVAL_HOURS=3.0" in web_paths["ENV_FILE"].read_text(encoding="utf-8")
    bad = client.post("/api/scheduler/configure", json={"enabled": True, "start_time": "noon"})
    assert bad.status_code == 400
    assert "HH:MM" in bad.get_json()["error"]
    cron = client.post("/api/scheduler/configure", json={"enabled": True, "schedule_type": "cron", "cron_expression": "not cron"})
    assert cron.status_code == 400
