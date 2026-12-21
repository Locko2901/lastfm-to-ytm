import pytest

from src.scrobbler.lag import LAG_SAMPLE_SECONDS, SourceLag, StoredListen, observe, quiet

pytestmark = pytest.mark.usefixtures("no_network")

T0 = 1_700_000_000.0
HOUR = 3600.0


def test_nothing_is_known_before_a_listen_with_a_stored_time_was_read():
    assert SourceLag().stored_through(T0) is None
    assert observe(SourceLag(), [], T0) == SourceLag()


def test_a_stored_listen_proves_everything_sent_before_it_and_measures_the_lag():
    lag = observe(SourceLag(), [StoredListen(sent_after=T0, stored_at=T0 + HOUR)], T0 + HOUR)
    assert lag == SourceLag(proven=T0, lag=HOUR, measured_at=T0 + HOUR)
    assert lag.stored_through(T0 + HOUR) == T0
    assert lag.stored_through(T0 + 2 * HOUR) == T0 + HOUR


def test_nobody_listening_keeps_the_last_lag_instead_of_growing_it():
    lag = observe(SourceLag(), [StoredListen(T0, T0 + 60)], T0 + 60)
    later = T0 + 5 * HOUR
    assert observe(lag, [], later) == lag
    assert lag.stored_through(later) == later - 60
    again = observe(lag, [StoredListen(T0, T0 + 60)], later)
    assert again.lag == 60
    assert again.stored_through(later) == later - 60


def test_the_tightest_bound_among_the_listens_stored_together_wins():
    imported = StoredListen(sent_after=T0 - 4 * HOUR, stored_at=T0 + HOUR)
    real_time = StoredListen(sent_after=T0, stored_at=T0 + HOUR - 60)
    lag = observe(SourceLag(), [imported, real_time], T0 + HOUR)
    assert lag.lag == HOUR - 60
    assert lag.proven == T0


def test_listens_stored_long_before_the_newest_one_do_not_measure_today_s_lag():
    old_fast = StoredListen(sent_after=T0, stored_at=T0 + 10)
    newest = StoredListen(sent_after=T0 + 2 * HOUR, stored_at=T0 + 2 * HOUR + LAG_SAMPLE_SECONDS + 600)
    lag = observe(SourceLag(), [old_fast, newest], T0 + 3 * HOUR)
    assert lag.lag == LAG_SAMPLE_SECONDS + 600


def test_a_read_without_anything_newer_keeps_the_measurement_but_moves_the_proof():
    lag = observe(SourceLag(), [StoredListen(T0, T0 + HOUR)], T0 + HOUR)
    older = observe(lag, [StoredListen(T0 + 30, T0 + HOUR)], T0 + HOUR)
    assert (older.lag, older.measured_at, older.proven) == (HOUR, T0 + HOUR, T0 + 30)


def test_a_clock_ahead_proves_no_more_than_now():
    ahead = observe(SourceLag(), [StoredListen(sent_after=T0 + HOUR, stored_at=T0)], T0)
    assert ahead.proven == T0
    assert ahead.lag == 0
    assert ahead.stored_through(T0) == T0


def test_polls_that_saw_nothing_close_together_are_quiet():
    polls = [(T0 + 120 * i, False) for i in range(6)]
    assert quiet(polls, T0, T0 + 600, gap=630)
    assert not quiet([*polls[:3], (T0 + 360, True), *polls[4:]], T0, T0 + 600, gap=630)
    assert not quiet([], T0, T0 + 600, gap=630)


def test_a_gap_between_polls_or_at_either_end_is_not_quiet():
    assert quiet([(T0, False), (T0 + 630, False)], T0, T0 + 630, gap=630)
    assert not quiet([(T0, False), (T0 + 631, False)], T0, T0 + 631, gap=630)
    assert not quiet([(T0 + 700, False)], T0, T0 + 700, gap=630)
    assert not quiet([(T0, False)], T0, T0 + 700, gap=630)
