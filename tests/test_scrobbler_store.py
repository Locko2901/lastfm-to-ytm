"""The scrobbler store's snapshot, pending change and next play windows."""

from __future__ import annotations

import pytest

from src.scrobbler.detect import Pending, SnapshotEntry
from src.scrobbler.store import PENDING, NewPlay, ScrobblerStore

S1 = [SnapshotEntry("v1", "Today"), SnapshotEntry("v2", "Yesterday")]
S2 = [SnapshotEntry("v3", "Today")]


@pytest.fixture
def store(tmp_path):
    db = ScrobblerStore(tmp_path / "scrobbler.db")
    yield db
    db.close()


def _play(video_id: str, ts: int) -> NewPlay:
    return NewPlay(video_id, "Artist", video_id, ("Artist",), "", 200, "Today", False, ts, ts, ts, PENDING)


def test_the_snapshot_and_the_pending_change_round_trip(store):
    pending = Pending((SnapshotEntry("v9", "Today"), *S1), ("v9",), 120.5, kind="shelves")
    store.save_snapshot(S1, 100.0, pending)

    assert store.load_snapshot() == (S1, 100.0)
    assert store.load_pending() == pending


def test_save_observed_writes_only_what_it_is_given(store):
    store.save_snapshot(S1, 100.0, Pending(tuple(S1), ("v1",), 90.0))

    store.save_observed(None, None)
    assert store.load_snapshot() == (S1, 100.0)
    assert store.load_pending() is None

    store.save_observed(150.0, None)
    assert store.load_snapshot() == (S1, 150.0)

    store.save_observed(None, None, snapshot=S2)
    assert store.load_snapshot() == (S2, 150.0)


def test_each_play_gets_the_window_of_the_plays_after_it(store):
    first = store.record_detection(S2, 1000.0, 900.0, [_play("v1", 950)], poll_id=None, dry_run=True)
    later = store.record_detection(S1, 2000.0, 1900.0, [_play("v2", 1950), _play("v3", 1960)], poll_id=None, dry_run=True)

    rows = {row.id: row for row in store.open_plays()}
    assert (rows[first[0]].next_window_start, rows[first[0]].next_window_end, rows[first[0]].next_window_count) == (1900.0, 2000.0, 2)
    assert (rows[later[0]].next_window_start, rows[later[0]].next_window_end, rows[later[0]].next_window_count) == (1900.0, 2000.0, 2)
    assert rows[later[1]].next_window_end is None
