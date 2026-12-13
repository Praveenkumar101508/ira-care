"""The SOS chain: who is told, in what order, and what happens when nobody answers.

    tier 1  family and carer (circle tier 1, by priority): push, text, call
            -> wait `ack_wait_minutes` for an acknowledgement
    tier 2  the care organisation (circle tier 2): the same
            -> wait again
    tier 3  a monitoring-centre adapter if one is configured; otherwise tiers 1
            and 2 are repeated and the family app shows "call 999 now"
            -> and again, until somebody acknowledges or resolves

Every attempt is a `care_alert_attempts` row, whatever the outcome. The chain
writes each message as a `queued` row in the same transaction that moves the
alert on; `care/delivery.py` sends them after that transaction has committed,
so a crash or a slow provider can neither lose a message nor hold up anyone
else's alert, and two workers cannot send the same tier twice. An
acknowledgement ("I'm on my way") sets `next_action_at` to NULL and the chain
stops. A `notice` tells the tier-1 circle once and does not escalate.

Safety audit R18 (D-154): after the people, `run_workspace` runs one workspace
rule, `fleet_offline`: when at least `IRA_CARE_FLEET_OFFLINE_THRESHOLD` watches
(default 3) already past their offline limit went quiet within
`IRA_CARE_FLEET_OFFLINE_WINDOW_MINUTES` (default 15) of each other, ONE urgent
alert is opened for the workspace. `care_alerts` needs a person, so it sits on
the record of the person whose watch went quiet last, with `details.fleet` true
and everyone affected named in `details.affected`; its text says it is about
several watches. It escalates through that person's circle like any urgent
alert, and a second is not opened while one is unresolved anywhere in the
workspace. The sample watch of the demo seed is never counted.

**The system never dials 999.** `care/providers.py` refuses emergency numbers
before any provider is reached.
"""
from __future__ import annotations

import datetime as dt
import json
import logging
from dataclasses import dataclass, field
from typing import Optional

from core.identity.principal import Principal

from . import consent, monitoring, providers, push
from .monitoring import Observation

logger = logging.getLogger("ira.care.escalation")

CALL_999_FLAG = "show_call_999_screen"


@dataclass
class EscalationOutcome:
    alerts_opened: int = 0
    promoted: int = 0
    tiers_run: int = 0
    attempts: int = 0
    notices: int = 0
    repeated_tier3: int = 0
    follow_ups_asked: int = 0
    re_escalated: int = 0
    #: Fall follow-up questions ("are you still OK after your fall earlier?") whose asking alert this
    #: pass opened because the watch had not collected the question (care/falls.py, D-155).
    follow_ups_opened: int = 0
    visits_late: int = 0
    visits_missed: int = 0
    #: Tiers moved on before their wait ended because every message of the tier reached a
    #: confirmed failure or went to a flagged contact (safety audit R24, D-156).
    advanced_on_failure: int = 0
    #: Test messages queued to circle members this pass (care/contacts.py, R26, D-156).
    contact_tests: int = 0
    dispatched: int = 0
    #: People paused this pass because their monitoring consent is no longer current (131, D-157).
    paused_for_consent: int = 0
    errors: int = 0
    opened: list = field(default_factory=list)


def _now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


async def open_from_observation(conn, person_id, obs: Observation, now: dt.datetime) -> Optional[dict]:
    """Open an alert for `obs` unless one of its kind is already unresolved.

    An `asking` alert counts as unresolved: while "Are you OK?" is out for a
    heart rate outside the range, a missed check-in that sees the same reading
    must not open a second SOS beside it (found by the sample-to-alert
    measurement in round 3, phase 1, which produced two alerts for one event)."""
    existing = await conn.fetchval(
        "SELECT id FROM care_alerts WHERE person_id = $1 AND kind = $2 "
        "AND status IN ('asking', 'open', 'escalating', 'acknowledged')", person_id, obs.kind)
    if existing is not None:
        return None
    details = dict(obs.details)
    details["summary"] = obs.summary
    row = await conn.fetchrow(
        """
        INSERT INTO care_alerts (person_id, checkin_id, kind, severity, status, details, opened_at, next_action_at)
        VALUES ($1, $2, $3, $4, 'open', $5::jsonb, $6, $6)
        RETURNING *
        """, person_id, obs.checkin_id, obs.kind, obs.severity, json.dumps(details), now)
    return dict(row)


async def _members(conn, person_id, tier: int) -> list[dict]:
    rows = await conn.fetch(
        "SELECT * FROM care_circle_members WHERE person_id = $1 AND tier = $2 AND active "
        "ORDER BY priority, display_name", person_id, tier)
    return [dict(r) for r in rows]


async def _attempt(conn, alert_id, tier, member_id, channel, delivery: providers.Delivery):
    return await conn.fetchval(
        "INSERT INTO care_alert_attempts (alert_id, tier, member_id, channel, outcome, detail, provider_ref) "
        "VALUES ($1, $2, $3, $4, $5, $6, $7) RETURNING id",
        alert_id, tier, member_id, channel, delivery.outcome, delivery.detail[:1000], delivery.provider_ref[:200])


async def _queue(conn, alert_id, tier, member_id, channel, wording_tier: int, now: dt.datetime):
    """A message to send, written down before anything is sent (care/delivery.py sends it)."""
    attempt_id = await conn.fetchval(
        "INSERT INTO care_alert_attempts (alert_id, tier, member_id, channel, outcome, detail, wording_tier, "
        "attempted_at) VALUES ($1, $2, $3, $4, 'queued', 'waiting to be sent', $5, $6) RETURNING id",
        alert_id, tier, member_id, channel, wording_tier, now)
    await conn.execute("INSERT INTO care_alert_dispatch (attempt_id, next_try_at) VALUES ($1, $2)", attempt_id, now)
    return attempt_id


#: One plain instruction per alert kind (R28, D-161), said after what was observed and where. Each
#: describes what to do; none diagnoses (tests/care/test_care_monitoring_rules.py pins the words against
#: monitoring.no_diagnosis_words). {name} is the person's preferred name. Kinds not listed get the general line.
WHAT_TO_DO = {
    "help_requested": "Go to {name} or call them now.",
    "no_answer_no_movement": "Go to {name} or call them now.",
    "suspected_fall": "Go to {name}; do not move them if they are hurt; if they cannot get up, get emergency help to them.",
    "heart_rate_outside_range": "Please check {name} is all right, in person or by phone.",
    "missed_checkins": "Please check {name} is all right.",
    "off_wrist_during_check": "Please check {name} is all right.",
    "low_battery": "Please charge or check the watch.",
    "no_sync": "Please charge or check the watch.",
    "watch_offline": "Please charge or check the watch.",
    "off_wrist": "Please check the watch is on {name}'s wrist.",
    "sensor_permission_off": "Please open the watch app and allow body sensors.",
    "watch_unpaired": "Please pair the watch again when you are with {name}.",
    "sos_test_failed": "Please check the watch's Help button with {name}.",
}
GENERAL_WHAT_TO_DO = "Please check {name} is all right."


def what_to_do(kind: str, name: str) -> str:
    """The instruction for `kind`, with the person's name in it."""
    return WHAT_TO_DO.get(kind, GENERAL_WHAT_TO_DO).format(name=name)


def alert_text(person: dict, alert: dict, tier: int) -> tuple[str, str]:
    """Title and body for every channel: what was observed, who, where, what to do."""
    name = person["display_name"]
    first = (person.get("preferred_name") or "").strip() or name
    todo = what_to_do(alert["kind"], first)
    summary = (alert.get("details") or {}).get("summary") or alert["kind"].replace("_", " ")
    if isinstance(alert.get("details"), str):
        try:
            summary = json.loads(alert["details"]).get("summary", summary)
        except ValueError:
            pass
    if alert["kind"] == "visit_late":
        return f"IRA CARE: a visit to {name} is late", f"{summary} Please check where the carer is."
    if alert["kind"] == "fall_answered_ok":
        # The summary already says what to do: check on the person later (D-155).
        return f"IRA CARE: {name} had a possible fall and says they are OK", summary
    if alert["kind"] == "watch_knock":
        return f"IRA CARE: {name}'s watch needs attention", summary
    if alert["kind"] == monitoring.FLEET_OFFLINE:
        from . import location
        body = (f"{summary} {name}'s watch is one of them. Please check the watches and the home's connection "
                f"now, and tap 'I'm on my way' in the IRA CARE app so everyone knows who is looking. "
                f"Alert: {location.alert_link(alert['id'])}")
        if tier >= 3:
            body += " Nobody has acknowledged this alert. If you cannot reach anyone, call 999 now."
        return "IRA CARE alert: several watches are offline at once", body
    if alert["severity"] == monitoring.NOTICE:
        return f"IRA CARE: {name}'s watch needs attention", f"{summary} {todo} Please check the watch when you can."
    if alert["kind"] == "visit_missed":
        from . import location
        return (f"IRA CARE alert for {name}",
                f"{summary} {todo} Please check on {name} now, and tap 'I'm on my way' in the IRA CARE app so everyone "
                f"knows who is going. Alert: {location.alert_link(alert['id'])}")
    if alert["kind"] == "help_requested":
        summary = f"{name} asked for help from the watch."
    from . import location
    body = (f"{summary} {location.whereabouts(alert, person)} {todo} Please check on {name} now, and tap "
            f"'I'm on my way' in the IRA CARE app so everyone knows who is going. "
            f"Alert: {location.alert_link(alert['id'])}")
    if tier >= 3:
        body += " Nobody has acknowledged this alert. If you cannot reach anyone, call 999 now."
    return f"IRA CARE alert for {name}", body


async def _tell_tier(conn, principal: Principal, person: dict, alert: dict, tier: int,
                     provider: providers.MessageProvider, outcome: EscalationOutcome,
                     *, wording_tier: Optional[int] = None,
                     push_provider: Optional[push.PushProvider] = None,
                     now: Optional[dt.datetime] = None, email_on: bool = False) -> int:
    """Reach every active member of circle `tier`. `wording_tier` is the tier
    the alert has REACHED (tier 3 wording adds 'call 999 now' when tiers 1 and
    2 are being repeated)."""
    members = await _members(conn, person["id"], tier)
    now = now or _now()
    words = wording_tier or tier
    attempts = 0
    for m in members:
        if m["push_enabled"]:
            await _queue(conn, alert["id"], tier, m["id"], "push", words, now)
            attempts += 1
        if m["sms_enabled"] and m["phone"]:
            await _queue(conn, alert["id"], tier, m["id"], "sms", words, now)
            attempts += 1
        if m["call_enabled"] and m["phone"] and alert["severity"] != monitoring.NOTICE:
            await _queue(conn, alert["id"], tier, m["id"], "call", words, now)
            attempts += 1
        # Email only when the deployment has a mail server and the member an address.
        if email_on and m["email"]:
            await _queue(conn, alert["id"], tier, m["id"], "email", words, now)
            attempts += 1
    if not members and alert["severity"] != monitoring.NOTICE:
        # Nobody in this tier: said plainly on the record, never silently passed over.
        await _attempt(conn, alert["id"], tier, None, "dashboard",
                       providers.Delivery("skipped", f"nobody is set up in tier {tier} of the circle to tell"))
        attempts += 1
    elif members and attempts == 0:
        await _attempt(conn, alert["id"], tier, None, "dashboard",
                       providers.Delivery("skipped", f"nobody in tier {tier} can be reached: no push, text or call "
                                                     f"is turned on for them"))
        attempts += 1
    if tier == 2 and members:
        await _attempt(conn, alert["id"], tier, None, "dashboard",
                       providers.Delivery("logged", "shown as a banner on the care organisation dashboard"))
        attempts += 1
    outcome.attempts += attempts
    return attempts


async def _push(conn, title: str, body: str, alert: dict, member: dict,
                provider: Optional[push.PushProvider]) -> tuple[providers.Delivery, list[dict]]:
    """A push to THIS member's registered phones only (care/push.py). Never the
    deployment-wide notifier: that one sends to every phone it knows."""
    try:
        outcome, detail, tickets = await push.send_to_member(conn, member, alert, title, body, provider)
        return providers.Delivery(outcome, detail), tickets
    except Exception as exc:  # noqa: BLE001 - a push failure is recorded, never raised
        logger.warning("care push failed: %s", type(exc).__name__)
        return providers.Delivery("failed", f"push error: {type(exc).__name__}"), []


def tier_wait(settings: Optional[dict], tier: int) -> dt.timedelta:
    """How long the chain waits after telling `tier` before the next step (safety audit R24,
    migration 129). Tier 1 waits `ack_wait_minutes`; tiers 2 and 3 their own
    `ack_wait_tier2_minutes` / `ack_wait_tier3_minutes` when set, else the same single wait,
    so a person with nothing set behaves exactly as before."""
    base = int(settings["ack_wait_minutes"]) if settings and settings.get("ack_wait_minutes") else 5
    own = None
    if settings and tier in (2, 3):
        own = settings.get(f"ack_wait_tier{tier}_minutes")
    return dt.timedelta(minutes=int(own) if own else base)


async def tier_not_reached(conn, alert_id, tier: int) -> Optional[str]:
    """Why the current tier of an alert is known NOT to have been reached, or None.

    Looks at the messages of this tier's latest telling that went to a member. Each is a
    confirmed failure (`care/contacts.FAILED_STATES`: undelivered, failed, no answer, busy)
    or went to a member flagged after repeated failures (R26). A message the provider merely
    accepted, one the log-only provider logged, or one still queued says nothing yet, so the
    tier keeps its wait. A message skipped on purpose (no phone registered for push) is
    neither; a tier whose every message was skipped is already recorded by `_tell_tier` as
    "nobody can be reached" and keeps its wait too, so a chain is never hurried by a gap in
    the circle, only by proof."""
    from . import contacts, delivery
    rows = [dict(r) for r in await conn.fetch(
        "SELECT a.id, a.channel, a.attempted_at, m.flagged_reason FROM care_alert_attempts a "
        "JOIN care_circle_members m ON m.id = a.member_id WHERE a.alert_id = $1 AND a.tier = $2 "
        "AND a.member_id IS NOT NULL ORDER BY a.attempted_at DESC", alert_id, tier)]
    if not rows:
        return None
    latest = rows[0]["attempted_at"]
    rows = [r for r in rows if r["attempted_at"] >= latest - dt.timedelta(seconds=1)]
    states = await delivery.current_states(conn, [r["id"] for r in rows])
    failed, flagged, counted = [], [], 0
    for r in rows:
        state = (states.get(r["id"]) or {}).get("outcome") or "queued"
        if state == "skipped":
            continue
        counted += 1
        if r["flagged_reason"]:
            flagged.append(r["channel"])
        elif state in contacts.FAILED_STATES:
            failed.append(f"{r['channel']} {state.replace('_', ' ')}")
        else:
            return None
    if counted == 0:
        return None
    parts = []
    if failed:
        parts.append(f"{len(failed)} message{'s' if len(failed) != 1 else ''} failed ({', '.join(failed)})")
    if flagged:
        parts.append(f"{len(flagged)} went to a flagged contact whose messages keep failing")
    return f"tier {tier} was not reached: {'; '.join(parts)}. Tier {tier + 1} told without waiting."


async def _advance_failed_tiers(conn, now: dt.datetime, outcome: EscalationOutcome) -> int:
    """Safety audit R24 (D-156): an escalating alert whose current tier (1 or 2) is proved not
    reached is made due now, with the reason written on the alert
    (`details.advanced_on_failure`, one entry per tier moved on). Tier 3 is the last step and
    repeats on its own wait, never hurried. Returns how many alerts were moved on."""
    rows = await conn.fetch(
        "SELECT id, current_tier, details FROM care_alerts WHERE status = 'escalating' AND current_tier IN (1, 2) "
        "AND severity <> $2 AND next_action_at IS NOT NULL AND next_action_at > $1 FOR UPDATE SKIP LOCKED",
        now, monitoring.NOTICE)
    moved = 0
    for row in rows:
        reason = await tier_not_reached(conn, row["id"], int(row["current_tier"]))
        if not reason:
            continue
        details = row["details"] or {}
        if isinstance(details, str):
            details = json.loads(details)
        details = dict(details)
        entries = list(details.get("advanced_on_failure") or [])
        entries.append({"tier": int(row["current_tier"]), "at": now.isoformat(), "reason": reason})
        details["advanced_on_failure"] = entries
        await conn.execute("UPDATE care_alerts SET next_action_at = $2, details = $3::jsonb WHERE id = $1",
                           row["id"], now, json.dumps(details))
        logger.warning("care escalation: %s", reason)
        moved += 1
    outcome.advanced_on_failure += moved
    return moved


async def run_due_escalations(conn, principal: Principal, now: dt.datetime, *,
                              provider: Optional[providers.MessageProvider] = None,
                              centre: Optional[providers.MonitoringCentreProvider] = None,
                              outcome: Optional[EscalationOutcome] = None,
                              push_provider: Optional[push.PushProvider] = None,
                              email_provider: Optional[providers.EmailProvider] = None) -> EscalationOutcome:
    """Advance every alert whose next action is due, inside one workspace."""
    outcome = outcome or EscalationOutcome()
    provider = provider or providers.provider_from_env()
    centre = centre or providers.monitoring_centre_from_env()
    email_provider = email_provider or providers.email_from_env()
    email_on = bool(getattr(email_provider, "configured", False))
    push_provider = push_provider or push.provider_from_env()
    # Receipts for pushes sent earlier: delivered, failed, or a dead token revoked.
    try:
        await push.fetch_receipts(conn, push_provider, now=now)
        from . import delivery
        await delivery.settle_push_attempts(conn, now)
    except Exception:  # noqa: BLE001
        logger.exception("care push receipts failed")
    # "I'm on my way" deadlines: ask the responder, then restart the chain (care/followup.py).
    from . import followup
    fu = await followup.run(conn, principal, now, push_provider=push_provider)
    outcome.follow_ups_asked += fu.asked
    outcome.re_escalated += fu.re_escalated
    # Planned visits with no arrival: late, then missed (care/visits.py).
    from . import visits
    vo = await visits.run(conn, principal, now)
    outcome.visits_late += vo.late
    outcome.visits_missed += vo.missed
    # "Are you OK?" went unanswered: the question's deadline is kept here, by
    # the server, whatever the watch did (care/askfirst.py).
    from . import askfirst
    outcome.promoted = getattr(outcome, "promoted", 0) + await askfirst.promote_overdue(conn, now)
    # A tier whose every message is a confirmed failure is not waited for (R24, D-156).
    await _advance_failed_tiers(conn, now, outcome)
    # FOR UPDATE SKIP LOCKED: an alert another worker is already moving on is
    # left to it, never told twice. The lock lasts this transaction, in which
    # the alert's next_action_at moves forward, so it is not picked up again.
    due = await conn.fetch(
        "SELECT * FROM care_alerts WHERE status IN ('open', 'escalating') AND next_action_at IS NOT NULL "
        "AND next_action_at <= $1 ORDER BY opened_at FOR UPDATE SKIP LOCKED", now)
    for row in due:
        alert = dict(row)
        if isinstance(alert.get("details"), str):
            alert["details"] = json.loads(alert["details"])
        person = await conn.fetchrow("SELECT * FROM care_people WHERE id = $1", alert["person_id"])
        settings = await conn.fetchrow("SELECT * FROM care_safety_settings WHERE person_id = $1", alert["person_id"])
        if person is None:
            continue
        person = dict(person)
        settings = dict(settings) if settings else None
        if alert["severity"] == monitoring.NOTICE:
            await _tell_tier(conn, principal, person, alert, 1, provider, outcome, push_provider=push_provider, now=now, email_on=email_on)
            await conn.execute("UPDATE care_alerts SET current_tier = 1, next_action_at = NULL WHERE id = $1",
                               alert["id"])
            outcome.notices += 1
            continue
        tier = int(alert["current_tier"]) + 1
        if tier == 1 or tier == 2:
            await _tell_tier(conn, principal, person, alert, tier, provider, outcome, push_provider=push_provider, now=now, email_on=email_on)
            await conn.execute(
                "UPDATE care_alerts SET status = 'escalating', current_tier = $2, next_action_at = $3 WHERE id = $1",
                alert["id"], tier, now + tier_wait(settings, tier))
        else:
            details = dict(alert["details"] or {})
            if getattr(centre, "configured", False):
                from . import delivery as _delivery
                delivery = await centre.raise_alarm(
                    person_label=person["display_name"], summary=details.get("summary", alert["kind"]),
                    reference=str(alert["id"]), idempotency_key=f"ira-alert-{alert['id']}",
                    callback_url=_delivery.arc_callback_url(principal.tenant_id, principal.workspace_id, alert["id"]))
                await _attempt(conn, alert["id"], 3, None, "monitoring_centre", delivery)
                outcome.attempts += 1
            else:
                await _attempt(conn, alert["id"], 3, None, "monitoring_centre",
                               providers.Delivery("skipped", "no monitoring centre configured; the family "
                                                             "is shown 'call 999 now' and tiers 1 and 2 repeat"))
                details[CALL_999_FLAG] = True
                for repeat_tier in (1, 2):
                    await _tell_tier(conn, principal, person, alert, repeat_tier, provider, outcome,
                                     wording_tier=3, push_provider=push_provider, now=now, email_on=email_on)
                outcome.repeated_tier3 += 1
            await conn.execute(
                "UPDATE care_alerts SET status = 'escalating', current_tier = 3, next_action_at = $2, "
                "details = $3::jsonb WHERE id = $1", alert["id"], now + tier_wait(settings, 3), json.dumps(details))
        outcome.tiers_run += 1
    return outcome


async def evaluate_person(conn, person: dict, settings: dict, now: dt.datetime,
                          outcome: EscalationOutcome) -> list[dict]:
    """Run the rules for one person and open what they produce."""
    opened: list[dict] = []
    device = await conn.fetchrow(
        "SELECT * FROM care_devices WHERE person_id = $1 AND status = 'paired' ORDER BY last_seen_at DESC NULLS LAST LIMIT 1",
        person["id"])
    device = dict(device) if device else None
    window = max(int(settings["no_movement_window_s"]) * 2, int(settings["sync_alert_minutes"]) * 60)
    readings = [dict(r) for r in await conn.fetch(
        "SELECT kind, value, recorded_at FROM care_vitals WHERE person_id = $1 AND recorded_at >= $2",
        person["id"], now - dt.timedelta(seconds=window))]
    recent = [dict(r) for r in await conn.fetch(
        "SELECT id, status, question_kind, scheduled_at FROM care_checkins WHERE person_id = $1 "
        "ORDER BY scheduled_at DESC LIMIT 12", person["id"])]
    observations: list[Observation] = []
    # A miss that has not been looked at yet: status 'missed' with no alert
    # row pointing at it (the sensor check happens once per miss).
    unexamined = await conn.fetch(
        "SELECT c.* FROM care_checkins c WHERE c.person_id = $1 AND c.status = 'missed' "
        "AND NOT EXISTS (SELECT 1 FROM care_alerts a WHERE a.checkin_id = c.id) "
        "AND c.answer_summary = 'No answer.' ORDER BY c.scheduled_at DESC LIMIT 3", person["id"])
    for c in unexamined:
        obs = monitoring.evaluate_missed_checkin(dict(c), settings, readings, device, recent, now)
        observations.extend(obs)
        if not obs:
            # Examined, nothing to escalate: say so on the row, so it is not re-examined.
            await conn.execute("UPDATE care_checkins SET status = 'missed', answer_summary = $2 WHERE id = $1",
                               c["id"], "No answer. Readings in range and movement seen; logged as a missed check-in.")
    if device is not None:
        off_since = None
        if device.get("on_wrist") is False:
            last_on = await conn.fetchval(
                "SELECT max(recorded_at) FROM care_vitals WHERE person_id = $1 AND kind = 'on_wrist' AND value > 0",
                person["id"])
            off_since = last_on or device.get("last_sync_at") or device.get("paired_at")
        observations.extend(monitoring.evaluate_device(device, settings, person["timezone"], now, off_since,
                                                       person_name=person.get("display_name") or ""))
        # The all-day inactivity safety net (R20, D-155): movement readings over the longer of the
        # two inactivity windows, and when a carer last resolved an inactivity alert.
        inactivity_window = max(int(settings.get("inactivity_alert_minutes") or 0),
                                int(settings.get("night_inactivity_alert_minutes") or 0))
        if inactivity_window > 0:
            movement = [dict(r) for r in await conn.fetch(
                "SELECT kind, value, recorded_at FROM care_vitals WHERE person_id = $1 AND kind IN ('steps', 'movement') "
                "AND recorded_at >= $2", person["id"], now - dt.timedelta(minutes=inactivity_window))]
            handled = await conn.fetchval(
                "SELECT max(resolved_at) FROM care_alerts WHERE person_id = $1 AND kind = 'inactivity'", person["id"])
            observations.extend(monitoring.evaluate_inactivity(movement, device, settings, person["timezone"], now,
                                                               handled_at=handled))
    # A fall answered "I'm OK" earlier whose follow-up question is due and was never collected by
    # the watch: the pass asks it itself, with the server's deadline (care/falls.py, D-155).
    from . import falls
    for alert in await falls.open_due_follow_ups(conn, person, settings, now):
        opened.append(alert)
        outcome.follow_ups_opened += 1
        outcome.opened.append({"kind": alert["kind"], "severity": alert["severity"], "id": alert["id"], "status": "asking"})
    for obs in observations:
        alert = await open_from_observation(conn, person["id"], obs, now)
        if alert is not None:
            opened.append(alert)
            outcome.alerts_opened += 1
            outcome.opened.append({"kind": alert["kind"], "severity": alert["severity"], "id": alert["id"]})
    return opened


async def evaluate_fleet(conn, now: dt.datetime, outcome: EscalationOutcome) -> Optional[dict]:
    """The workspace rule (R18): several watches silent at once is one urgent alert.

    A watch counts when it is paired, is not the demo seed's sample watch, its person is
    active, and it is already past that person's own `offline_alert_minutes`. The time it
    went quiet is its `last_sync_at`. Returns the alert opened, or None."""
    from . import ops, sample_data
    threshold, window = ops.fleet_offline_settings()
    rows = await conn.fetch(
        """
        SELECT d.person_id, p.display_name, d.last_sync_at
          FROM care_devices d
          JOIN care_people p ON p.id = d.person_id AND p.status = 'active'
          JOIN care_safety_settings s ON s.person_id = d.person_id
         WHERE d.status = 'paired' AND d.app_version <> $1 AND d.last_sync_at IS NOT NULL
           AND d.last_sync_at <= $2::timestamptz - make_interval(mins => s.offline_alert_minutes)
        """, sample_data.SAMPLE_APP_VERSION, now)
    if len(rows) < threshold:
        return None
    cluster = monitoring.fleet_offline_cluster([r["last_sync_at"] for r in rows], threshold=threshold, window_minutes=window)
    if cluster is None:
        return None
    affected = sorted((r for r in rows if r["last_sync_at"] in cluster), key=lambda r: r["last_sync_at"])
    already = await conn.fetchval(
        "SELECT id FROM care_alerts WHERE kind = $1 AND status IN ('asking', 'open', 'escalating', 'acknowledged')",
        monitoring.FLEET_OFFLINE)
    if already is not None:
        return None
    last = affected[-1]
    obs = Observation(monitoring.FLEET_OFFLINE, monitoring.URGENT,
                      monitoring.fleet_offline_summary([r["display_name"] for r in affected], window_minutes=window),
                      {"fleet": True, "count": len(affected), "threshold": threshold, "window_minutes": window,
                       "affected": [{"person_id": str(r["person_id"]), "display_name": r["display_name"],
                                     "last_sync_at": r["last_sync_at"].isoformat()} for r in affected]})
    alert = await open_from_observation(conn, last["person_id"], obs, now)
    if alert is not None:
        outcome.alerts_opened += 1
        outcome.opened.append({"kind": alert["kind"], "severity": alert["severity"], "id": alert["id"]})
    return alert


async def pause_without_consent(conn, now: dt.datetime, outcome: EscalationOutcome) -> list[dict]:
    """An active person with a paired watch and no current `monitoring` consent (it was withdrawn, or
    was never recorded) is paused, and the care circle is told once (R42, R33, D-157).

    `status = 'paused'` is what stops the check-ins: the check-in cycle and `due_checkin` run for
    active people only, and so does the rest of this pass. The watch is left paired, so recording
    a new consent and setting the person back to active (which itself needs the consent) resumes
    everything without pairing again. One `notice` alert of kind `consent_withdrawn` is opened,
    like the other notices, so the circle and the care manager see why the check-ins stopped.
    """
    from . import repository as repo
    rows = await conn.fetch(
        f"""
        SELECT p.id, p.display_name, p.preferred_name,
               EXISTS (SELECT 1 FROM care_consents c WHERE c.person_id = p.id AND c.kind = 'monitoring') AS ever_recorded
          FROM care_people p
         WHERE p.status = 'active'
           AND EXISTS (SELECT 1 FROM care_devices d WHERE d.person_id = p.id AND d.status = 'paired')
           AND NOT {repo._monitoring_consent_sql('p.id')}
        """)
    paused: list[dict] = []
    for row in rows:
        await conn.execute("UPDATE care_people SET status = 'paused', updated_at = NOW() WHERE id = $1 AND status = 'active'",
                           row["id"])
        already = await conn.fetchval(
            "SELECT 1 FROM care_alerts WHERE person_id = $1 AND kind = 'consent_withdrawn' "
            "AND status IN ('open', 'escalating', 'acknowledged') LIMIT 1", row["id"])
        alert = None
        if not already:
            alert = await repo.open_alert(conn, row["id"], kind="consent_withdrawn", severity=monitoring.NOTICE,
                                          details={"summary": consent.CONSENT_WITHDRAWN_SUMMARY,
                                                   "reason": "withdrawn" if row["ever_recorded"] else "never_recorded",
                                                   "paused_at": now.isoformat()})
            outcome.alerts_opened += 1
            outcome.opened.append({"kind": alert["kind"], "severity": alert["severity"], "id": alert["id"]})
        outcome.paused_for_consent += 1
        paused.append({"person_id": row["id"], "alert_id": alert["id"] if alert else None})
        logger.info("care monitoring: a person was paused because no current monitoring consent is recorded")
    return paused


async def run_workspace(principal: Principal, now: Optional[dt.datetime] = None, *,
                        provider: Optional[providers.MessageProvider] = None,
                        centre: Optional[providers.MonitoringCentreProvider] = None,
                        push_provider: Optional[push.PushProvider] = None,
                        email_provider: Optional[providers.EmailProvider] = None) -> EscalationOutcome:
    from core.identity.db_context import workspace_connection
    from . import contacts
    now = now or _now()
    outcome = EscalationOutcome()
    email_provider = email_provider or providers.email_from_env()
    email_on = bool(getattr(email_provider, "configured", False))
    async with workspace_connection(principal) as conn:
        from .repository import resume_due
        await resume_due(conn, now)   # a pause that has ended: the person is active for this pass (R29)
        try:
            await pause_without_consent(conn, now, outcome)
        except Exception:  # noqa: BLE001 - the rest of the pass still runs; the check is made again next pass
            logger.exception("care monitoring: the consent check failed")
            outcome.errors += 1
        # The rules run for active people only: pausing stops check-ins and what follows from them.
        # Open alerts (a paused person's Help or fall) are advanced below whatever the status.
        people = await conn.fetch("SELECT * FROM care_people WHERE status = 'active'")
        for person in people:
            settings = await conn.fetchrow("SELECT * FROM care_safety_settings WHERE person_id = $1", person["id"])
            if settings is None:
                continue
            try:
                await evaluate_person(conn, dict(person), dict(settings), now, outcome)
            except Exception:  # noqa: BLE001
                logger.exception("care monitoring: evaluation failed for a person")
                outcome.errors += 1
            try:
                # A clearly worded test to each contact every `test_alert_every_days` (R26, D-156):
                # never while the person has an alert open, never an alert itself.
                outcome.contact_tests += await contacts.queue_due_tests(conn, dict(person), dict(settings), now,
                                                                        email_on=email_on)
            except Exception:  # noqa: BLE001
                logger.exception("care contacts: the test-message step failed for a person")
                outcome.errors += 1
        try:
            await evaluate_fleet(conn, now, outcome)
        except Exception:  # noqa: BLE001
            logger.exception("care monitoring: the fleet rule failed")
            outcome.errors += 1
        await run_due_escalations(conn, principal, now, provider=provider, centre=centre, outcome=outcome,
                                  push_provider=push_provider, email_provider=email_provider)
    # The chain's decisions are committed: now send what it queued, outside that
    # transaction (care/delivery.py). Anything not sent now is sent next pass.
    from . import delivery
    try:
        sent = await delivery.dispatch(principal, now, provider=provider, push_provider=push_provider,
                                       email_provider=email_provider)
        outcome.dispatched = sent.claimed
    except Exception:  # noqa: BLE001 - queued rows stay queued and are sent next pass
        logger.exception("care delivery: dispatch failed; queued messages stay queued")
        outcome.errors += 1
    return outcome


async def run_once(now: Optional[dt.datetime] = None) -> EscalationOutcome:
    """One pass over every tenant and workspace (the `care_monitoring` job)."""
    from core.identity.db_context import scheduler_connection
    from utils.db import get_pool

    from .checkin_cycle import job_principal

    now = now or _now()
    total = EscalationOutcome()
    try:
        async with get_pool().acquire() as conn:
            tenant_ids = [r["id"] for r in await conn.fetch("SELECT id FROM tenants WHERE status = 'active' ORDER BY id")]
    except Exception as exc:  # noqa: BLE001 - the database is unreachable: nothing to do this pass
        # No heartbeat is written, so /health/jobs and the dashboard say monitoring is
        # paused until a pass succeeds. Every due alert is still due next pass.
        logger.error("care monitoring: database unreachable (%s); pass skipped", type(exc).__name__)
        total.errors += 1
        return total
    for tenant_id in tenant_ids:
        try:
            async with scheduler_connection(tenant_id) as conn:
                workspaces = [r["id"] for r in await conn.fetch(
                    "SELECT id FROM workspaces WHERE tenant_id = $1 AND status = 'active'", tenant_id)]
        except Exception:  # noqa: BLE001
            logger.exception("care monitoring: could not list workspaces")
            total.errors += 1
            continue
        for ws in workspaces:
            try:
                out = await run_workspace(job_principal(tenant_id, ws), now)
            except Exception:  # noqa: BLE001
                logger.exception("care monitoring: workspace pass failed")
                total.errors += 1
                continue
            for k in ("alerts_opened", "promoted", "tiers_run", "attempts", "notices", "repeated_tier3",
                      "follow_ups_asked", "follow_ups_opened", "re_escalated", "paused_for_consent", "errors"):
                setattr(total, k, getattr(total, k) + getattr(out, k))
            total.opened.extend(out.opened)
    from .checkin_cycle import _heartbeat
    await _heartbeat("care_monitoring", total)
    return total


def tier_for_role(role: str) -> int:
    return {"family": 1, "carer": 1, "clinician": 1, "care_organisation": 2}.get(role, 1)


__all__ = ["run_once", "run_workspace", "run_due_escalations", "evaluate_person", "evaluate_fleet", "open_from_observation",
           "alert_text", "EscalationOutcome", "CALL_999_FLAG", "tier_for_role"]
