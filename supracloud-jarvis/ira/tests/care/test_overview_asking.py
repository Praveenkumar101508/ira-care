"""G3: the overview's words for an alert IRA is still asking about (care/overview.py)."""
import datetime as dt

from care.overview import asking_reason

NOW = dt.datetime(2026, 12, 10, 9, 0, tzinfo=dt.timezone.utc)


def test_a_fall_countdown_says_how_long_before_help_goes_out():
    a = {"kind": "suspected_fall", "next_action_at": NOW + dt.timedelta(seconds=40)}
    assert asking_reason(a, NOW) == "IRA is asking whether they are all right after a possible fall: no answer yet, help goes out in 40 s"


def test_a_longer_ask_first_wait_is_in_minutes():
    a = {"kind": "heart_rate_high", "next_action_at": NOW + dt.timedelta(minutes=5, seconds=10)}
    assert asking_reason(a, NOW) == "IRA is asking whether they are OK: no answer yet, help goes out in 5 min"


def test_past_the_deadline_it_says_help_is_going_out():
    a = {"kind": "suspected_fall", "next_action_at": NOW - dt.timedelta(seconds=1)}
    assert asking_reason(a, NOW).endswith("no answer, help is going out now")


def test_no_deadline_still_says_it_is_asking():
    assert asking_reason({"kind": "suspected_fall", "next_action_at": None}, NOW) == \
        "IRA is asking whether they are all right after a possible fall: no answer yet"
