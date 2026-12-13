"""When the care journey's tablet is due: always hours away, so no dose is asked during the test."""
from __future__ import annotations

import datetime as dt


def tablet_time(now: dt.datetime) -> str:
    """The Blue tablet's time as "HH:MM" in Edith's zone (UTC): three hours on. When three hours on
    is past midnight, three hours back instead: a time already passed today rolls to tomorrow
    (care/personal.py::_at), so the dose is as far away. 23:59 was used before and fell due inside
    the journey between 23:34 and 23:59 (run 49041261124), when its reminder replaced the question
    IRA composes (step 5)."""
    ahead = now + dt.timedelta(hours=3)
    if ahead.date() == now.date():
        return ahead.strftime("%H:%M")
    return (now - dt.timedelta(hours=3)).strftime("%H:%M")
