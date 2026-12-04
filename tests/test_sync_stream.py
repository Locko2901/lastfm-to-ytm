"""The Sync Console's stream (``stream_state_output``): output, the end, and a ping while the run is quiet."""

from __future__ import annotations

import json
from collections import deque
from threading import Lock

from web.services.state import stream_state_output


class Run:
    """A sync run on a fake clock: the stream's sleeps move the time and apply what is scheduled for it."""

    def __init__(self, first_line: str, schedule: list[tuple[float, str | None]]) -> None:
        self.state = {"running": True, "output": deque([first_line]), "exit_code": None}
        self.schedule = sorted(schedule, key=lambda item: item[0])
        self.now = 0.0

    def clock(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now = round(self.now + seconds, 3)
        while self.schedule and self.schedule[0][0] <= self.now:
            _at, line = self.schedule.pop(0)
            if line is None:
                self.state["running"], self.state["exit_code"] = False, 0
            else:
                self.state["output"].append(line)

    def events(self) -> list[tuple[float, str]]:
        stream = stream_state_output(self.state, Lock(), clock=self.clock, sleep=self.sleep)
        return [(self.now, event) for event in stream]


def test_a_quiet_run_gets_a_ping_every_15_seconds_and_output_starts_the_wait_again():
    run = Run("Tag progress: 400/885 new tracks looked up", [(40.0, "MusicBrainz is busy (HTTP 503), waiting 10 s"), (70.0, None)])
    events = run.events()
    pings = [at for at, event in events if event == ": ping\n\n"]
    data = [json.loads(event[len("data: ") :]) for _at, event in events if event.startswith("data: ")]
    assert pings == [15.0, 30.0, 55.0]
    assert data == [
        {"line": "Tag progress: 400/885 new tracks looked up"},
        {"line": "MusicBrainz is busy (HTTP 503), waiting 10 s"},
        {"finished": True, "exit_code": 0},
    ]


def test_a_run_with_output_every_few_seconds_needs_no_ping():
    run = Run("start", [(float(s), f"line at {s} s") for s in range(5, 65, 5)] + [(61.0, None)])
    events = run.events()
    assert ": ping\n\n" not in [event for _at, event in events]
    assert json.loads(events[-1][1][len("data: ") :]) == {"finished": True, "exit_code": 0}
