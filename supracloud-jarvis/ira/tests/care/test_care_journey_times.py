"""The care journey's tablet time is never due during the journey, whatever the clock says.

Run 49041261124 (23:5x UTC): the journey chose 23:59 for the tablet when three hours on
crossed midnight, the dose fell due inside the test, and its reminder replaced the question
IRA composes (step 5 read `template`, not `model`). The time is now chosen so the dose is
hours away at every minute of the day."""
from __future__ import annotations

import datetime as dt

from care import personal
from tests.tenancy._journey_times import tablet_time

UTC = dt.timezone.utc


def test_the_tablet_is_hours_away_at_every_minute_of_the_day():
    day = dt.datetime(2026, 12, 12, tzinfo=UTC)
    for minute in range(24 * 60):
        now = day + dt.timedelta(minutes=minute)
        hh, mm = (int(x) for x in tablet_time(now).split(":"))
        due = personal._at(now, hh, mm)
        assert due - now >= dt.timedelta(hours=3), f"at {now:%H:%M} the tablet ({hh:02d}:{mm:02d}) is due at {due:%H:%M} the same day"


def test_the_old_choice_fell_due_inside_the_journey_near_midnight():
    """The negative control: 23:59 at 23:50 is nine minutes away, inside the journey's 25-minute step."""
    now = dt.datetime(2026, 12, 12, 23, 50, tzinfo=UTC)
    assert personal._at(now, 23, 59) - now < dt.timedelta(minutes=25)
    assert tablet_time(now) == "20:50"
