"""The Help button's two safety nets (safety audit R10 and R9, D-169).

**"Do you need help?" (R10).** A tap on the watch's Help button no longer sends at once: the watch
asks "Do you need help?" with Yes and No for `help_confirm_s` seconds (care_safety_settings, 10 by
default, 0 to 30; 0 sends at once, as before). The rule a frightened person depends on is that NO
ANSWER SENDS: silence, a dropped arm or a finger that never reaches Yes still sends the request at
the end of the window, and a second tap sends at once. Only an explicit "No, I'm fine" cancels, and
the watch then tells us (`POST /devices/me/help/cancelled`). We record it as a `help_cancelled`
alert that is already resolved: who cancelled (the person, on the watch), when, and the window they
were given. Nobody is messaged: nothing was asked for. Spoken "help" and a fall's Help are never
questioned; they are already deliberate.

**The Help-button test (R9).** Every `sos_test_every_days` days (30 by default, 0 is off) the
monitoring pass schedules a check-in of kind `sos_test`: "This is a test. Please press Help now."
It is scheduled only in the day (TEST_HOURS, local time, outside quiet hours), only for a person
with a paired watch, and never while an urgent or SOS alert is unresolved: a test must not be asked
of somebody who is being helped. The clock runs from the last test, or from the watch's pairing.

  * A Help press during the test reaches us as the test's answer (choice "help") and is recorded
    as passed: never an alert, never a message.
  * Anything else is a failed test, and the circle gets an `sos_test_failed` notice: no answer, an
    answer without pressing Help, or a test the watch never collected (it was off, flat or out of
    reach). One notice per person at a time; later failures are recorded on the open one.

Nothing here is a medical claim: it is a check that a button and a link work.
"""
from __future__ import annotations

import datetime as dt
import json
from typing import Optional

from core.identity.db_context import workspace_connection
from core.identity.principal import Principal

from . import checkins as rules
from .monitoring import NOTICE

KIND = "sos_test"
FAILED_KIND = "sos_test_failed"
CANCELLED_KIND = "help_cancelled"
QUESTION = "This is a test. Please press Help now."
#: The local hours (start inclusive, end exclusive) in which a test may be asked.
TEST_HOURS = (10, 18)
#: The longest "Do you need help?" window the watch may be given, in seconds.
MAX_CONFIRM_S = 30

PASSED_SUMMARY = "Pressed Help: the Help button works."
NOT_PRESSED_SUMMARY = "Answered without pressing Help: the Help button was not tested."
WHY_NO_ANSWER = "the Help button was not pressed"
WHY_ANSWERED = "{name} answered without pressing Help"
WHY_NOT_COLLECTED = "the watch did not collect the test (it may have been off, flat or out of reach)"
FAILED_SUMMARY = ("{name}'s Help-button test at {time} on {day} did not pass: {why}. Please check that the watch "
                  "is worn, charged and working, and that {name} can press Help.")
CANCELLED_SUMMARY = ("{name} pressed Help on the watch at {time} and answered No (\"I'm fine\") to \"Do you need "
                     "help?\" within {window} seconds. No request for help was sent.")

_UNRESOLVED = ("asking", "open", "escalating", "acknowledged")


def _now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _name(person) -> str:
    return (person["preferred_name"] or "").strip() or person["display_name"]


def confirm_window_s(settings: Optional[dict]) -> int:
    """The person's "Do you need help?" window, clamped to what the watch accepts."""
    value = (settings or {}).get("help_confirm_s")
    return max(0, min(MAX_CONFIRM_S, int(10 if value is None else value)))


def watch_settings(settings: Optional[dict]) -> dict:
    """What `GET /devices/me` gives the watch for its Help button."""
    return {"help_confirm_s": confirm_window_s(settings)}


async def schedule_due(conn, person: dict, settings: dict, now: dt.datetime) -> Optional[dict]:
    """The monitoring pass's step: a test check-in when one is due. Returns it, or None."""
    every = int(settings.get("sos_test_every_days") or 0)
    if every <= 0:
        return None
    local = rules.local_now(now, person["timezone"])
    if not TEST_HOURS[0] <= local.hour < TEST_HOURS[1]:
        return None
    if rules.in_quiet_hours(local.time(), settings["quiet_start"], settings["quiet_end"]):
        return None
    paired_at = await conn.fetchval(
        "SELECT max(COALESCE(paired_at, created_at)) FROM care_devices WHERE person_id = $1 AND status = 'paired'",
        person["id"])
    if paired_at is None:
        return None  # no watch to test
    if await conn.fetchval(
            "SELECT 1 FROM care_alerts WHERE person_id = $1 AND severity IN ('sos', 'urgent') "
            "AND status = ANY($2::text[]) LIMIT 1", person["id"], list(_UNRESOLVED)):
        return None
    last = await conn.fetchrow(
        "SELECT scheduled_at, status FROM care_checkins WHERE person_id = $1 AND question_kind = $2 "
        "AND status NOT IN ('skipped_quiet', 'cancelled') ORDER BY scheduled_at DESC LIMIT 1", person["id"], KIND)
    if last is not None and last["status"] in ("scheduled", "asked", "repeated"):
        return None  # one test at a time
    anchor = max(paired_at, last["scheduled_at"]) if last is not None else paired_at
    if now - anchor < dt.timedelta(days=every):
        return None
    row = await conn.fetchrow(
        "INSERT INTO care_checkins (person_id, scheduled_at, status, question_kind, question_text) "
        "VALUES ($1, $2, 'scheduled', $3, $4) RETURNING *", person["id"], now, KIND, QUESTION)
    return dict(row)


async def failed(conn, checkin: dict, now: dt.datetime, why: str) -> Optional[dict]:
    """A test that did not pass: an `sos_test_failed` notice to the circle, or this failure recorded on
    the one still open. None when the person is gone."""
    person = await conn.fetchrow("SELECT * FROM care_people WHERE id = $1", checkin["person_id"])
    if person is None:
        return None
    name = _name(person)
    asked = checkin.get("asked_at") or checkin.get("scheduled_at") or now
    local = rules.local_now(asked, person["timezone"])
    why = why.format(name=name)
    record = {"checkin_id": str(checkin["id"]), "asked_at": asked.isoformat(), "why": why,
              "recorded_at": now.isoformat()}
    existing = await conn.fetchrow(
        "SELECT * FROM care_alerts WHERE person_id = $1 AND kind = $2 AND status = ANY($3::text[]) "
        "ORDER BY opened_at DESC LIMIT 1", person["id"], FAILED_KIND, list(_UNRESOLVED))
    if existing is not None:
        details = existing["details"]
        details = json.loads(details) if isinstance(details, str) else dict(details or {})
        tests = list(details.get("tests") or [])
        if not any(t.get("checkin_id") == record["checkin_id"] for t in tests):
            tests.append(record)
        details["tests"] = tests
        row = await conn.fetchrow("UPDATE care_alerts SET details = $2::jsonb WHERE id = $1 RETURNING *",
                                  existing["id"], json.dumps(details))
        return dict(row)
    details = {"summary": FAILED_SUMMARY.format(name=name, time=local.strftime("%H:%M"),
                                                day=f"{local.day} {local.strftime('%b')}", why=why),
               "source": "sos_test", "tests": [record]}
    row = await conn.fetchrow(
        "INSERT INTO care_alerts (person_id, checkin_id, kind, severity, status, details, opened_at, next_action_at) "
        "VALUES ($1, $2, $3, $4, 'open', $5::jsonb, $6, $6) RETURNING *",
        person["id"], checkin["id"], FAILED_KIND, NOTICE, json.dumps(details), now)
    return dict(row)


async def help_cancelled(principal: Principal, device: dict, body: dict,
                         now: Optional[dt.datetime] = None) -> Optional[dict]:
    """The person answered No to "Do you need help?" on the watch: recorded, already resolved, with who
    cancelled and when. Nobody is messaged. None when the person is unknown."""
    now = now or _now()
    at = body.get("cancelled_at") or now
    if at > now:
        at = now  # a watch clock ahead of ours never dates a record in the future
    window = max(0, min(MAX_CONFIRM_S, int(body.get("confirm_window_s") or 0)))
    async with workspace_connection(principal) as conn:
        person = await conn.fetchrow("SELECT * FROM care_people WHERE id = $1", device["person_id"])
        if person is None:
            return None
        name = _name(person)
        summary = CANCELLED_SUMMARY.format(name=name, time=rules.local_now(at, person["timezone"]).strftime("%H:%M"),
                                           window=window)
        details = {"summary": summary, "cancelled_by": "person", "cancelled_on": "watch",
                   "device_id": str(device["id"]), "confirm_window_s": window, "cancelled_at": at.isoformat()}
        row = await conn.fetchrow(
            "INSERT INTO care_alerts (person_id, kind, severity, status, details, opened_at, resolved_at, "
            "resolution, resolved_by) VALUES ($1, $2, $3, 'resolved', $4::jsonb, $5, $5, $6, $7) RETURNING *",
            person["id"], CANCELLED_KIND, NOTICE, json.dumps(details), at, summary[:1000], f"{name}, on the watch"[:120])
        out = dict(row)
        out["details"] = details
        return out
