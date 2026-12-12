"""The UK clock changes (safety audit R6): every rule that turns a wall-clock time into a
moment does it by the zone's own rules, never with a naive `replace()`.

Two days a year the wall clock in Europe/London is not a clock:

* the last Sunday of March, 01:00 GMT becomes 02:00 BST: 01:00 to 01:59 never happen (the gap);
* the last Sunday of October, 02:00 BST becomes 01:00 GMT: 01:00 to 01:59 happen twice (the overlap).

A medicine due 01:30 must be asked about once on both days; a quiet window must end when the clock
says it ends; "in two hours" is two hours of elapsed time; the morning check fires once. The dates
used are the next two changes after this file was written: 28 March 2027 and 31 October 2027.
"""
from __future__ import annotations

import asyncio
import datetime as dt
import random
from zoneinfo import ZoneInfo

import pytest

from care import checkins as rules
from care import personal

UTC = dt.timezone.utc
LONDON = ZoneInfo("Europe/London")
GAP_DAY = dt.date(2027, 3, 28)        # 01:00 GMT -> 02:00 BST
OVERLAP_DAY = dt.date(2027, 10, 31)   # 02:00 BST -> 01:00 GMT
SETTINGS = {"checkin_min_minutes": 15, "checkin_max_minutes": 20,
            "quiet_start": dt.time(22, 0), "quiet_end": dt.time(7, 0)}


def _utc(*args) -> dt.datetime:
    return dt.datetime(*args, tzinfo=UTC)


def test_the_dates_really_are_the_clock_changes():
    before = dt.datetime.combine(GAP_DAY, dt.time(0, 59), LONDON)
    after = dt.datetime.combine(GAP_DAY, dt.time(2, 0), LONDON)
    assert before.utcoffset() == dt.timedelta(0) and after.utcoffset() == dt.timedelta(hours=1)
    before = dt.datetime.combine(OVERLAP_DAY, dt.time(0, 59), LONDON)
    after = dt.datetime.combine(OVERLAP_DAY, dt.time(2, 0), LONDON)
    assert before.utcoffset() == dt.timedelta(hours=1) and after.utcoffset() == dt.timedelta(0)


# ── The one conversion ───────────────────────────────────────────────────────

def test_a_wall_clock_time_on_an_ordinary_day_is_one_instant():
    assert rules.wall_time(dt.date(2027, 1, 12), dt.time(8, 0), LONDON) == _utc(2027, 1, 12, 8, 0)
    assert rules.wall_time(dt.date(2027, 7, 12), dt.time(8, 0), LONDON) == _utc(2027, 7, 12, 7, 0)


def test_a_time_inside_the_spring_gap_is_the_first_valid_instant():
    # 01:30 does not happen on 28 March 2027. The clocks go forward at 01:00 GMT = 01:00 UTC; that
    # is the first moment at or after "01:30" that exists, so that is when it is.
    assert rules.wall_time(GAP_DAY, dt.time(1, 30), LONDON) == _utc(2027, 3, 28, 1, 0)
    assert rules.wall_time(GAP_DAY, dt.time(1, 0), LONDON) == _utc(2027, 3, 28, 1, 0)
    # Either side of the gap is ordinary.
    assert rules.wall_time(GAP_DAY, dt.time(0, 59), LONDON) == _utc(2027, 3, 28, 0, 59)
    assert rules.wall_time(GAP_DAY, dt.time(2, 0), LONDON) == _utc(2027, 3, 28, 1, 0)
    assert rules.wall_time(GAP_DAY, dt.time(2, 30), LONDON) == _utc(2027, 3, 28, 1, 30)


def test_a_time_inside_the_autumn_overlap_is_its_first_occurrence_and_only_one():
    # 01:30 happens twice on 31 October 2027: 01:30 BST (00:30 UTC) and 01:30 GMT (01:30 UTC).
    assert rules.wall_time(OVERLAP_DAY, dt.time(1, 30), LONDON) == _utc(2027, 10, 31, 0, 30)
    assert rules.wall_time(OVERLAP_DAY, dt.time(0, 30), LONDON) == _utc(2027, 10, 30, 23, 30)
    assert rules.wall_time(OVERLAP_DAY, dt.time(2, 30), LONDON) == _utc(2027, 10, 31, 2, 30)


def test_a_time_with_a_zone_or_seconds_on_it_is_still_read_as_a_wall_clock_time():
    t = dt.time(8, 0, 15, 500, tzinfo=UTC)
    assert rules.wall_time(dt.date(2027, 7, 12), t, LONDON) == _utc(2027, 7, 12, 7, 0)


# ── Quiet hours and the next check-in ────────────────────────────────────────

def test_quiet_hours_end_on_the_gap_day_is_the_real_seven_oclock():
    now_local = _utc(2027, 3, 28, 0, 30).astimezone(LONDON)          # 00:30 GMT, inside quiet hours
    end = rules.quiet_hours_end(now_local, dt.time(22, 0), dt.time(7, 0))
    assert end.astimezone(UTC) == _utc(2027, 3, 28, 6, 0), "07:00 BST is 06:00 UTC"
    assert end.strftime("%H:%M") == "07:00"


def test_quiet_hours_that_end_inside_the_gap_end_when_the_clocks_go_forward():
    now_local = _utc(2027, 3, 28, 0, 30).astimezone(LONDON)
    end = rules.quiet_hours_end(now_local, dt.time(22, 0), dt.time(1, 30))
    assert end.astimezone(UTC) == _utc(2027, 3, 28, 1, 0)
    # Not tomorrow: 01:00 UTC is still ahead of 00:30 UTC even though "01:30" never shows on the clock.


def test_quiet_hours_end_on_the_overlap_day_is_the_first_one_thirty_not_the_second():
    now_local = _utc(2027, 10, 30, 23, 10).astimezone(LONDON)        # 00:10 BST
    end = rules.quiet_hours_end(now_local, dt.time(22, 0), dt.time(1, 30))
    assert end.astimezone(UTC) == _utc(2027, 10, 31, 0, 30)
    end = rules.quiet_hours_end(now_local, dt.time(22, 0), dt.time(7, 0))
    assert end.astimezone(UTC) == _utc(2027, 10, 31, 7, 0), "07:00 GMT is 07:00 UTC"


def test_quiet_hours_end_still_rolls_to_tomorrow_when_the_end_has_passed():
    now_local = _utc(2027, 10, 31, 23, 30).astimezone(LONDON)
    end = rules.quiet_hours_end(now_local, dt.time(22, 0), dt.time(7, 0))
    assert end.astimezone(UTC) == _utc(2027, 11, 1, 7, 0)


@pytest.mark.parametrize("now", [
    _utc(2027, 3, 28, 0, 50),    # gap day, the next window falls in quiet hours ending at 02:00 wall
    _utc(2027, 10, 31, 0, 20),   # overlap day, likewise
])
def test_the_next_checkin_after_quiet_hours_ending_in_the_changed_hour_is_a_real_moment(now):
    settings = dict(SETTINGS, quiet_start=dt.time(22, 0), quiet_end=dt.time(2, 0))
    when = rules.next_checkin_at(now, settings, "Europe/London", random.Random(1))
    quiet_end_utc = rules.wall_time(now.astimezone(LONDON).date(), dt.time(2, 0), LONDON)
    assert when > now
    assert dt.timedelta(minutes=1) <= when - quiet_end_utc <= dt.timedelta(minutes=15), (when, quiet_end_utc)


def test_the_next_checkin_on_the_gap_day_is_never_before_now_in_real_time():
    # 01:55 GMT + ten minutes used to be written as "02:05", which the zone reads as BST: 01:05 UTC,
    # fifty minutes in the past. Every result must be strictly later than now, in UTC.
    settings = dict(SETTINGS, quiet_start=dt.time(22, 0), quiet_end=dt.time(1, 50))
    for seed in range(20):
        now = _utc(2027, 3, 28, 0, 40) + dt.timedelta(minutes=seed)
        when = rules.next_checkin_at(now, settings, "Europe/London", random.Random(seed))
        assert when > now, (seed, now, when)


def test_the_window_on_the_overlap_day_is_elapsed_time_not_wall_clock_time():
    now = _utc(2027, 10, 31, 0, 20)       # 01:20 BST; the clocks go back at 01:00 UTC
    settings = dict(SETTINGS, quiet_start=dt.time(0, 0), quiet_end=dt.time(0, 0))  # no quiet hours
    when = rules.next_checkin_at(now, settings, "Europe/London", random.Random(2))
    assert dt.timedelta(minutes=15) <= when - now <= dt.timedelta(minutes=20)


# ── A spoken reminder time ───────────────────────────────────────────────────

def test_a_spoken_time_inside_the_gap_is_the_first_valid_instant_and_once():
    now_local = _utc(2027, 3, 28, 0, 10).astimezone(LONDON)          # 00:10 GMT
    what, due, how = personal.parse_reminder("my tablets at 1:30 am", now_local)
    assert what == "my tablets"
    assert due.astimezone(UTC) == _utc(2027, 3, 28, 1, 0)
    assert how == "at 02:00", "said as the clock will show it when it rings"


def test_a_spoken_time_inside_the_overlap_is_its_first_occurrence():
    now_local = _utc(2027, 10, 30, 23, 10).astimezone(LONDON)        # 00:10 BST
    _what, due, how = personal.parse_reminder("ring Sravani at 1:30 am", now_local)
    assert due.astimezone(UTC) == _utc(2027, 10, 31, 0, 30)
    assert how == "at 01:30"


def test_a_spoken_time_that_already_passed_in_the_overlap_moves_to_tomorrow_not_to_the_second_one_thirty():
    now_local = _utc(2027, 10, 31, 1, 10).astimezone(LONDON)         # 01:10 GMT, the second 01:xx
    _what, due, _how = personal.parse_reminder("ring Sravani at 1 am", now_local)
    assert due.astimezone(UTC) == _utc(2027, 11, 1, 1, 0)


def test_in_two_hours_on_the_overlap_day_is_two_hours_of_real_time():
    now_local = _utc(2027, 10, 30, 23, 10).astimezone(LONDON)        # 00:10 BST
    _what, due, how = personal.parse_reminder("the bins in 2 hours", now_local)
    assert how == "in 120 minutes"
    assert due.astimezone(UTC) == _utc(2027, 10, 31, 1, 10), "not 02:10 UTC from adding to the wall clock"


def test_in_an_hour_on_the_gap_day_is_an_hour_of_real_time():
    now_local = _utc(2027, 3, 28, 0, 30).astimezone(LONDON)
    _what, due, _how = personal.parse_reminder("the kettle in an hour", now_local)
    assert due.astimezone(UTC) == _utc(2027, 3, 28, 1, 30)
    assert due.strftime("%H:%M") == "02:30", "the clock will say half past two when it rings"


def test_this_evening_on_a_clock_change_day_is_six_oclock_by_that_days_clock():
    now_local = _utc(2027, 3, 28, 9, 0).astimezone(LONDON)
    _what, due, _how = personal.parse_reminder("the washing this evening", now_local)
    assert due.astimezone(UTC) == _utc(2027, 3, 28, 17, 0), "18:00 BST"
    now_local = _utc(2027, 10, 31, 9, 0).astimezone(LONDON)
    _what, due, _how = personal.parse_reminder("the washing this evening", now_local)
    assert due.astimezone(UTC) == _utc(2027, 10, 31, 18, 0), "18:00 GMT"


def test_a_naive_clock_keeps_the_plain_arithmetic_of_before():
    now = dt.datetime(2026, 11, 23, 10, 0)
    assert personal.parse_reminder("to ring Sravani at three", now)[1] == now.replace(hour=15)
    assert personal.parse_reminder("the bins in 20 minutes", now)[1] == now + dt.timedelta(minutes=20)


# ── The morning check ────────────────────────────────────────────────────────

def test_the_morning_window_is_computed_in_real_time_on_both_change_days():
    wake_utc, deadline_utc = rules.morning_window(_utc(2027, 3, 28, 1, 20).astimezone(LONDON), dt.time(1, 30), 60)
    assert (wake_utc, deadline_utc) == (_utc(2027, 3, 28, 1, 0), _utc(2027, 3, 28, 2, 0))
    wake_utc, deadline_utc = rules.morning_window(_utc(2027, 10, 31, 2, 0).astimezone(LONDON), dt.time(1, 30), 60)
    assert (wake_utc, deadline_utc) == (_utc(2027, 10, 31, 0, 30), _utc(2027, 10, 31, 1, 30))
    wake_utc, deadline_utc = rules.morning_window(_utc(2027, 10, 31, 9, 0).astimezone(LONDON), dt.time(7, 30), 60)
    assert (wake_utc, deadline_utc) == (_utc(2027, 10, 31, 7, 30), _utc(2027, 10, 31, 8, 30))


class _Conn:
    """Just enough of a connection for `_morning_check`: no movement reported, nothing asked yet."""

    def __init__(self):
        self.executed: list[tuple] = []

    async def fetchval(self, sql, *args):
        return 0            # nothing asked since waking

    async def fetch(self, sql, *args):
        return [{"kind": "steps", "value": 0, "recorded_at": args[1]}]   # a report since waking: no steps

    async def execute(self, sql, *args):
        self.executed.append((sql, args))


def _morning(now: dt.datetime, wake: dt.time):
    from care import checkin_cycle as cycle
    conn = _Conn()
    person = {"id": "p", "timezone": "Europe/London"}
    settings = {"usual_wake_time": wake, "wake_grace_minutes": 60, "quiet_start": dt.time(0, 0), "quiet_end": dt.time(0, 0),
                "movement_floor_steps": 1}
    outcome = cycle.CycleOutcome()
    asyncio.run(cycle._morning_check(conn, person, settings, now, outcome))
    return outcome.morning_checks, conn


def test_the_morning_check_fires_on_time_on_the_overlap_day():
    # Wake time 01:30, grace an hour: the deadline is 01:30 UTC. At 02:00 UTC (02:00 GMT, the second
    # time the clock has read 02:00) the check must fire; the wall-clock arithmetic said "not yet".
    fired, conn = _morning(_utc(2027, 10, 31, 2, 0), dt.time(1, 30))
    assert fired == 1
    assert any("INSERT INTO care_checkins" in sql and "morning" in sql for sql, _ in conn.executed)


def test_the_morning_check_does_not_fire_early_on_the_overlap_day():
    fired, _conn = _morning(_utc(2027, 10, 31, 1, 0), dt.time(1, 30))   # 01:00 UTC: thirty minutes to go
    assert fired == 0


def test_the_morning_check_on_the_gap_day_uses_the_first_valid_wake_instant():
    # Wake 01:30 never happens; the day starts at 01:00 UTC; the deadline is 02:00 UTC.
    assert _morning(_utc(2027, 3, 28, 1, 59), dt.time(1, 30))[0] == 0
    assert _morning(_utc(2027, 3, 28, 2, 0), dt.time(1, 30))[0] == 1


def test_the_morning_check_has_a_three_hour_window_in_real_time():
    assert _morning(_utc(2027, 3, 28, 4, 59), dt.time(1, 30))[0] == 1
    assert _morning(_utc(2027, 3, 28, 5, 0), dt.time(1, 30))[0] == 0


# ── The question picker no longer has a schedule of its own ──────────────────

def test_the_picker_never_composes_a_medication_question_from_the_medication_times():
    """One schedule (D-158): a dose is asked about through its `care_reminders` row, which the cycle
    materialises from the medication times. The rotation must not ask about it a second time."""
    med = {"id": "m1", "name": "Blue tablet", "times": [dt.time(8, 0)], "active": True}
    for minute in range(0, 60, 5):
        choice = rules.choose_question(_utc(2026, 11, 21, 8, minute), medications=[med], rng=random.Random(minute))
        assert choice.kind != "medication", choice
        assert choice.reason != "medication_due"


def test_meals_and_the_rotation_are_untouched():
    routine = {"id": "r1", "name": "Lunch", "kind": "meal", "time_of_day": dt.time(12, 30),
               "days_of_week": [1, 2, 3, 4, 5, 6, 7], "active": True}
    med = {"id": "m1", "name": "Blue tablet", "times": [dt.time(12, 30)], "active": True}
    choice = rules.choose_question(_utc(2026, 11, 21, 12, 50), routines=[routine], medications=[med])
    assert choice.kind == "meal" and choice.reason == "meal_time"
