"""Suspected falls: the watch detects them, the server keeps the deadline.

The watch's accelerometer heuristic (impact, then stillness) starts a countdown
on the wrist and tells us at once. We open an `asking` alert of kind
`suspected_fall` with a deadline a little after the watch's own countdown, so a
watch that dies mid-countdown still escalates. "I'm OK" resolves it; Help, or
silence, opens the SOS with the location the watch sends. Fall detection is on
by default and a carer can turn it off per person, in which case a start is
refused and the watch is told to stop.

A fall countdown on the watch is one *incident* with its own id, sent with every event for it
(D-092). The server holds at most one unresolved fall alert per person and never drops a
detection:

  * a start while a fall alert is unresolved (asking, open, escalating or acknowledged) is
    attached to that alert: recorded in `details.detections`, nothing new opened, and the
    deadline (`next_action_at`) left exactly as it was;
  * "I'm OK" resolves the asking alert only when it names the latest incident attached to it; an
    OK for an older incident (one that arrived after a newer detection) is recorded and refused,
    and the alert keeps asking until its original deadline;
  * Help, or the end of a countdown, while a fall SOS is already open returns that SOS;
  * every change is made under a per-person transaction lock, so concurrent events cannot open
    two alerts.

Events without an incident id (a watch from before D-092) attach and resolve as before, except
that a second start is attached rather than refused.

"I'm OK" is not the end of it (safety audit R23, D-155). In the same transaction that resolves
the asking alert:

  * the circle is told once, as a `fall_answered_ok` notice: "{name}'s watch detected a possible
    fall at HH:MM; {name} answered that they are OK. Please check on them later." (one notice per
    fall; an earlier one still open does not swallow it);
  * a safety check-in ("Are you still OK after your fall earlier?") is scheduled
    `fall_follow_up_minutes` later (default 10, 1 to 120). When it falls due, an `asking` alert of
    kind `suspected_fall` (details.source = 'fall_follow_up') is opened with the server's own
    deadline (`ask_first_wait_s`), by the watch collecting the question or by the monitoring pass
    if the watch never does. The answer goes down the ordinary ask-first path (care/askfirst.py):
    OK resolves it, an unclear answer keeps the deadline, Help or silence opens the SOS. The fall
    alert's details record `follow_up_checkin_id`, `follow_up_due_at` and `told_circle_alert_id`.

A hard knock while the watch is OFF the wrist (safety audit R12, D-155) is never a fall: the
watch reports it (`POST /devices/me/impact-off-wrist`) and the circle gets a `watch_knock` notice
that the watch may be damaged. Knocks while the notice is open are recorded on it.

None of the thresholds here is a medical claim; they are the carer's settings.
"""
from __future__ import annotations

import datetime as dt
import json
from typing import Optional

from core.identity.db_context import workspace_connection
from core.identity.principal import Principal

from . import askfirst, location
from . import checkins as rules
from .monitoring import NOTICE, SOS, Observation

#: Seconds the server waits beyond the watch's countdown before opening the SOS itself.
SERVER_GRACE_S = 10
KIND = "suspected_fall"
#: The notice told to the circle when the person answered "I'm OK" to a fall (D-155).
ANSWERED_OK_KIND = "fall_answered_ok"
#: The notice when the watch took a hard knock while off the wrist (D-155). Never a fall.
KNOCK_KIND = "watch_knock"
#: `details.source` of the asking alert that carries the follow-up question.
FOLLOW_UP_SOURCE = "fall_follow_up"
FOLLOW_UP_QUESTION = "{name}. Are you still OK after your fall earlier? Tap I'm OK, or say help."
ANSWERED_OK_SUMMARY = ("{name}'s watch detected a possible fall at {time}; {name} answered that they are OK. "
                       "Please check on them later.")
FOLLOW_UP_SUMMARY = ("The follow-up question after the fall at {time} ({name} said they were OK then): "
                     "{name} is being asked whether they are still OK.")
KNOCK_SUMMARY = "{name}'s watch took a hard knock while it was off the wrist; it may be damaged. Please check it."


class FallDetectionOff(RuntimeError):
    """The carer turned fall detection off for this person."""


def _now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def watch_settings(settings: dict) -> dict:
    """What the watch needs to run its detector: the carer's fall settings."""
    return {
        "fall_detection_enabled": bool(settings.get("fall_detection_enabled", True)),
        "fall_countdown_s": int(settings.get("fall_countdown_s", 30)),
        "fall_impact_g": float(settings.get("fall_impact_g", 2.5)),
        "fall_still_seconds": int(settings.get("fall_still_seconds", 20)),
        "fall_still_threshold_g": float(settings.get("fall_still_threshold_g", 0.3)),
    }


def summary(peak_g: Optional[float], still_seconds: Optional[int]) -> str:
    peak = f" ({peak_g:.1f} g)" if peak_g is not None else ""
    if still_seconds is not None and int(still_seconds) == 0:
        # The watch's fall model (v3, see the watch's RecoveringFallDetector) raises a suspected fall
        # from the impact and the movement around it, without the rule's stillness wait; the rule
        # always sends at least 5 seconds, so 0 means the model. Describe the signal, not a diagnosis.
        return (f"The watch detected a hard impact{peak} and a movement pattern its model flags; "
                f"it did not wait for stillness. The person is being asked if they are OK.")
    still = f" {int(still_seconds)} seconds" if still_seconds is not None else ""
    return (f"The watch detected a hard impact{peak} followed by{still} without movement. "
            f"The person is being asked if they are OK.")


class StaleAnswer(RuntimeError):
    """An "I'm OK" for an incident older than the latest detection attached to the alert."""


UNRESOLVED = ("asking", "open", "escalating", "acknowledged")


async def lock_person(conn, person_id) -> None:
    """Serialise fall events for one person until the transaction ends (concurrent starts, Help
    and OK from the outbox and the sync worker must never open two alerts)."""
    await conn.execute("SELECT pg_advisory_xact_lock(hashtextextended($1, 0))", f"care_fall:{person_id}")


def _details(row) -> dict:
    d = row["details"]
    return json.loads(d) if isinstance(d, str) else dict(d or {})


def _detection(body: dict, now: dt.datetime) -> dict:
    return {"incident_id": body.get("incident_id"), "detection": int(body.get("detection") or 1),
            "peak_g": body.get("peak_g"), "still_seconds": body.get("still_seconds"),
            "received_at": now.isoformat() if isinstance(now, dt.datetime) else str(now)}


async def unresolved_alert(conn, person_id) -> Optional[dict]:
    row = await conn.fetchrow(
        "SELECT * FROM care_alerts WHERE person_id = $1 AND kind = $2 AND status = ANY($3::text[]) "
        "ORDER BY opened_at DESC LIMIT 1", person_id, KIND, list(UNRESOLVED))
    return dict(row) if row else None


async def attach(conn, alert: dict, record: dict) -> dict:
    """Record a detection on the alert already held. The deadline and status are not touched.
    The same (incident, detection) twice is recorded once."""
    details = _details(alert)
    detections = list(details.get("detections") or [])
    incident = record.get("incident_id")
    if not (incident and any(d.get("incident_id") == incident and d.get("detection") == record["detection"]
                             for d in detections)):
        detections.append(record)
    details["detections"] = detections
    if incident:
        ids = list(details.get("incident_ids") or [])
        if incident not in ids:
            ids.append(incident)
        details["incident_ids"] = ids
    row = await conn.fetchrow("UPDATE care_alerts SET details = $2::jsonb WHERE id = $1 RETURNING *",
                              alert["id"], json.dumps(details, default=str))
    out = dict(row)
    out["details"] = details
    out["attached"] = True
    return out


async def start(principal: Principal, device: dict, body: dict) -> Optional[dict]:
    """A detection from the watch's countdown. Opens the asking alert, or, when a fall alert is
    already unresolved for the person, attaches the detection to it (D-092). None only when the
    person is archived or has no settings. A person whose check-ins are paused (D-161) is still
    asked and still escalated: pausing never pauses falls."""
    now = body.get("now") or _now()
    async with workspace_connection(principal) as conn:
        await lock_person(conn, device["person_id"])
        person = await conn.fetchrow("SELECT * FROM care_people WHERE id = $1 AND status IN ('active', 'paused')", device["person_id"])
        settings = await conn.fetchrow("SELECT * FROM care_safety_settings WHERE person_id = $1", device["person_id"])
        if person is None or settings is None:
            return None
        if not settings["fall_detection_enabled"]:
            raise FallDetectionOff("Fall detection is turned off for this person.")
        record = _detection(body, now)
        existing = await unresolved_alert(conn, device["person_id"])
        if existing is not None:
            return await attach(conn, existing, record)
        countdown = int(settings["fall_countdown_s"])
        incident = body.get("incident_id")
        obs = Observation(KIND, SOS, summary(body.get("peak_g"), body.get("still_seconds")),
                          {"peak_g": body.get("peak_g"), "still_seconds": body.get("still_seconds"),
                           "countdown_s": countdown, "device_id": str(device["id"]), "source": "watch_fall_detector",
                           "incident_id": incident, "incident_ids": [incident] if incident else [],
                           "detections": [record]})
        wait_settings = dict(settings)
        wait_settings["ask_first_wait_s"] = countdown + SERVER_GRACE_S
        alert = await askfirst.start(conn, dict(person), wait_settings, obs, now, with_checkin=False)
        if alert is None:
            return None
        return alert


async def answered_ok(principal: Principal, device: dict, now: Optional[dt.datetime] = None,
                      incident_id: Optional[str] = None) -> Optional[dict]:
    """The person tapped I'm OK during the countdown. With an incident id, only an OK for the
    latest incident attached to the asking alert resolves it; an OK for an older one raises
    StaleAnswer and the alert keeps asking with its original deadline (D-092)."""
    now = now or _now()
    async with workspace_connection(principal) as conn:
        await lock_person(conn, device["person_id"])
        alert = await conn.fetchrow(
            "SELECT * FROM care_alerts WHERE person_id = $1 AND kind = $2 AND status = 'asking' "
            "ORDER BY opened_at DESC LIMIT 1", device["person_id"], KIND)
        if alert is None:
            return None
        details = _details(alert)
        ids = list(details.get("incident_ids") or [])
        if incident_id and ids and ids[-1] != incident_id:
            details.setdefault("answers_not_applied", []).append(
                {"incident_id": incident_id, "answer": "ok", "received_at": now.isoformat(),
                 "reason": "a later detection is attached to this alert"})
            await conn.execute("UPDATE care_alerts SET details = $2::jsonb WHERE id = $1", alert["id"],
                               json.dumps(details, default=str))
            raise StaleAnswer("A later detection is attached to this fall alert; it is still asking.")
        details["outcome"] = "answered_ok"
        if details.get("source") != FOLLOW_UP_SOURCE:
            # Not silent (R23, D-155): the circle is told once and a follow-up question is scheduled.
            # An OK to the follow-up question itself ends the matter: no follow-up to a follow-up.
            details.update(await _after_ok(conn, device, alert, details, now))
        row = await conn.fetchrow(
            "UPDATE care_alerts SET status = 'resolved', resolved_at = $2, next_action_at = NULL, resolution = $3, "
            "details = $4::jsonb WHERE id = $1 AND status = 'asking' RETURNING *",
            alert["id"], now, "The person answered the fall check: OK.", json.dumps(details, default=str))
        if row is None:
            return None
        out = dict(row)
        out["details"] = details
        return out


def _name(person) -> str:
    return person["preferred_name"] or person["display_name"]


def _local_time(at: dt.datetime, person) -> str:
    return rules.local_now(at, person["timezone"]).strftime("%H:%M")


async def _after_ok(conn, device: dict, alert, details: dict, now: dt.datetime) -> dict:
    """The notice to the circle and the scheduled follow-up check-in; what to record on the fall alert."""
    person = await conn.fetchrow("SELECT * FROM care_people WHERE id = $1", device["person_id"])
    settings = await conn.fetchrow("SELECT * FROM care_safety_settings WHERE person_id = $1", device["person_id"])
    if person is None:
        return {}
    name = _name(person)
    fell_at = alert["opened_at"]
    minutes = int((settings["fall_follow_up_minutes"] if settings is not None else None) or 10)
    due = now + dt.timedelta(minutes=minutes)
    checkin_id = await conn.fetchval(
        "INSERT INTO care_checkins (person_id, scheduled_at, status, question_kind, question_text) "
        "VALUES ($1, $2, 'scheduled', 'safety', $3) RETURNING id",
        person["id"], due, FOLLOW_UP_QUESTION.format(name=name))
    notice = {"summary": ANSWERED_OK_SUMMARY.format(name=name, time=_local_time(fell_at, person)),
              "fall_alert_id": str(alert["id"]), "fell_at": fell_at.isoformat(), "device_id": str(device["id"]),
              "follow_up_checkin_id": str(checkin_id), "follow_up_due_at": due.isoformat()}
    notice_id = await conn.fetchval(
        "INSERT INTO care_alerts (person_id, kind, severity, status, details, opened_at, next_action_at) "
        "VALUES ($1, $2, $3, 'open', $4::jsonb, $5, $5) RETURNING id",
        person["id"], ANSWERED_OK_KIND, NOTICE, json.dumps(notice), now)
    return {"follow_up_checkin_id": str(checkin_id), "follow_up_due_at": due.isoformat(),
            "told_circle_alert_id": str(notice_id)}


_FOLLOW_UP_DUE_SQL = """
    SELECT c.*, a.id AS fall_alert_id, a.opened_at AS fell_at, a.details->>'device_id' AS device_id
      FROM care_checkins c
      JOIN care_alerts a ON a.person_id = c.person_id AND a.kind = 'suspected_fall'
                        AND a.details->>'follow_up_checkin_id' = c.id::text
     WHERE c.person_id = $1 AND c.question_kind = 'safety' AND c.status IN ('scheduled', 'asked', 'repeated')
       AND c.scheduled_at <= $2 AND ($3::uuid IS NULL OR c.id = $3)
       AND NOT EXISTS (SELECT 1 FROM care_alerts b WHERE b.checkin_id = c.id)
     ORDER BY c.scheduled_at
"""


async def _open_follow_up(conn, person: dict, settings: dict, row, now: dt.datetime) -> Optional[dict]:
    """The asking alert for one due follow-up check-in. None when a newer fall alert is already
    unresolved for the person: that alert is live and asking or escalating, so the follow-up
    question is superseded and its check-in is cancelled on the record."""
    held = await unresolved_alert(conn, person["id"])
    if held is not None:
        await conn.execute(
            "UPDATE care_checkins SET status = 'cancelled', answer_summary = $2 WHERE id = $1 AND status = 'scheduled'",
            row["id"], "Superseded: a newer fall alert is being dealt with.")
        return None
    name = _name(person)
    wait = int(settings.get("ask_first_wait_s") or 60)
    details = {"summary": FOLLOW_UP_SUMMARY.format(name=name, time=_local_time(row["fell_at"], person)),
               "source": FOLLOW_UP_SOURCE, "follow_up_of": str(row["fall_alert_id"]), "fell_at": row["fell_at"].isoformat(),
               "device_id": row["device_id"], "ask_first": True, "ask_first_wait_s": wait}
    alert = await conn.fetchrow(
        "INSERT INTO care_alerts (person_id, checkin_id, kind, severity, status, details, opened_at, next_action_at) "
        "VALUES ($1, $2, $3, $4, 'asking', $5::jsonb, $6, $7) RETURNING *",
        person["id"], row["id"], KIND, SOS, json.dumps(details), now, now + dt.timedelta(seconds=wait))
    out = dict(alert)
    out["details"] = details
    return out


async def open_due_follow_ups(conn, person: dict, settings: dict, now: dt.datetime) -> list[dict]:
    """Every fall follow-up check-in of this person that is due and has no alert yet gets its asking
    alert, deadline `ask_first_wait_s` from now (the monitoring pass, for a watch that never
    collects the question; care/escalation.evaluate_person). The deadline is the server's: silence
    opens the SOS through care/askfirst.promote_overdue."""
    await lock_person(conn, person["id"])
    out = []
    for row in await conn.fetch(_FOLLOW_UP_DUE_SQL, person["id"], now, None):
        alert = await _open_follow_up(conn, person, settings, row, now)
        if alert is not None:
            out.append(alert)
    return out


async def ensure_follow_up_alert(conn, person: dict, settings: dict, checkin: dict, now: dt.datetime) -> Optional[dict]:
    """The watch is collecting a safety check-in: if it is a fall follow-up without an alert yet,
    open the asking alert now, so the deadline runs from the moment the question is asked and an
    answer finds the alert it belongs to (care/checkin_cycle.due_checkin)."""
    if checkin.get("question_kind") != "safety":
        return None
    await lock_person(conn, person["id"])
    for row in await conn.fetch(_FOLLOW_UP_DUE_SQL, person["id"], now, checkin["id"]):
        return await _open_follow_up(conn, person, settings, row, now)
    return None


async def impact_off_wrist(principal: Principal, device: dict, body: dict) -> Optional[dict]:
    """A hard knock while the watch was off the wrist (R12, D-155): a `watch_knock` notice that the
    watch may be damaged, told to the circle once. A knock while that notice is still open is
    recorded on it (`attached: true`). Never a fall alert, whatever the peak. None when the
    person is unknown."""
    now = _now()
    recorded = body.get("recorded_at")
    knock = {"peak_g": body.get("peak_g"), "recorded_at": recorded.isoformat() if isinstance(recorded, dt.datetime) else str(recorded),
             "received_at": now.isoformat()}
    async with workspace_connection(principal) as conn:
        await lock_person(conn, device["person_id"])
        person = await conn.fetchrow("SELECT * FROM care_people WHERE id = $1", device["person_id"])
        if person is None:
            return None
        existing = await conn.fetchrow(
            "SELECT * FROM care_alerts WHERE person_id = $1 AND kind = $2 AND status = ANY($3::text[]) "
            "ORDER BY opened_at DESC LIMIT 1", device["person_id"], KNOCK_KIND, list(UNRESOLVED))
        if existing is not None:
            details = _details(existing)
            knocks = list(details.get("knocks") or [])
            if not any(k.get("recorded_at") == knock["recorded_at"] for k in knocks):
                knocks.append(knock)
            details["knocks"] = knocks
            details["peak_g"] = max((float(k["peak_g"]) for k in knocks if k.get("peak_g") is not None), default=None)
            row = await conn.fetchrow("UPDATE care_alerts SET details = $2::jsonb WHERE id = $1 RETURNING *",
                                      existing["id"], json.dumps(details, default=str))
            out = dict(row)
            out["details"] = details
            out["attached"] = True
            return out
        details = {"summary": KNOCK_SUMMARY.format(name=_name(person)), "peak_g": body.get("peak_g"),
                   "recorded_at": knock["recorded_at"], "device_id": str(device["id"]),
                   "source": "watch_impact_off_wrist", "knocks": [knock]}
        row = await conn.fetchrow(
            "INSERT INTO care_alerts (person_id, kind, severity, status, details, opened_at, next_action_at) "
            "VALUES ($1, $2, $3, 'open', $4::jsonb, $5, $5) RETURNING *",
            device["person_id"], KNOCK_KIND, NOTICE, json.dumps(details, default=str), now)
        out = dict(row)
        out["details"] = details
        return out


async def confirmed(conn, device: dict, body: dict, now: dt.datetime) -> Optional[dict]:
    """Help, or silence, during the countdown: the asking alert opens with the
    watch's location. A fall SOS already open is returned as it is (with the location if it had
    none), never a second one (D-092). None when no fall alert is unresolved (the SOS path then
    opens a suspected_fall alert of its own). The caller holds `lock_person`."""
    row = await conn.fetchrow(
        "UPDATE care_alerts SET status = 'open', next_action_at = $2, "
        "details = details || $3::jsonb WHERE person_id = $1 AND kind = $4 AND status = 'asking' RETURNING *",
        device["person_id"], now, json.dumps({"outcome": "no_answer" if body.get("via") == "fall" else "asked_for_help"}),
        KIND)
    from . import repository as repo
    loc = location.from_body(body.get("location"))
    if row is None:
        if body.get("via") != "fall":
            return None
        held = await unresolved_alert(conn, device["person_id"])
        if held is None:
            return None
        held = await attach(conn, held, {"incident_id": body.get("incident_id"), "detection": "help",
                                         "received_at": now.isoformat()})
        if held.get("location_latitude") is None:
            return await repo.attach_location(conn, held["id"], loc) or held
        return held
    return await repo.attach_location(conn, row["id"], loc) or repo._alert(row)
