"""Is this normal? The safety rules, as pure functions.

Every rule names what was OBSERVED and the person's OWN setting it was compared
with. None of them says what it means medically: there are no built-in
thresholds, and an unset range is no rule at all.

    after a missed check-in ("No answer.") ..............................
      no movement in the window          -> no_answer_no_movement   (sos)
      heart rate outside the carer's range -> heart_rate_outside_range (sos)
      watch off the wrist                -> off_wrist_during_check  (sos)
      readings normal, person moving     -> nothing yet; N misses in a row
                                            -> missed_checkins        (urgent)
    at any time, during waking hours ......................................
      watch off the wrist for M minutes  -> off_wrist                (notice)
      battery under W % (not charging)   -> low_battery_warning      (notice)
      battery under B % (not charging)   -> low_battery              (urgent, or notice by setting)
      background sensor permission off   -> sensor_permission_off    (notice)
      no sync for S minutes              -> no_sync                  (notice; not beside watch_offline)
    at any time, day and night ............................................
      nothing heard for O minutes        -> watch_offline            (urgent, or notice by setting)
      no network or no SIM for C minutes -> connectivity_failure     (notice)
    at any time the watch is on the wrist and in touch (D-155) ............
      no movement for I minutes          -> inactivity               (urgent)
        by day `inactivity_alert_minutes` (180); in quiet hours
        `night_inactivity_alert_minutes`, 0 = off (the default, D-026)
    across one workspace (care/escalation.py, every pass) ...................
      N watches silent within M minutes  -> fleet_offline            (urgent, one for the workspace)

Safety audit R1, R8, R17, R18 (D-154): `watch_offline` is the "IRA is offline"
alert, told to staff as well as family; `no_sync` is kept for people whose
offline limit is longer than their sync limit and is not raised beside it for
the same silence. The demo seed's sample watch (care/sample_data.py), which
never reports, raises none of the silence rules. A settings mapping without the migration-127 columns
(`offline_alert_minutes`, `battery_warn_percent`, `battery_alert_severity`,
`connectivity_alert_minutes`) behaves as before 127; a stored row always has
them, with their defaults (10 minutes urgent, 30 %, urgent, 30 minutes).

"Help" (button or spoken) opens an SOS directly at ingestion (phase 2) and
never comes through here.

Severity decides what the escalation does (care/escalation.py): `sos` and
`urgent` escalate through the tiers until somebody acknowledges; `notice`
tells the carers once and waits to be resolved.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from typing import Iterable, Mapping, Optional, Sequence

from . import checkins as rules
from . import continuous

SOS = "sos"
URGENT = "urgent"
NOTICE = "notice"

#: Alert kinds added by the safety audit (migration 127).
WATCH_OFFLINE = "watch_offline"
LOW_BATTERY_WARNING = "low_battery_warning"
CONNECTIVITY_FAILURE = "connectivity_failure"
FLEET_OFFLINE = "fleet_offline"

#: One open alert per kind per person: a rule that keeps firing must not keep
#: opening alerts while the first is still being dealt with.
ESCALATING_KINDS = frozenset({"no_answer_no_movement", "heart_rate_outside_range",
                              "off_wrist_during_check", "missed_checkins", "help_requested", "inactivity"})


@dataclass(frozen=True)
class Observation:
    kind: str
    severity: str
    #: Plain words for the alert: what was seen and the setting it was compared with
    summary: str
    details: dict = field(default_factory=dict)
    checkin_id: Optional[object] = None


def _latest(readings: Iterable[Mapping], kind: str) -> Optional[Mapping]:
    best = None
    for r in readings:
        if r["kind"] == kind and (best is None or r["recorded_at"] > best["recorded_at"]):
            best = r
    return best


def movement_in_window(readings: Iterable[Mapping], since: dt.datetime) -> Optional[float]:
    """Steps and movement counts recorded since `since`, summed. None when no
    movement reading at all fell in the window (unknown is not zero)."""
    total, seen = 0.0, False
    for r in readings:
        if r["kind"] in ("steps", "movement") and r["recorded_at"] >= since:
            total += float(r["value"])
            seen = True
    return total if seen else None


def evaluate_missed_checkin(
    checkin: Mapping, settings: Mapping, readings: Sequence[Mapping], device: Optional[Mapping],
    recent_checkins: Sequence[Mapping], now: dt.datetime,
) -> list[Observation]:
    """The sensor check that follows a check-in nobody answered."""
    out: list[Observation] = []
    window = dt.timedelta(seconds=int(settings["no_movement_window_s"]))
    moved = movement_in_window(readings, now - window)
    floor = int(settings["movement_floor_steps"])
    if moved is not None and moved <= floor:
        out.append(Observation(
            "no_answer_no_movement", SOS,
            f"No answer to the check-in and no movement for {int(window.total_seconds() // 60)} minutes "
            f"(movement count {moved:g}, floor {floor}).",
            {"movement": moved, "floor": floor, "window_s": int(window.total_seconds())}, checkin["id"]))
    hr = _latest(readings, "heart_rate")
    lo, hi = continuous.heart_rate_range(settings)
    if hr is not None and (lo is not None or hi is not None) and (now - hr["recorded_at"]) <= window * 2:
        value = float(hr["value"])
        if (lo is not None and value < lo) or (hi is not None and value > hi):
            out.append(Observation(
                "heart_rate_outside_range", SOS,
                f"No answer to the check-in and the last heart-rate reading ({value:g}) is outside the "
                f"range set for this person ({lo if lo is not None else 'no lower'} to "
                f"{hi if hi is not None else 'no upper'}).",
                {"heart_rate": value, "range": [lo, hi], "recorded_at": hr["recorded_at"].isoformat()},
                checkin["id"]))
    on_wrist = _latest(readings, "on_wrist")
    worn = device.get("on_wrist") if device else None
    if on_wrist is not None and (now - on_wrist["recorded_at"]) <= window * 2:
        worn = bool(on_wrist["value"])
    if worn is False:
        out.append(Observation(
            "off_wrist_during_check", SOS,
            "No answer to the check-in and the watch is not on the wrist.",
            {"on_wrist": False}, checkin["id"]))
    if not out:
        misses = rules.missed_in_a_row(recent_checkins)
        limit = int(settings["missed_checkins_before_escalation"])
        if misses >= limit:
            out.append(Observation(
                "missed_checkins", URGENT,
                f"{misses} check-ins in a row with no answer (the limit set for this person is {limit}); "
                f"readings were in range and the person was moving.",
                {"missed_in_a_row": misses, "limit": limit}, checkin["id"]))
    return out


def _severity(settings: Mapping, key: str, fallback: str) -> str:
    value = settings.get(key)
    return value if value in (NOTICE, URGENT) else fallback


def evaluate_device(
    device: Mapping, settings: Mapping, person_timezone: str, now: dt.datetime,
    off_wrist_since: Optional[dt.datetime] = None, *, person_name: str = "",
) -> list[Observation]:
    """The quiet, carer-facing checks on the watch itself, and the two that are
    not quiet: `watch_offline` and `low_battery` (urgent by default, D-154).

    `person_name` is used in the offline wording ("IRA is offline on Tess's
    watch"); without one the alert says "the watch"."""
    out: list[Observation] = []
    local = rules.local_now(now, person_timezone)
    quiet = rules.in_quiet_hours(local.time(), settings["quiet_start"], settings["quiet_end"])
    if device.get("status") != "paired":
        return out
    if device.get("on_wrist") is False and off_wrist_since is not None:
        minutes = (now - off_wrist_since).total_seconds() / 60
        if quiet:
            # At night the watch is often charging: a longer limit, and a notice
            # for the carer in the morning, never an SOS.
            limit = int(settings.get("night_off_wrist_minutes", 60))
            if minutes >= limit:
                out.append(Observation("off_wrist_night", NOTICE,
                                       f"The watch has been off the wrist for {int(minutes)} minutes during "
                                       f"quiet hours (notice after {limit}).",
                                       {"minutes": int(minutes), "limit": limit, "quiet_hours": True}))
        else:
            limit = int(settings["off_wrist_alert_minutes"])
            if minutes >= limit:
                out.append(Observation("off_wrist", NOTICE,
                                       f"The watch has been off the wrist for {int(minutes)} minutes "
                                       f"(alert after {limit}).",
                                       {"minutes": int(minutes), "limit": limit}))
    battery = device.get("battery_percent")
    # On the charger the level is rising: a watch left charging and one dying
    # must not look the same (R8). Not reported (None) counts as not charging.
    if battery is not None and device.get("charging") is not True:
        alert_under = int(settings["battery_alert_percent"])
        warn_under = settings.get("battery_warn_percent")
        if battery < alert_under:
            out.append(Observation("low_battery", _severity(settings, "battery_alert_severity", NOTICE),
                                   f"The watch battery is at {battery} % (alert under {alert_under} %).",
                                   {"battery_percent": battery, "limit": alert_under, "charging": device.get("charging")}))
        elif warn_under is not None and battery < int(warn_under):
            out.append(Observation(LOW_BATTERY_WARNING, NOTICE,
                                   f"The watch battery is at {battery} % (warning under {int(warn_under)} %).",
                                   {"battery_percent": battery, "limit": int(warn_under), "charging": device.get("charging")}))
    if device.get("background_sensor_permission") is False:
        out.append(Observation("sensor_permission_off", NOTICE,
                               "The watch's background sensor permission is switched off, so readings "
                               "cannot be collected between check-ins.", {}))
    from . import sample_data
    if sample_data.is_sample_device(device):
        # The demo seed's sample watch never reports: it is not a watch on anyone's wrist, and
        # its alerts are "never a reason for attention" (care/overview.py). Silence from it is
        # not "IRA offline"; the fleet rule leaves it out for the same reason.
        return out
    last_sync = device.get("last_sync_at") or device.get("paired_at")
    if last_sync is not None:
        minutes = (now - last_sync).total_seconds() / 60
        offline_after = settings.get("offline_alert_minutes")
        offline = offline_after is not None and minutes >= int(offline_after)
        if offline:
            # R1: "IRA is offline". Day and night: a watch that has gone quiet is
            # not a charging watch, and a charging watch still reports.
            whose = f"{person_name}'s watch" if person_name else "the watch"
            out.append(Observation(WATCH_OFFLINE, _severity(settings, "offline_alert_severity", URGENT),
                                   f"IRA is offline on {whose}: nothing has been heard from it for {int(minutes)} minutes.",
                                   {"minutes": int(minutes), "limit": int(offline_after),
                                    "last_sync_at": last_sync.isoformat()}))
        limit = int(settings["sync_alert_minutes"])
        if minutes >= limit and not offline:
            # Kept for people whose offline limit is the longer one; one silence, one alert.
            out.append(Observation("no_sync", NOTICE,
                                   f"The watch has not synced for {int(minutes)} minutes (alert after {limit}).",
                                   {"minutes": int(minutes), "limit": limit}))
    lost_at = device.get("connectivity_lost_at")
    connectivity_after = settings.get("connectivity_alert_minutes")
    if lost_at is not None and connectivity_after is not None:
        # R17: the watch is reporting (over Wi-Fi) and says it has no way out when it leaves it.
        minutes = (now - lost_at).total_seconds() / 60
        limit = int(connectivity_after)
        if minutes >= limit:
            what = "no SIM card" if device.get("sim_state") == "absent" else "no mobile network"
            out.append(Observation(CONNECTIVITY_FAILURE, NOTICE,
                                   f"The watch has reported {what} for {int(minutes)} minutes (notice after {limit}): "
                                   f"it may not be able to send an alert when it is away from Wi-Fi.",
                                   {"minutes": int(minutes), "limit": limit, "network": device.get("network"),
                                    "sim_state": device.get("sim_state"), "since": lost_at.isoformat()}))
    return out


def evaluate_inactivity(
    readings: Iterable[Mapping], device: Optional[Mapping], settings: Mapping, person_timezone: str,
    now: dt.datetime, *, handled_at: Optional[dt.datetime] = None,
) -> list[Observation]:
    """The all-day safety net (safety audit R20, D-155): the person has not moved for longer than
    their setting while the watch was on the wrist and in touch.

    Settings: `inactivity_alert_minutes` (default 180, 30 to 1440) by day and
    `night_inactivity_alert_minutes` in quiet hours (default 0 = off: at night no movement raises
    nothing, D-026; else 30 to 1440). `movement_floor_steps` is the floor the window's movement
    count is compared with, as for a missed check-in.

    What it will NOT say:
      * a watch that has not synced within `sync_alert_minutes`, or has no sync at all, is silent:
        that is the no-sync rule's job, not a still person;
      * a watch off the wrist is the off-wrist rules' job; an unknown wrist state counts;
      * no movement reading at all inside the window is unknown, never zero;
      * the count starts when quiet hours end (or begin): a window that reaches back across the
        boundary says nothing yet, so nobody is woken at 07:01 for a night's sleep;
      * a still period a carer already resolved (`handled_at` inside the window) is not raised
        again until a whole new window has passed.
    """
    if device is None or device.get("status") != "paired" or device.get("on_wrist") is False:
        return []
    last_sync = device.get("last_sync_at")
    if last_sync is None or (now - last_sync) > dt.timedelta(minutes=int(settings.get("sync_alert_minutes", 30))):
        return []
    local = rules.local_now(now, person_timezone)
    quiet = rules.in_quiet_hours(local.time(), settings["quiet_start"], settings["quiet_end"])
    limit = int(settings.get("night_inactivity_alert_minutes", 0) if quiet else settings.get("inactivity_alert_minutes", 180))
    if limit <= 0:
        return []
    since = now - dt.timedelta(minutes=limit)
    if rules.in_quiet_hours(rules.local_now(since, person_timezone).time(), settings["quiet_start"], settings["quiet_end"]) != quiet:
        return []
    if handled_at is not None and handled_at >= since:
        return []
    moved = movement_in_window(readings, since)
    if moved is None:
        return []
    floor = int(settings.get("movement_floor_steps", 1))
    if moved > floor:
        return []
    when = "quiet hours" if quiet else "the day"
    return [Observation(
        "inactivity", URGENT,
        f"No movement for {limit} minutes while the watch was on the wrist and in touch (movement count {moved:g}, "
        f"floor {floor}; the limit set for this person during {when} is {limit} minutes).",
        {"movement": moved, "floor": floor, "limit_minutes": limit, "quiet_hours": quiet, "since": since.isoformat(),
         "last_sync_at": last_sync.isoformat()})]
def fleet_offline_cluster(silent_since: Sequence[dt.datetime], *, threshold: int,
                          window_minutes: int) -> Optional[list[dt.datetime]]:
    """R18: the earliest group of at least `threshold` silence times that fall within
    `window_minutes` of each other (inclusive), sorted; None when there is none.
    `silent_since` are the last-heard times of watches already past their offline limit."""
    times = sorted(silent_since)
    if threshold < 1 or len(times) < threshold:
        return None
    window = dt.timedelta(minutes=window_minutes)
    for i in range(len(times) - threshold + 1):
        j = i
        while j + 1 < len(times) and times[j + 1] - times[i] <= window:
            j += 1
        if j - i + 1 >= threshold:
            return times[i:j + 1]
    return None


def fleet_offline_summary(names: Sequence[str], *, window_minutes: int) -> str:
    return (f"IRA is offline on {len(names)} watches at once ({', '.join(names)}): nothing has been heard from "
            f"them and they went quiet within {window_minutes} minutes of each other. This may be the home's "
            f"Wi-Fi or power.")


def no_diagnosis_words(text: str) -> bool:
    """A guard the tests pin: alert wording describes, it does not diagnose."""
    lowered = text.lower()
    return not any(w in lowered for w in (
        "diagnos", "arrhythm", "bradycard", "tachycard", "cardiac", "stroke", "heart attack",
        "hypotens", "hypertens", "sepsis", "unconscious", "fall risk", "dementia", "medical emergency"))
