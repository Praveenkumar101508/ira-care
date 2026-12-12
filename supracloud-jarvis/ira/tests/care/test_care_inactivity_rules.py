"""The all-day inactivity rule (safety audit R20, D-155), as a pure function.

A person who is still for longer than their setting while the watch is on the wrist and in touch
is an `inactivity` alert (urgent). The watch being silent is the no-sync rule's business; a watch
off the wrist is the off-wrist rules'; no movement readings at all is unknown, never zero; the
count starts when quiet hours end; at night the rule is off unless the carer turns it on.
"""
from __future__ import annotations

import datetime as dt

from care import monitoring

UTC = dt.timezone.utc
NOW = dt.datetime(2026, 11, 21, 14, 0, tzinfo=UTC)
SETTINGS = {
    "no_movement_window_s": 180, "movement_floor_steps": 1, "quiet_start": dt.time(22, 0), "quiet_end": dt.time(7, 0),
    "sync_alert_minutes": 30, "inactivity_alert_minutes": 180, "night_inactivity_alert_minutes": 0,
}
DEVICE = {"status": "paired", "on_wrist": True, "last_sync_at": NOW - dt.timedelta(minutes=2)}


def _still(minutes: int, now=NOW, every=15):
    """Zero-step readings every `every` minutes over the last `minutes` minutes."""
    return [{"kind": "steps", "value": 0, "recorded_at": now - dt.timedelta(minutes=m)} for m in range(0, minutes + 1, every)]


def _eval(readings, device=DEVICE, settings=SETTINGS, now=NOW, tz="UTC", handled_at=None):
    return monitoring.evaluate_inactivity(readings, device, settings, tz, now, handled_at=handled_at)


def test_still_for_longer_than_the_setting_is_one_urgent_alert():
    obs = _eval(_still(181))
    assert [o.kind for o in obs] == ["inactivity"] and obs[0].severity == "urgent"
    assert "180" in obs[0].summary and monitoring.no_diagnosis_words(obs[0].summary)
    assert obs[0].details["limit_minutes"] == 180 and obs[0].details["quiet_hours"] is False


def test_moving_resets_the_count():
    readings = _still(181) + [{"kind": "steps", "value": 25, "recorded_at": NOW - dt.timedelta(minutes=100)}]
    assert _eval(readings) == []
    recent = _still(181) + [{"kind": "movement", "value": 3, "recorded_at": NOW - dt.timedelta(minutes=1)}]
    assert _eval(recent) == []


def test_a_silent_watch_is_not_an_inactive_person():
    silent = dict(DEVICE, last_sync_at=NOW - dt.timedelta(minutes=45))
    assert _eval(_still(181), device=silent) == [], "no sync for 45 minutes: the no-sync rule's job"
    assert _eval(_still(181), device=dict(DEVICE, last_sync_at=None)) == []
    assert _eval(_still(181), device=None) == []
    assert _eval(_still(181), device=dict(DEVICE, status="pending")) == []


def test_off_the_wrist_is_the_off_wrist_rules_business_but_unknown_wrist_counts():
    assert _eval(_still(181), device=dict(DEVICE, on_wrist=False)) == []
    assert [o.kind for o in _eval(_still(181), device=dict(DEVICE, on_wrist=None))] == ["inactivity"]


def test_no_movement_readings_at_all_is_unknown_not_zero():
    assert _eval([]) == []
    old_only = [{"kind": "steps", "value": 0, "recorded_at": NOW - dt.timedelta(minutes=400)}]
    assert _eval(old_only) == [], "nothing recorded inside the window says nothing about the window"
    assert _eval([{"kind": "heart_rate", "value": 70, "recorded_at": NOW}]) == []


def test_at_night_the_rule_is_off_by_default_and_on_only_when_the_carer_sets_it():
    night = dt.datetime(2026, 11, 21, 3, 0, tzinfo=UTC)
    device = dict(DEVICE, last_sync_at=night - dt.timedelta(minutes=1))
    assert _eval(_still(300, now=night), device=device, now=night) == []
    on = dict(SETTINGS, night_inactivity_alert_minutes=120)
    obs = _eval(_still(300, now=night), device=device, settings=on, now=night)
    assert [o.kind for o in obs] == ["inactivity"] and obs[0].details["quiet_hours"] is True and obs[0].details["limit_minutes"] == 120
    # The night window may not reach back into the day: at 23:00 only an hour of quiet has passed.
    early = dt.datetime(2026, 11, 21, 23, 0, tzinfo=UTC)
    assert _eval(_still(300, now=early), device=dict(DEVICE, last_sync_at=early), settings=on, now=early) == []


def test_the_day_count_starts_when_quiet_hours_end():
    morning = dt.datetime(2026, 11, 21, 9, 0, tzinfo=UTC)  # quiet ended at 07:00: two hours of day so far
    device = dict(DEVICE, last_sync_at=morning)
    assert _eval(_still(300, now=morning), device=device, now=morning) == []
    later = dt.datetime(2026, 11, 21, 10, 1, tzinfo=UTC)
    assert [o.kind for o in _eval(_still(300, now=later), device=dict(DEVICE, last_sync_at=later), now=later)] == ["inactivity"]


def test_a_still_period_a_carer_already_dealt_with_is_not_raised_again_until_a_new_one_passes():
    handled = NOW - dt.timedelta(minutes=30)
    assert _eval(_still(400), handled_at=handled) == []
    long_ago = NOW - dt.timedelta(minutes=200)
    assert [o.kind for o in _eval(_still(400), handled_at=long_ago)] == ["inactivity"]


def test_the_person_timezone_decides_quiet_hours():
    # 03:00 UTC is 03:00 in London (quiet) and 14:00 in Auckland (day).
    at = dt.datetime(2026, 11, 21, 3, 0, tzinfo=UTC)
    device = dict(DEVICE, last_sync_at=at)
    assert _eval(_still(300, now=at), device=device, now=at, tz="Europe/London") == []
    assert [o.kind for o in _eval(_still(300, now=at), device=device, now=at, tz="Pacific/Auckland")] == ["inactivity"]


def test_inactivity_is_an_escalating_kind_with_one_open_alert_at_a_time():
    assert "inactivity" in monitoring.ESCALATING_KINDS
