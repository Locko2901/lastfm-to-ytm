"""Settings shows the schedule the scheduler falls back to as its fields' placeholders."""

from __future__ import annotations

import re


def _input(form: str, name: str) -> str:
    return re.search(rf'<input\s[^>]*\bid="{name}"[^>]*>', form).group(0)


def test_the_schedule_fields_show_the_schedule_defaults(client, monkeypatch):
    from web.services import scheduler

    monkeypatch.setitem(scheduler.SCHEDULE_DEFAULTS, "interval_hours", 8)
    monkeypatch.setitem(scheduler.SCHEDULE_DEFAULTS, "cron_expression", "15 */8 * * *")
    form = client.get("/").get_data(as_text=True)
    assert 'placeholder="8"' in _input(form, "AUTO_SYNC_INTERVAL_HOURS")
    assert 'placeholder="15 */8 * * *"' in _input(form, "AUTO_SYNC_CRON")
    frequency = _input(form, "AUTO_TAG_SYNC_FREQUENCY")
    assert f'placeholder="{scheduler.TAG_SYNC_FREQUENCY_DEFAULT}"' in frequency
    assert f'value="{scheduler.TAG_SYNC_FREQUENCY_DEFAULT}"' in frequency
